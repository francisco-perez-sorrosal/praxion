"""The plan: every write one run of `praxion-project` would make, decided before any is made.

`build(command, snapshot, answers, contract, renders)` classifies each surface the answers call
for and turns its state into an `Action`: an absent surface is added, a stale one updated, a
foreign hook slot chained, a surface the user changed or a place their own file holds kept (or
taken with `--take`), and anything else foreign left untouched; an `ok` or `unchecked` surface
gets none. A keep is recorded only on `--keep`, or at a first setup, which asks nothing and so
keeps each held place by default. The stamp is the last action, and
only when its bytes would change, so a run on a current project plans nothing. `status` is the
same classification, reported rather than acted on.

A row the recorded answers select and the new ones do not is withdrawn: the machinery of the
mode a promotion leaves, of a capability dropped with `--without`, and an opt-out whose
capability is chosen again. Judged under the recorded answers, a withdrawn row still holding what
Praxion wrote (`ok` or `stale`) is removed and one the user changed is kept; the stamp forgets
the baseline of each. Only committed machinery in a file Praxion can take its part out of is
withdrawn: a record is the project's, and this clone's machinery is composed from the new
answers alone.

A `Plan` is sorted by (order, surface id), the order coming from one sequence, `APPLY_ORDER`:
the record skeleton first, then the ignore lines, the attributes, the settings, the instruction
blocks, the other files, this clone's machinery, and the stamp last; removal walks it backwards.
Every write is an action, a keep's baseline advance included, so `Plan.digest` covers all a run
changes. The digest hashes canonical JSON of repository-relative paths and content hashes and no
clock reading, which is what lets `--expect` approve a plan on one machine and apply it on another.

`build` refuses, changing nothing, a project a newer plugin set up, an upgrade or a local-only
setup of a project Praxion never set up, and a plan that would write over uncommitted changes.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any, Optional

from _contract_core import SETTINGS_PATH
from _exit_contract import Refused
from _project_answers import Answers
from _project_classify import Expected, Render, classify
from _project_contract import Contract
from _project_snapshot import (
    ConfigValue,
    Content,
    Elements,
    LinkTarget,
    ProjectSnapshot,
    Reading,
    SlotKind,
    bytes_digest,
    text_digest,
)
from _project_stamp import (
    NOT_RECORDED,
    STAMP_PATH,
    Ahead,
    FirstOnboarding,
    LegacyStamp,
    Stamp,
    StampReading,
    render_stamp,
)
from _project_surface import (
    Absent,
    CreateIfAbsent,
    Decision,
    EnsureLines,
    Foreign,
    GitConfig,
    HookBlock,
    HookSlot,
    JsonEntries,
    JsonSetting,
    Klass,
    Link,
    ManagedBlock,
    ManagedHeader,
    Modified,
    Ok,
    Policy,
    Scope,
    Seed,
    Stale,
    SurfaceSpec,
    SurfaceState,
    Unchecked,
)

STAMP_SURFACE_ID = "stamp"
PLUGIN_UPDATE = "claude plugin marketplace update && claude plugin update praxion@bit-agora"


class Command(enum.Enum):
    APPLY = "apply"
    UPGRADE = "upgrade"
    REMOVE = "remove"


class Stage(enum.Enum):
    RECORD_SKELETON = "record-skeleton"
    IGNORE = "ignore"
    ATTRIBUTES = "attributes"
    SETTINGS = "settings"
    BLOCKS = "blocks"
    FILES = "files"
    LOCAL_MACHINERY = "local-machinery"
    STAMP = "stamp"


# The one ordering rule. The record comes first so the ignore and attribute lines that follow
# have the files they name; the stamp comes last so an interrupted run never claims a surface it
# did not reach. Removal undoes the same sequence from its end.
APPLY_ORDER: tuple[Stage, ...] = tuple(Stage)
REMOVE_ORDER: tuple[Stage, ...] = tuple(reversed(APPLY_ORDER))

_SHARED_FILE_STAGES: Mapping[str, Stage] = {
    ".gitignore": Stage.IGNORE,
    ".gitattributes": Stage.ATTRIBUTES,
    SETTINGS_PATH: Stage.SETTINGS,
}


def stage_of(spec: SurfaceSpec) -> Stage:
    """Where a surface's action falls in the ordering sequence."""
    if spec.scope is not Scope.COMMITTED:
        return Stage.LOCAL_MACHINERY
    if spec.klass is Klass.RECORD:
        return Stage.RECORD_SKELETON
    if isinstance(spec.policy, ManagedBlock):
        return Stage.BLOCKS
    shared = _SHARED_FILE_STAGES.get(_file_path(spec.policy) or "")
    return Stage.FILES if shared is None else shared


