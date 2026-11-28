"""Shared builders for the unit tests of `_project_plan.py`.

Rows, readings, stamps and snapshots built from values, so no plan test writes a file or runs
git. Not a test module: the plan tests of each behaviour import it.
"""

from __future__ import annotations

import json
from pathlib import Path

from _project_answers import Answers
from _project_classify import Render
from _project_contract import Contract
from _project_plan import (
    Action,
    ActionVerb,
    Command,
    Plan,
    PlanOptions,
    build,
)
from _project_snapshot import (
    ConfigValue,
    Content,
    Elements,
    HookDirectory,
    HookSlotReading,
    LinkTarget,
    ProjectSnapshot,
    SlotKind,
    text_digest,
)
from _project_stamp import (
    NOT_RECORDED,
    Profile,
    Stamp,
    SurfaceRecord,
)
from _project_surface import (
    Capability,
    CreateIfAbsent,
    EnsureLines,
    GitConfig,
    HookBlock,
    HookSlot,
    JsonEntries,
    Klass,
    Link,
    ManagedBlock,
    ManagedHeader,
    Mode,
    Placement,
    Scope,
    Seed,
    SurfaceSpec,
)
from _state_repo import InRepo

VERSION = "0.70.0"
ANSWERS = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE}))

CURRENT = text_digest("what this release writes")
OLDER = text_digest("what an earlier release wrote")
EDITED = text_digest("what the user wrote")
HOOK = text_digest("the hook this release writes")
DRIVER_VALUE = '"/clone/.git/hooks/praxion-run" driver.py'


def row(surface_id, policy, scope=Scope.COMMITTED, klass=Klass.MACHINERY) -> SurfaceSpec:
    return SurfaceSpec(surface_id, scope, klass, policy, since=VERSION, changed_in=VERSION)


SEED = row("calibration-log", Seed(".ai-state/calibration_log.md", "r/c.tmpl"), klass=Klass.RECORD)
HEADER = row(
    "ledger", ManagedHeader(".ai-state/LEDGER.md", "| id |", "r/l.tmpl"), klass=Klass.RECORD
)
IGNORE = row("gitignore", EnsureLines(".gitignore", "Praxion", (".ai-work/", ".env"), retired=()))
ATTRIBUTES = row(
    "gitattributes", EnsureLines(".gitattributes", "Praxion", ("a merge=x",), retired=("b",))
)
SETTINGS = row(
    "settings", JsonEntries(".claude/settings.json", "/permissions/allow", ("Edit(x)",), ())
)
BLOCK = row("claude-md-process", ManagedBlock("CLAUDE.md", "## Praxion Process", "b/p.md"))
FILE = row("contributing", CreateIfAbsent("CONTRIBUTING.md", "t/contributing.tmpl"))
ASSET = row("metrics-stub", Seed(".ai-state/metrics/index.html", "t/m.tmpl"), klass=Klass.ASSET)
SHIM = row("hook-shim", HookSlot("praxion-run"), Scope.LOCAL)
FINALIZE_HOOK = row("hook-post-merge", HookSlot("post-merge"), Scope.LOCAL)
GATE_BLOCK = row("hook-core", HookBlock("pre-commit", "core"), Scope.LOCAL)
DRIVER = row("merge-driver", GitConfig("merge.x.driver", "{{RUN}} driver.py"), Scope.LOCAL)
LINK = row("link", Link(".praxion-link", ".praxion-state/x"), Scope.LOCAL)

