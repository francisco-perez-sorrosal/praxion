"""The plan of `praxion-project remove`: what a removal does, from values alone.

`plan_removal` turns each committed machinery row the recorded answers select, judged under the
baseline rule, into an action (the rules are in `_project_remove`'s docstring); the two directories
a removal deletes whole, the record and `.ai-work/`, are its last actions. Nothing here reads the
world: the verb gathers the facts, hands them in, and carries the plan out.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Mapping

from _project_contract import Contract
from _project_plan import (
    REMOVE_ORDER,
    WITHDRAWABLE_POLICIES,
    Action,
    ActionVerb,
    Plan,
    Stage,
    live_sha,
    stage_of,
    surface_path,
)
from _project_remove_record import (
    WORKING_DIRECTORY,
    CommittedRecord,
    RecordFacts,
    UncommittedRecord,
    WorkingDirectory,
    WorkingFacts,
    ignored_own_of,
)
from _project_render import SurfaceRow
from _project_renders import PRESENCE_ONLY_ROWS
from _project_snapshot import STATE_DIRECTORY, ProjectSnapshot
from _project_surface import (
    Capability,
    CreateIfAbsent,
    HookSlot,
    JsonSetting,
    Klass,
    Link,
    Modified,
    Ok,
    Scope,
    Seed,
    Stale,
    SurfaceSpec,
    SurfaceState,
)

RECORD_SURFACE_ID = "record"
RECORD_ROW = SurfaceRow(
    RECORD_SURFACE_ID, STATE_DIRECTORY, "", Capability.CORE, Scope.COMMITTED, Klass.RECORD
)
WORKING_SURFACE_ID = "ai-work"
WORKING_ROW = SurfaceRow(
    WORKING_SURFACE_ID, WORKING_DIRECTORY, "", Capability.CORE, Scope.COMMITTED, Klass.ASSET
)
# Rows of the plan that are no surface of the contract: a directory the removal deletes whole.
DIRECTORY_ROWS = {RECORD_SURFACE_ID: RECORD_ROW, WORKING_SURFACE_ID: WORKING_ROW}
# ...and each ignored file of Praxion's own that goes with the record, its surface id the path
# behind this prefix.
IGNORED_PREFIX = "ignored:"


def ignored_row(action: Action) -> SurfaceRow:
    return SurfaceRow(
        action.surface_id, action.path, "", Capability.CORE, Scope.COMMITTED, Klass.RECORD
    )


def plan_removal(
    contract: Contract,
    snapshot: ProjectSnapshot,
    states: Mapping[str, SurfaceState],
    record: RecordFacts,
    working: WorkingFacts,
    *,
    purge: bool,
    local_only: bool,
    seeds_as_created: frozenset[str],
    filled_blocks_intact: frozenset[str],
) -> Plan:
    """What `remove` would do; with `local_only`, to this clone's machinery alone.
    `seeds_as_created` are the asset rows whose file is, byte for byte, what the plugin writes:
    a seed has no baseline, so only that proves a purge may delete it.
    `filled_blocks_intact` are the blocks holding per-project text that read, byte for byte, as
    Praxion fills them now: such a block has no baseline either. The record is archived when git
    holds all of it and deleted for good when `purge` says so; `.ai-work/` is deleted with it."""
    actions = [
        action
        for spec in contract.surfaces
        if spec.id in states
        and (not local_only or spec.scope is Scope.LOCAL)
        and (
            action := _row_action(
                spec, states[spec.id], snapshot, purge, seeds_as_created, filled_blocks_intact
            )
        )
    ]
    if not local_only:
        actions.extend(_directory_actions(record, working, purge))
    return Plan(tuple(actions), None, contract.version, contract.digest)


def _row_action(
    spec: SurfaceSpec,
    state: SurfaceState,
    snapshot: ProjectSnapshot,
    purge: bool,
    seeds_as_created: frozenset[str],
    filled_blocks_intact: frozenset[str],
) -> Action | None:
    if spec.scope is Scope.LOCAL:
        verb = _local_verb(spec, state, snapshot)
    else:
        verb = _verb_of(spec, state, purge, seeds_as_created, filled_blocks_intact)
    if verb is None:
        return None
    before = live_sha(spec, snapshot)
    return Action(
        order=REMOVE_ORDER.index(stage_of(spec)),
        surface_id=spec.id,
        verb=verb,
        path=surface_path(spec, snapshot),
        before_sha=before,
        # A keep leaves what is there: it is a line in the report, never a write.
        after_sha=before if verb is ActionVerb.KEEP else None,
        scope=spec.scope,
    )


def _verb_of(
    spec: SurfaceSpec,
    state: SurfaceState,
    purge: bool,
    seeds_as_created: frozenset[str],
    filled_blocks_intact: frozenset[str],
) -> ActionVerb | None:
    if spec.klass is Klass.MACHINERY and isinstance(spec.policy, WITHDRAWABLE_POLICIES):
        if spec.id in PRESENCE_ONLY_ROWS and isinstance(state, Ok):
            # Present is all the classifier can say of it; whether it is still Praxion's is ours.
            return ActionVerb.REMOVE if spec.id in filled_blocks_intact else ActionVerb.KEEP
        return _machinery_verb(state)
    if spec.klass is Klass.ASSET and purge:
        return _asset_verb(spec, state, seeds_as_created)
    return None  # a record goes whole, and a row another installer or a remote service owns is its owner's


def _local_verb(
    spec: SurfaceSpec, state: SurfaceState, snapshot: ProjectSnapshot
) -> ActionVerb | None:
    """This clone's machinery goes while it is still Praxion's; a hook it replaced comes back.
    A hook that is the user's, a piece already gone and a link into a sidecar are not taken: the
    links stay with the record they lead to."""
    if not isinstance(state, (Ok, Stale)) or isinstance(spec.policy, Link):
        return None
    is_replaced_hook = (
        isinstance(spec.policy, HookSlot)
        and snapshot.hooks.slots[spec.policy.name].pre_praxion_sibling
    )
    return ActionVerb.RESTORE if is_replaced_hook else ActionVerb.REMOVE


def is_in_record(path: str) -> bool:
    """A file in the record directory goes or stays with the record, never on its own."""
    return path.startswith(f"{STATE_DIRECTORY}/")


def _machinery_verb(state: SurfaceState) -> ActionVerb | None:
    if isinstance(state, (Ok, Stale)):
        return ActionVerb.REMOVE
    return ActionVerb.KEEP if isinstance(state, Modified) else None


def _asset_verb(
    spec: SurfaceSpec, state: SurfaceState, seeds_as_created: frozenset[str]
) -> ActionVerb | None:
    """A purge takes an asset only while it is what Praxion created. A setting in a shared file
    is taken out of it; a whole file is deleted."""
    policy = spec.policy
    if not isinstance(policy, (Seed, JsonSetting, CreateIfAbsent)) or is_in_record(policy.path):
        return None
    if isinstance(policy, Seed):
        return ActionVerb.PURGE if spec.id in seeds_as_created else None
    holds_praxions_text = isinstance(state, (Ok, Stale))
    if isinstance(policy, JsonSetting):
        return ActionVerb.REMOVE if holds_praxions_text else None
    if isinstance(policy, CreateIfAbsent):
        return ActionVerb.PURGE if holds_praxions_text else None
    return None


def _directory_actions(record: RecordFacts, working: WorkingFacts, purge: bool) -> list[Action]:
    """The two directories a removal deletes whole. The record is the last stage a removal
    reaches, so the stamp outlives the surfaces it vouches for until the end."""
    actions = []
    if isinstance(working, WorkingDirectory):
        actions.append(
            _directory_action(WORKING_SURFACE_ID, WORKING_DIRECTORY, ActionVerb.PURGE, Stage.FILES)
        )
    if isinstance(record, CommittedRecord):
        actions.append(
            _directory_action(
                RECORD_SURFACE_ID, STATE_DIRECTORY, ActionVerb.ARCHIVE, Stage.RECORD_SKELETON
            )
        )
    elif isinstance(record, UncommittedRecord) and purge:
        actions.append(
            _directory_action(
                RECORD_SURFACE_ID, STATE_DIRECTORY, ActionVerb.PURGE, Stage.RECORD_SKELETON
            )
        )
    actions.extend(
        _directory_action(
            f"{IGNORED_PREFIX}{path}", path, ActionVerb.DISCARD, Stage.RECORD_SKELETON
        )
        for path in ignored_own_of(record)
    )
    return actions


def _directory_action(surface_id: str, path: str, verb: ActionVerb, stage: Stage) -> Action:
    return Action(REMOVE_ORDER.index(stage), surface_id, verb, path, None, None, Scope.COMMITTED)