class ActionVerb(enum.Enum):
    ADD = "add"
    UPDATE = "update"
    CHAIN = "chain"
    TAKE = "take"
    REMOVE = "remove"
    RESTORE = "restore"
    UNARCHIVE = "unarchive"
    ARCHIVE = "archive"
    PURGE = "purge"
    KEEP = "keep"
    UNTOUCHED = "untouched"
    EXTERNAL = "external"


# A keep writes only when it advances the surface's baseline in the stamp; these never write.
_REPORT_ONLY = frozenset({ActionVerb.UNTOUCHED, ActionVerb.EXTERNAL})


@dataclass(frozen=True)
class Action:
    """One surface's action. `before_sha` and `after_sha` are content hashes in the form the
    snapshot reads the surface in, `None` for nothing there or a content only apply decides
    (covered by the contract digest); for a keep they are the stamp's baselines."""

    order: int
    surface_id: str
    verb: ActionVerb
    path: str
    before_sha: str | None
    after_sha: str | None
    scope: Scope

    @property
    def writes(self) -> bool:
        if self.verb in _REPORT_ONLY:
            return False
        return self.verb is not ActionVerb.KEEP or self.before_sha != self.after_sha


@dataclass(frozen=True)
class Plan:
    """The actions of one run, sorted by (order, surface id), and the stamp the run writes:
    `stamp` is set exactly when the plan holds the stamp's action."""

    actions: tuple[Action, ...]
    stamp: Stamp | None
    contract_version: str
    contract_digest: str

    def __post_init__(self) -> None:
        ordered = tuple(sorted(self.actions, key=lambda action: (action.order, action.surface_id)))
        object.__setattr__(self, "actions", ordered)
        ids = [action.surface_id for action in ordered]
        if len(set(ids)) != len(ids):
            raise ValueError(f"a surface has more than one action: {sorted(ids)}")
        if (self.stamp is not None) != (STAMP_SURFACE_ID in ids):
            raise ValueError("a plan carries a stamp exactly when it holds the stamp's action")

    @property
    def changes(self) -> tuple[Action, ...]:
        return tuple(action for action in self.actions if action.writes)

    @property
    def is_up_to_date(self) -> bool:
        """Nothing to write: the run would change zero bytes."""
        return not self.changes

    @property
    def digest(self) -> str:
        document = {
            "contract": {"version": self.contract_version, "digest": self.contract_digest},
            "actions": [_action_to_wire(action) for action in self.actions],
        }
        return _json_digest(document)


@dataclass(frozen=True)
class PlanOptions:
    """The options that shape a plan. `take` and `keep` name surface ids; `local_only` plans
    this clone's machinery alone, never the stamp."""

    take: frozenset[str] = field(default_factory=frozenset)
    keep: frozenset[str] = field(default_factory=frozenset)
    local_only: bool = False
    allow_dirty: bool = False

    def __post_init__(self) -> None:
        both = self.take & self.keep
        if both:
            raise ValueError(f"a surface cannot be both taken and kept: {sorted(both)}")


class PlanRefused(Refused):
    """A plan that must not run: `code` is the wire name, `cause` the reason without the verb,
    `why` its consequence, `paths` the items it names and `fixes` the commands to offer, the
    first one the fix."""

    def __init__(
        self, code: str, cause: str, why: str, *fixes: str, paths: tuple[str, ...] = ()
    ) -> None:
        super().__init__(cause)
        self.code = code
        self.cause = cause
        self.why = why
        self.fixes = fixes
        self.paths = paths


