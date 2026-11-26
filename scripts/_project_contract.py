"""The project contract assembled: every surface Praxion manages in a project, the version that
names it and the digest that proves the version honest.

`load_contract(plugin_root)` gathers the rows from the `_contract_*` modules and the template
bytes they name, once, and returns a `Contract`. Everything on a `Contract` is pure: `select`
picks the rows one project's answers, stacks and profile call for, `digest` is a value computed at
load. The `plugin-source` profile, Praxion's own checkout, leaves out a short named list of rows.
A row applies while its capability is chosen, or, when its `when` says so, while it is not.
A row named in `stack_conditions` belongs to some stacks only and is selected for a project with
one of them. The caller reads the project's stacks once and binds them with `for_stacks`, so every
reader of that one value (the classifier, the planner, the writers) selects alike.

The digest covers what a project would receive differently: each row's policy (paths, element
sets, template names) and the stacks it is kept for, the bytes of every template, the body of each
commit-gate block, and the key set of the stamp skeleton.
`since` and `changed_in` are left out on purpose: they name contract versions, so counting them
would make every bump change the digest and the bump test could never fail. The contract's
version advances exactly when the digest does (`tests/test_contract_version_bump.py`).

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any

import _contract_quality
import _contract_tests
from _contract_aac import aac_surfaces
from _contract_aac import commit_gate_blocks as aac_gate_blocks
from _contract_arch import ARCH_TEMPLATES, arch_surfaces, commit_gate_blocks
from _contract_assistants import assistants_surfaces
from _contract_blocks import ROW_ID_PREFIX as BLOCK_ROW_ID_PREFIX
from _contract_blocks import block_surfaces
from _contract_ci import ci_surfaces
from _contract_core import core_surfaces
from _contract_hackathon import hackathon_surfaces
from _contract_machinery import MACHINERY_TEMPLATES, PRE_COMMIT_HOOK_NAME, machinery_surfaces
from _contract_ml import ml_surfaces
from _contract_obsidian import observability_surfaces, obsidian_surfaces
from _contract_quality import Stack, quality_surfaces
from _contract_tests import tests_surfaces
from _contract_version import CONTRACT_VERSION
from _project_answers import Answers
from _project_stamp import NOT_RECORDED, Profile, Stamp, SurfaceRecord, render_stamp
from _project_surface import (
    Capability,
    Condition,
    HookBlock,
    HookSlot,
    Mode,
    Placement,
    SurfaceSpec,
    _version_key,
)

# Rows that earlier releases managed and this one no longer does. A retired row keeps its policy
# so an upgrade can remove what it installed once it is still in its baseline state, and so a
# stamp from an older contract still names it. The first retirement is evidence-driven: it
# arrives with the contract history, which is where a row's past bytes are known.
RETIRED: tuple[SurfaceSpec, ...] = ()

# Templates no row's policy names: the hook files are copied by name and a capability's commit-gate
# blocks are composed into the hook, yet a byte of any of them changes what a project receives.
UNNAMED_TEMPLATES = (*MACHINERY_TEMPLATES, ARCH_TEMPLATES)


@dataclass(frozen=True)
class Contract:
    """The contract at `version`: its current rows, its retired rows and its `digest`.
    `gate_blocks` holds the commit gate's block body of each capability that has one,
    `stack_conditions` the stacks each stack row is kept for, and `stacks` those of the project
    this value is bound to (none until `for_stacks`). `withheld` holds the rows the project's
    placement leaves unwritten, which a report lists as not installed."""

    version: str
    surfaces: tuple[SurfaceSpec, ...]
    retired: tuple[SurfaceSpec, ...]
    digest: str
    gate_blocks: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    stack_conditions: Mapping[str, frozenset[Stack]] = field(
        default_factory=lambda: MappingProxyType({})
    )
    stacks: frozenset[Stack] = frozenset()
    withheld: tuple[SurfaceSpec, ...] = ()

    def __post_init__(self) -> None:
        duplicates = sorted(
            surface_id
            for surface_id, count in Counter(spec.id for spec in self.every_row).items()
            if count > 1
        )
        if duplicates:
            raise ValueError(f"surface ids are not unique: {duplicates}")
        newer = sorted(
            spec.id
            for spec in self.every_row
            if _version_key(spec.changed_in) > _version_key(self.version)
        )
        if newer:
            raise ValueError(f"rows changed after contract version {self.version}: {newer}")
        kept = {spec.id for spec in (*self.surfaces, *self.withheld)}
        unknown = sorted(self.stack_conditions.keys() - kept)
        if unknown:
            raise ValueError(f"stack conditions name no current row: {unknown}")

    @property
    def every_row(self) -> tuple[SurfaceSpec, ...]:
        """Current, withheld and retired: the ids a stamp from any past contract may name."""
        return (*self.surfaces, *self.withheld, *self.retired)

    def select(self, answers: Answers, profile: Profile) -> tuple[SurfaceSpec, ...]:
        """The current rows a project with `answers` under `profile`, and with the stacks this
        value is bound to, is brought to."""
        return self._selected(self.surfaces, answers, profile)

    def select_withheld(self, answers: Answers, profile: Profile) -> tuple[SurfaceSpec, ...]:
        """The withheld rows `select` would choose, were they current."""
        return self._selected(self.withheld, answers, profile)

    def _selected(
        self, rows: tuple[SurfaceSpec, ...], answers: Answers, profile: Profile
    ) -> tuple[SurfaceSpec, ...]:
        return tuple(
            spec
            for spec in rows
            if _applies(spec, answers) and self._suits(spec) and _admits(profile, spec)
        )

    def for_stacks(self, stacks: Iterable[Stack]) -> Contract:
        """This contract, selecting for a project with `stacks`."""
        return replace(self, stacks=frozenset(stacks))

    def _suits(self, spec: SurfaceSpec) -> bool:
        needed = self.stack_conditions.get(spec.id)
        return needed is None or not needed.isdisjoint(self.stacks)


def load_contract(plugin_root: Path) -> Contract:
    """The contract of the plugin at `plugin_root`; the one place the templates are read."""
    surfaces = (
        *core_surfaces(plugin_root),
        *machinery_surfaces(),
        *block_surfaces(plugin_root),
        *hackathon_surfaces(),
        *arch_surfaces(),
        *quality_surfaces(Stack),
        *tests_surfaces(),
        *ci_surfaces(),
        *aac_surfaces(),
        *ml_surfaces(plugin_root),
        *obsidian_surfaces(plugin_root),
        *observability_surfaces(),
        *assistants_surfaces(),
    )
    conditions = {**_contract_quality.stack_conditions(), **_contract_tests.stack_conditions()}
    template_bytes = {path: (plugin_root / path).read_bytes() for path in _template_paths(surfaces)}
    gate_blocks = {
        **commit_gate_blocks(template_bytes[ARCH_TEMPLATES].decode("utf-8")),
        **aac_gate_blocks(),
    }
    digest = _digest(
        surfaces, RETIRED, template_bytes, _stamp_skeleton_keys(), conditions, gate_blocks
    )
    return Contract(
        CONTRACT_VERSION, surfaces, RETIRED, digest, gate_blocks, MappingProxyType(conditions)
    )


def _admits(profile: Profile, spec: SurfaceSpec) -> bool:
    """A managed project takes every row. Praxion's own checkout takes all but a short list: its
    `pre-commit` framework owns the pre-commit slot, so neither that hook nor the commit-gate
    blocks composed into it are written, and its `CLAUDE.md` is where the canonical blocks come
    from, not where they land. The shim, the merge driver and the finalize hooks stay: the shim
    already runs a checkout's own scripts before an installed plugin's."""
    if profile is Profile.MANAGED:
        return True
    policy = spec.policy
    if isinstance(policy, HookSlot):
        return policy.name != PRE_COMMIT_HOOK_NAME
    if isinstance(policy, HookBlock):
        return policy.slot != PRE_COMMIT_HOOK_NAME
    return not spec.id.startswith(BLOCK_ROW_ID_PREFIX)


def _applies(spec: SurfaceSpec, answers: Answers) -> bool:
    chosen = spec.capability in answers.capabilities
    return (
        chosen is (spec.when is Condition.CHOSEN)
        and answers.mode in spec.modes
        and answers.placement in spec.placements
    )


# --- The digest ----------------------------------------------------------------------------


def _template_paths(surfaces: Iterable[SurfaceSpec]) -> list[str]:
    named = {
        template
        for spec in surfaces
        if (template := getattr(spec.policy, "template", None)) is not None
    }
    return sorted(named | set(UNNAMED_TEMPLATES))


def _digest(
    surfaces: Iterable[SurfaceSpec],
    retired: Iterable[SurfaceSpec],
    template_bytes: Mapping[str, bytes],
    stamp_keys: Iterable[str],
    stack_conditions: Mapping[str, frozenset[Stack]],
    gate_blocks: Mapping[str, str],
) -> str:
    description = {
        "surfaces": _describe_all(surfaces),
        "stack-conditions": {
            surface_id: sorted(stack.value for stack in stacks)
            for surface_id, stacks in stack_conditions.items()
        },
        "retired": _describe_all(retired),
        "templates": {
            path: hashlib.sha256(data).hexdigest() for path, data in template_bytes.items()
        },
        "stamp-keys": sorted(stamp_keys),
        # A block body kept in code, not in a template file, still changes what a project receives.
        "gate-blocks": dict(gate_blocks),
    }
    canonical = json.dumps(description, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _describe_all(surfaces: Iterable[SurfaceSpec]) -> list[dict[str, Any]]:
    # Sorted by id: reordering rows changes nothing a project receives.
    return [_describe(spec) for spec in sorted(surfaces, key=lambda spec: spec.id)]


def _describe(spec: SurfaceSpec) -> dict[str, Any]:
    return {
        "id": spec.id,
        "scope": spec.scope.value,
        "klass": spec.klass.value,
        "capability": spec.capability.value,
        "modes": sorted(mode.value for mode in spec.modes),
        "placements": sorted(placement.value for placement in spec.placements),
        "when": spec.when.value,
        "policy": {"kind": type(spec.policy).__name__, **asdict(spec.policy)},
    }


# The key set of a rendered stamp is part of the contract: a key a reader of this version would
# not round-trip changes what a project holds. `*` stands for any surface id.
_ANY_SURFACE_ID = "*"
_SAMPLE_BASELINE = "0" * 64


def _stamp_skeleton_keys() -> list[str]:
    sample = Stamp(
        contract=CONTRACT_VERSION,
        profile=Profile.MANAGED,
        first=NOT_RECORDED,
        answers=Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE})),
        surfaces={_ANY_SURFACE_ID: SurfaceRecord(_SAMPLE_BASELINE)},
    )
    return sorted(_key_paths(json.loads(render_stamp(sample))))


def _key_paths(node: Any, prefix: str = "") -> list[str]:
    if not isinstance(node, dict):
        return []
    paths: list[str] = []
    for key, child in node.items():
        path = f"{prefix}{key}"
        paths.append(path)
        paths.extend(_key_paths(child, f"{path}/"))
    return paths
