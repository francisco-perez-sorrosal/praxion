"""What the installed plugin writes for each surface, in the form the snapshot reads the live surface
in: the single place a template's bytes become the digests a classification compares against.

A baseline the stamp records and a live file are therefore never hashed two ways. Every row judged
against bytes gets a `Render`; a block holding per-project text gets `PresenceOnly`; the rest (a
record seeded once, lines, entries, links) are judged without one.

What earlier releases wrote comes from `claude/project-contract/history.json`: the sha256 of each
record file's old templates and of each commit-gate hook an onboarding left. Those digests go in
`Render.past` (a ledger's, the current template's aside), so an untouched old copy reads as stale
and is replaced, while a file or hook the team wrote matches none of them and stays theirs.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from _contract_blocks import BlockBaseline, block_baselines, row_id
from _contract_machinery import (
    FINALIZE_HOOK_TEMPLATE,
    MERGE_DRIVER_KEY,
    SHIM_NAME,
    SHIM_PATH_PLACEHOLDER,
    SHIM_TEMPLATE,
)
from _hook_composition import COMPOSED_SLOT, PRECOMMIT_STEP_TEMPLATE, compose
from _project_classify import Expected, PresenceOnly, Render
from _project_contract import Contract
from _project_snapshot import (
    block_digest,
    bytes_digest,
    declared_region,
    fenced_digest,
    setting_digest,
    text_digest,
)
from _project_surface import (
    CreateIfAbsent,
    Fence,
    GitConfig,
    HookSlot,
    JsonSetting,
    ManagedBlock,
    ManagedHeader,
    Seed,
    SurfaceSpec,
)
from _template_doc import installed_text

HISTORY_TEMPLATE = "claude/project-contract/history.json"

# Each block a project holds with per-project text filled in (`<layout>`, `<sidecar-id>`) can only
# be judged by its presence. Cross-file obligation: a block with a placeholder gets its slug here.
PRESENCE_ONLY_ROWS = frozenset({row_id("testing"), row_id("sidecar-placement")})


@dataclass(frozen=True)
class PastDigests:
    """The digests of what earlier releases wrote: a record file's templates by surface id, a
    hook by its name in the hooks directory."""

    templates: Mapping[str, frozenset[str]]
    hooks: Mapping[str, frozenset[str]]


def read_past_digests(plugin_root: Path) -> PastDigests:
    """The contract history's digests; a plugin that ships none has no past to recognise.

    Raises ValueError naming the file when it is there but cannot be read as the history."""
    path = plugin_root / HISTORY_TEMPLATE
    try:
        history = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return PastDigests({}, {})
    except (OSError, ValueError) as error:
        raise ValueError(f"the contract history {path} cannot be read: {error}") from error
    try:
        templates = {
            surface_id: frozenset(
                reading["sha256"] for reading in by_release.values() if "sha256" in reading
            )
            for surface_id, by_release in history["surfaces"].items()
        }
        hooks = {
            name: frozenset(by_release.values()) for name, by_release in history["hooks"].items()
        }
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError(f"the contract history {path} is not in its shape: {error!r}") from error
    return PastDigests(templates, hooks)


def build_renders(
    contract: Contract, plugin_root: Path, hooks_directory: Path
) -> Mapping[str, Expected]:
    """A render for every row judged against bytes, in the form the snapshot reads the live
    surface in, so a baseline the stamp records and a live file are never hashed two ways."""
    blocks = block_baselines(plugin_root)
    past = read_past_digests(plugin_root)
    renders: dict[str, Expected] = {}
    for spec in contract.surfaces:
        render = _render_of(spec, plugin_root, blocks, hooks_directory, past)
        if render is not None:
            renders[spec.id] = render
    return renders


def _render_of(
    spec: SurfaceSpec,
    plugin_root: Path,
    blocks: Mapping[str, BlockBaseline],
    hooks_directory: Path,
    past: PastDigests,
) -> Expected | None:
    policy = spec.policy
    if isinstance(policy, CreateIfAbsent):
        return Render(bytes_digest(_template(plugin_root, policy.template)))
    if isinstance(policy, Seed) and policy.pin is not None:
        return Render(text_digest(policy.pin.commit))
    if isinstance(policy, Seed):
        seeded = bytes_digest(_template(plugin_root, policy.template))
        return Render(seeded, past.templates.get(spec.id, frozenset()))
    if isinstance(policy, ManagedBlock) and policy.fence is Fence.TOP_LEVEL_KEY:
        return _key_block_render(policy, plugin_root)
    if isinstance(policy, ManagedBlock):
        if spec.id in PRESENCE_ONLY_ROWS:
            return PresenceOnly()
        baseline = blocks[spec.id]
        digest = block_digest(baseline.current_text, policy.fence_id)
        if digest is None:
            raise ValueError(f"template {policy.template} lacks its heading {policy.fence_id!r}")
        return Render(digest, baseline.past_hashes)
    if isinstance(policy, ManagedHeader):
        template = _template(plugin_root, policy.template)
        region = declared_region(template.decode("utf-8"), policy.region)
        if region is None:
            raise ValueError(f"template {policy.template} lacks its region {policy.region!r}")
        earlier = past.templates.get(spec.id, frozenset()) - {bytes_digest(template)}
        return Render(text_digest(region), earlier)
    if isinstance(policy, HookSlot):
        digest = bytes_digest(_hook_bytes(policy.name, plugin_root))
        return Render(digest, past.hooks.get(policy.name, frozenset()))
    if isinstance(policy, GitConfig):
        return Render(_merge_driver_value(policy, hooks_directory))
    if isinstance(policy, JsonSetting):
        return Render(setting_digest(policy.value))
    return None


def _key_block_render(policy: ManagedBlock, plugin_root: Path) -> Render:
    template = _template(plugin_root, policy.template).decode("utf-8")
    digest = fenced_digest(template, policy.fence_id, policy.fence)
    if digest is None:
        raise ValueError(f"template {policy.template} lacks its key {policy.fence_id!r}")
    return Render(digest)


def _template(plugin_root: Path, relative: str) -> bytes:
    """The bytes a template installs, the form the writer writes, so the two never differ."""
    raw = (plugin_root / relative).read_bytes().decode("utf-8")
    return installed_text(raw).encode("utf-8")


def _hook_bytes(name: str, plugin_root: Path) -> bytes:
    if name == SHIM_NAME:
        return _template(plugin_root, SHIM_TEMPLATE)
    if name == COMPOSED_SLOT:
        base = _template(plugin_root, f"scripts/assets/{PRECOMMIT_STEP_TEMPLATE}")
        # No capability contributes a block to the commit gate yet; each arrives with its row.
        return compose(COMPOSED_SLOT, base.decode("utf-8"), {})
    return _template(plugin_root, FINALIZE_HOOK_TEMPLATE)


def _merge_driver_value(policy: GitConfig, hooks_directory: Path) -> str:
    """The driver line with this clone's own shim path, since a bare `praxion-run` is on no
    `PATH` and a linked worktree has no `.git/hooks/` of its own."""
    if policy.key != MERGE_DRIVER_KEY:
        raise ValueError(f"no value is known for git setting {policy.key}")
    return policy.value_template.replace(SHIM_PATH_PLACEHOLDER, str(hooks_directory / SHIM_NAME))