def build(
    command: Command,
    snapshot: ProjectSnapshot,
    answers: Answers,
    contract: Contract,
    renders: Mapping[str, Expected],
    options: PlanOptions = PlanOptions(),  # noqa: B008 -- frozen, so one shared default is safe
    *,
    first_onboarding: FirstOnboarding = NOT_RECORDED,
) -> Plan:
    """The plan for `command`. `first_onboarding` is recorded only when this run writes the
    project's first stamp; it is the one clock reading a plan holds, read by the caller."""
    refuse_ahead(command, snapshot.stamp, contract.version)
    _refuse_not_set_up(command, snapshot, options)
    states = classify(snapshot, answers, contract, renders)
    rows = _acted_on(contract, states, options.local_only)
    actions = [
        action
        for spec, state in rows
        if (action := _action(spec, state, snapshot, renders, options)) is not None
    ]
    if not options.local_only:
        actions.extend(
            _withdrawal(spec, state, snapshot)
            for spec, state in _withdrawn(snapshot, answers, states, contract, renders)
        )
    stamp = None
    if not options.local_only:
        stamp = _next_stamp(
            snapshot, answers, contract.version, rows, actions, renders, first_onboarding
        )
        stamp_action = _stamp_action(snapshot.stamp, stamp)
        if stamp_action is None:
            stamp = None
        else:
            actions.append(stamp_action)
    plan = Plan(tuple(actions), stamp, contract.version, contract.digest)
    refuse_dirty(command, plan, snapshot, options.allow_dirty)
    return plan


def status(
    snapshot: ProjectSnapshot,
    answers: Answers,
    contract: Contract,
    renders: Mapping[str, Expected],
    *,
    committed_only: bool = False,
) -> Mapping[str, SurfaceState]:
    """The state of every surface the answers call for; with `committed_only`, the committed
    ones alone. Status refuses nothing: a project ahead of the plugin is reported as such."""
    states = classify(snapshot, answers, contract, renders)
    scopes = {spec.id: spec.scope for spec in contract.surfaces}
    return MappingProxyType(
        {
            surface_id: state
            for surface_id, state in states.items()
            if not committed_only or scopes[surface_id] is Scope.COMMITTED
        }
    )


# --- Refusals ------------------------------------------------------------------------------


def refuse_ahead(command: Command, stamp: StampReading | None, current: str) -> None:
    if isinstance(stamp, Ahead):
        raise PlanRefused(
            "plugin-older",
            "the installed plugin is older than this project's setup "
            f"(contract {current} < {stamp.contract}).",
            "Changing it would undo a newer Praxion's work.",
            f"{PLUGIN_UPDATE}, then re-run: praxion-project {command.value}",
        )


def _refuse_not_set_up(command: Command, snapshot: ProjectSnapshot, options: PlanOptions) -> None:
    needs_setup = command is Command.UPGRADE or options.local_only
    if needs_setup and snapshot.stamp is None:
        raise PlanRefused(
            "not-set-up",
            f"Praxion is not set up in {snapshot.root}.",
            "There is no setup here to bring current.",
            "praxion-project apply   (in a session: /praxion:onboard-project)",
        )


def refuse_dirty(
    command: Command, plan: Plan, snapshot: ProjectSnapshot, allow_dirty: bool
) -> None:
    # A keep changes only the stamp, which is an action of its own. Local machinery is held to
    # the same rule: hooks in a tracked directory (core.hooksPath) are files git reports dirty.
    changed = {action.path for action in plan.changes if action.verb is not ActionVerb.KEEP}
    dirty = tuple(sorted(changed & snapshot.dirty_tracked_paths))
    if dirty and not allow_dirty:
        verb = f"praxion-project {command.value}"
        # A removal deletes, so it never offers to go on over the user's own edits.
        fixes = [f"commit or stash them, then: {verb}"]
        if command is not Command.REMOVE:
            fixes.append(f"{verb} --allow-dirty")
        raise PlanRefused(
            "dirty-files",
            f"{len(dirty)} file(s) it would change have uncommitted changes.",
            "Praxion's changes would mix with yours in the same diff.",
            *fixes,
            paths=dirty,
        )