EVERY_ROW = (SEED, HEADER, IGNORE, ATTRIBUTES, SETTINGS, BLOCK, FILE, ASSET, SHIM, GATE_BLOCK)
RENDERS = {
    SEED.id: Render(CURRENT),  # a seed is judged by presence, so this never becomes a baseline
    HEADER.id: Render(CURRENT, frozenset({OLDER})),
    BLOCK.id: Render(CURRENT, frozenset({OLDER})),
    FILE.id: Render(CURRENT, frozenset({OLDER})),
    SHIM.id: Render(HOOK),
    FINALIZE_HOOK.id: Render(HOOK),
    DRIVER.id: Render(DRIVER_VALUE),
}
CURRENT_READINGS = {
    SEED.id: Content(OLDER),
    HEADER.id: Content(CURRENT),
    IGNORE.id: Elements(frozenset(IGNORE.policy.lines)),
    ATTRIBUTES.id: Elements(frozenset(ATTRIBUTES.policy.lines)),
    SETTINGS.id: Elements(frozenset(SETTINGS.policy.entries)),
    BLOCK.id: Content(CURRENT),
    FILE.id: Content(CURRENT),
    ASSET.id: Content(OLDER),
    DRIVER.id: ConfigValue(DRIVER_VALUE),
    LINK.id: LinkTarget(".praxion-state/x"),
}
CURRENT_SLOTS = {
    "praxion-run": HookSlotReading(SlotKind.FILE, digest=HOOK),
    "post-merge": HookSlotReading(SlotKind.FILE, digest=HOOK),
    "pre-commit": HookSlotReading(SlotKind.FILE, digest=CURRENT, blocks=frozenset({"core"})),
}
BASELINED = (HEADER, BLOCK, FILE)


def contract_of(*rows: SurfaceSpec, digest: str = "contract-digest") -> Contract:
    return Contract(VERSION, rows, (), digest)


def stamp_of(baselines=None, contract=VERSION) -> Stamp:
    if baselines is None:
        baselines = {spec.id: CURRENT for spec in BASELINED}
    records = {surface_id: SurfaceRecord(sha) for surface_id, sha in baselines.items()}
    return Stamp(contract, Profile.MANAGED, NOT_RECORDED, ANSWERS, records)


CURRENT_STAMP = stamp_of()


def snapshot_of(
    surfaces=None,
    slots=None,
    stamp=CURRENT_STAMP,
    dirty=frozenset(),
    root=Path("/project"),
    hooks_directory=None,
    configured_hooks=None,
) -> ProjectSnapshot:
    return ProjectSnapshot(
        root=root,
        is_praxion_checkout=False,
        placement=InRepo(root, root / ".ai-state", root),
        stamp=stamp,
        surfaces={**CURRENT_READINGS, **(surfaces or {})},
        hooks=HookDirectory(
            hooks_directory or root / ".git" / "hooks",
            configured_hooks,
            {**CURRENT_SLOTS, **(slots or {})},
        ),
        dirty_tracked_paths=frozenset(dirty),
    )


def plan_of(
    snapshot=None,
    rows=EVERY_ROW,
    options=PlanOptions(),  # noqa: B008 -- frozen
    command=Command.APPLY,
    renders=RENDERS,
    contract_digest="contract-digest",
    **keywords,
) -> Plan:
    contract = contract_of(*rows, digest=contract_digest)
    return build(
        command, snapshot or snapshot_of(), ANSWERS, contract, renders, options, **keywords
    )


def stale_snapshot(*specs: SurfaceSpec, **keywords) -> ProjectSnapshot:
    """Each of `specs` holding the text an earlier release wrote, which its baseline records."""
    baselines = {**{spec.id: CURRENT for spec in BASELINED}, **{spec.id: OLDER for spec in specs}}
    return snapshot_of(
        surfaces={spec.id: Content(OLDER) for spec in specs},
        stamp=stamp_of(baselines),
        **keywords,
    )


def by_id(plan: Plan) -> dict[str, Action]:
    return {action.surface_id: action for action in plan.actions}


def verbs(plan: Plan) -> dict[str, ActionVerb]:
    return {action.surface_id: action.verb for action in plan.actions}


def elements_sha(elements) -> str:
    return text_digest(json.dumps(sorted(elements), separators=(",", ":")))


PENDING_EDIT = {BLOCK.id: OLDER}


def pending_snapshot(**keywords) -> ProjectSnapshot:
    baselines = {**{spec.id: CURRENT for spec in BASELINED}, **PENDING_EDIT}
    return snapshot_of(surfaces={BLOCK.id: Content(EDITED)}, stamp=stamp_of(baselines), **keywords)