# --- From states to actions ----------------------------------------------------------------


def _acted_on(
    contract: Contract, states: Mapping[str, SurfaceState], local_only: bool
) -> tuple[tuple[SurfaceSpec, SurfaceState], ...]:
    return tuple(
        (spec, states[spec.id])
        for spec in contract.surfaces
        if spec.id in states and (not local_only or spec.scope is Scope.LOCAL)
    )


# What a state asks of a run: the verb and the hashes before and after it.
_Intent = tuple[ActionVerb, Optional[str], Optional[str]]  # noqa: UP045 -- runtime value, 3.9 floor


def _action(
    spec: SurfaceSpec,
    state: SurfaceState,
    snapshot: ProjectSnapshot,
    renders: Mapping[str, Expected],
    options: PlanOptions,
) -> Action | None:
    intent = _intent(spec, state, snapshot, renders, options)
    if intent is None:
        return None
    verb, before, after = intent
    return Action(
        order=APPLY_ORDER.index(stage_of(spec)),
        surface_id=spec.id,
        verb=verb,
        path=surface_path(spec, snapshot),
        before_sha=before,
        after_sha=after,
        scope=spec.scope,
    )


def _intent(
    spec: SurfaceSpec,
    state: SurfaceState,
    snapshot: ProjectSnapshot,
    renders: Mapping[str, Expected],
    options: PlanOptions,
) -> _Intent | None:
    live = live_sha(spec, snapshot)
    if isinstance(state, Absent):
        return ActionVerb.ADD, None, _render_sha(spec, renders)
    if isinstance(state, Stale):
        return ActionVerb.UPDATE, live, _render_sha(spec, renders)
    if isinstance(state, (Modified, Foreign)) and state.decision is not None:
        return _decide(spec, state.decision, live, snapshot.stamp, renders, options)
    if isinstance(state, Foreign):
        if _is_hook_file(spec, snapshot):
            return ActionVerb.CHAIN, live, _render_sha(spec, renders)
        return ActionVerb.UNTOUCHED, live, live
    if isinstance(state, (Ok, Unchecked)):
        return None  # current, or not inspected: never acted on
    raise AssertionError(f"unhandled state: {state!r}")


def _decide(
    spec: SurfaceSpec,
    decision: Decision,
    live: str | None,
    stamp: StampReading | None,
    renders: Mapping[str, Expected],
    options: PlanOptions,
) -> _Intent | None:
    """A surface the user changed, or a place their own file holds: taken on `--take`, else
    kept. A keep's hashes are the stamp's baselines, which `--keep` advances to Praxion's current
    render. A first setup asks nothing, so it records the keep itself: the default answer."""
    current = _render_sha(spec, renders)
    if spec.id in options.take:
        return ActionVerb.TAKE, live, current
    if decision is Decision.KEPT:
        return None  # kept before, and Praxion has nothing new since
    baseline = _baseline(stamp, spec.id)
    recorded = spec.id in options.keep or stamp is None
    return ActionVerb.KEEP, baseline, current if recorded else baseline


def _withdrawn(
    snapshot: ProjectSnapshot,
    answers: Answers,
    selected: Mapping[str, SurfaceState],
    contract: Contract,
    renders: Mapping[str, Expected],
) -> tuple[tuple[SurfaceSpec, SurfaceState], ...]:
    """The rows the recorded answers select and `answers` (whose rows are `selected`) do not,
    each in the state it has under the recorded answers, that a withdrawal acts on."""
    stamp = snapshot.stamp
    if not isinstance(stamp, Stamp) or stamp.answers == answers:
        return ()
    recorded = classify(snapshot, stamp.answers, contract, renders)
    return tuple(
        (spec, recorded[spec.id])
        for spec in contract.surfaces
        if spec.id in recorded
        and spec.id not in selected
        and _is_withdrawable(spec)
        and isinstance(recorded[spec.id], (Ok, Stale, Modified))
    )


def _is_withdrawable(spec: SurfaceSpec) -> bool:
    return (
        spec.scope is Scope.COMMITTED
        and spec.klass is Klass.MACHINERY
        and isinstance(spec.policy, WITHDRAWABLE_POLICIES)
    )


def _withdrawal(spec: SurfaceSpec, state: SurfaceState, snapshot: ProjectSnapshot) -> Action:
    """Remove what Praxion wrote; keep what the user changed. Either way Praxion leaves nothing
    of its own there, so `after_sha` is `None` and the stamp forgets the surface's baseline,
    which is the one write a withdrawn keep makes."""
    removing = isinstance(state, (Ok, Stale))
    return Action(
        order=APPLY_ORDER.index(stage_of(spec)),
        surface_id=spec.id,
        verb=ActionVerb.REMOVE if removing else ActionVerb.KEEP,
        path=surface_path(spec, snapshot),
        before_sha=live_sha(spec, snapshot) if removing else _baseline(snapshot.stamp, spec.id),
        after_sha=None,
        scope=spec.scope,
    )


def _is_hook_file(spec: SurfaceSpec, snapshot: ProjectSnapshot) -> bool:
    """A foreign hook slot holding a file: Praxion chains it, running it first."""
    policy = spec.policy
    return isinstance(policy, HookSlot) and snapshot.hooks.slots[policy.name].kind is SlotKind.FILE


# --- Paths and content hashes ----------------------------------------------------------------


# The committed files whose Praxion part apply can take out again, the rest of the file staying.
WITHDRAWABLE_POLICIES = (CreateIfAbsent, ManagedBlock, EnsureLines, JsonEntries, JsonSetting)

_FILE_POLICIES = (
    CreateIfAbsent,
    ManagedBlock,
    Seed,
    ManagedHeader,
    EnsureLines,
    JsonEntries,
    JsonSetting,
    Link,
)


def surface_path(spec: SurfaceSpec, snapshot: ProjectSnapshot) -> str:
    policy = spec.policy
    if isinstance(policy, (HookSlot, HookBlock)):
        name = policy.name if isinstance(policy, HookSlot) else policy.slot
        return f"{_hooks_path(snapshot)}/{name}"
    if isinstance(policy, GitConfig):
        return ".git/config"
    path = _file_path(policy)
    if path is None:
        raise AssertionError(f"a policy that is never planned: {policy!r}")
    return path


def _file_path(policy: Policy) -> str | None:
    if isinstance(policy, _FILE_POLICIES):
        return policy.path
    return None


def _hooks_path(snapshot: ProjectSnapshot) -> str:
    hooks = snapshot.hooks
    try:
        return hooks.directory.relative_to(snapshot.root).as_posix()
    except ValueError:
        # Hooks kept outside the repository: the setting as written is the same in every clone.
        return hooks.configured_path or hooks.directory.as_posix()


def live_sha(spec: SurfaceSpec, snapshot: ProjectSnapshot) -> str | None:
    policy = spec.policy
    if isinstance(policy, HookSlot):
        return snapshot.hooks.slots[policy.name].digest
    if isinstance(policy, HookBlock):
        return None
    return _reading_sha(snapshot.surfaces[spec.id])


def _reading_sha(reading: Reading) -> str | None:
    if isinstance(reading, Content):
        return reading.digest
    if isinstance(reading, Elements):
        return _elements_sha(reading.present)
    if isinstance(reading, LinkTarget):
        return text_digest(reading.target)
    if isinstance(reading, ConfigValue) and reading.value is not None:
        return text_digest(reading.value)
    return None  # nothing there, or nothing whose bytes are Praxion's to compare


def _render_sha(spec: SurfaceSpec, renders: Mapping[str, Expected]) -> str | None:
    """The content hash of what Praxion leaves at the surface."""
    policy = spec.policy
    if isinstance(policy, EnsureLines):
        return _elements_sha(policy.lines)
    if isinstance(policy, JsonEntries):
        return _elements_sha(policy.entries)
    if isinstance(policy, Link):
        return text_digest(policy.target)
    expected = renders.get(spec.id)
    if not isinstance(expected, Render):
        return None  # a per-project value or a seed: its bytes are decided when it is written
    # A git setting's render is its value, not a hash of it.
    return text_digest(expected.current) if isinstance(policy, GitConfig) else expected.current


def _elements_sha(elements: frozenset[str] | tuple[str, ...]) -> str:
    return _json_digest(sorted(elements))


def _json_digest(document: Any) -> str:
    canonical = json.dumps(document, sort_keys=True, separators=(",", ":"))
    return text_digest(canonical)


def _action_to_wire(action: Action) -> dict[str, Any]:
    return {
        "order": action.order,
        "surface": action.surface_id,
        "verb": action.verb.value,
        "path": action.path,
        "before": action.before_sha,
        "after": action.after_sha,
        "scope": action.scope.value,
    }


# --- The stamp -------------------------------------------------------------------------------

_BASELINE_POLICIES = (CreateIfAbsent, ManagedBlock, ManagedHeader, JsonSetting)
_LEAVES_PRAXIONS_TEXT = frozenset({ActionVerb.ADD, ActionVerb.UPDATE, ActionVerb.TAKE})


def _next_stamp(
    snapshot: ProjectSnapshot,
    answers: Answers,
    contract_version: str,
    rows: tuple[tuple[SurfaceSpec, SurfaceState], ...],
    actions: list[Action],
    renders: Mapping[str, Expected],
    first_onboarding: FirstOnboarding,
) -> Stamp:
    """The stamp after this run: the answers, the contract, and a baseline for each committed
    surface left holding Praxion's current text, none for a surface withdrawn; any other surface
    keeps the baseline it had.
    The first onboarding is the project's own record when it has one, else `first_onboarding`.
    The profile is the snapshot's: what the checkout is, not what an earlier stamp said."""
    previous, profile = snapshot.stamp, snapshot.profile
    if isinstance(previous, Stamp):
        stamp = replace(previous, contract=contract_version, profile=profile, answers=answers)
    else:
        first = previous.first if isinstance(previous, LegacyStamp) else first_onboarding
        stamp = Stamp(contract_version, profile, first, answers)
    by_id = {action.surface_id: action for action in actions}
    # An action on a row the answers no longer select is a withdrawal.
    withdrawn = {action.surface_id for action in actions} - {spec.id for spec, _ in rows}
    if withdrawn:
        kept = {key: record for key, record in stamp.surfaces.items() if key not in withdrawn}
        stamp = replace(stamp, surfaces=kept)
    for spec, state in rows:
        expected = renders.get(spec.id)
        if _ends_current(spec, state, by_id.get(spec.id)) and isinstance(expected, Render):
            stamp = stamp.with_baseline(spec, expected.current)
    return stamp


def _ends_current(spec: SurfaceSpec, state: SurfaceState, action: Action | None) -> bool:
    if spec.scope is not Scope.COMMITTED or not isinstance(spec.policy, _BASELINE_POLICIES):
        return False
    if action is None:
        return isinstance(state, Ok)
    return action.verb in _LEAVES_PRAXIONS_TEXT or (
        action.verb is ActionVerb.KEEP and action.writes
    )


def _stamp_action(previous: StampReading | None, stamp: Stamp) -> Action | None:
    if isinstance(previous, Stamp) and render_stamp(previous) == render_stamp(stamp):
        return None
    return Action(
        order=APPLY_ORDER.index(Stage.STAMP),
        surface_id=STAMP_SURFACE_ID,
        verb=ActionVerb.ADD if previous is None else ActionVerb.UPDATE,
        path=STAMP_PATH,
        before_sha=_stamp_sha(previous) if isinstance(previous, Stamp) else None,
        after_sha=_stamp_sha(stamp),
        scope=Scope.COMMITTED,
    )


def _stamp_sha(stamp: Stamp) -> str:
    # The first onboarding's time is left out: for a first stamp it is a clock reading, and the
    # digest must not move between the minute a plan is approved and the one it runs in.
    clock_free = replace(stamp, first=replace(stamp.first, at=None))
    return bytes_digest(render_stamp(clock_free))


def _baseline(stamp: StampReading | None, surface_id: str) -> str | None:
    if isinstance(stamp, Stamp) and surface_id in stamp.surfaces:
        return stamp.surfaces[surface_id].baseline
    return None
