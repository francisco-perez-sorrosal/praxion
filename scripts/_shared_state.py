"""What the shared machine state holds, and what changed in it: the types and the comparison.

A pipeline records the state every checkout and session on the machine shares (the git common
directory's hooks and configuration, the Praxion home, three files of the Claude directory) as a
reference, and later compares a fresh reading against it. This module is the pure core of that:
the entry identity, the sum type of what an entry can hold, the snapshot and reference built from
them, the check points a comparison can run at, and `compare`. It does no I/O at all; a reader
elsewhere turns the machine into a `Snapshot`, so everything here trusts the types.

    EntryState = Absent | File | Link | Directory | Store | Values | Unreadable

Three invariants live here. An `Unreadable` current state is always a disturbance, and a reference
holding one is refused (`take_reference` and `compare` both), so a check that could not read an
entry never reports a clean comparison it did not make. And git's own bookkeeping (the `branch.*`
and `remote.*` keys, including the `branch.<name>.vscode-merge-base` an editor writes per branch)
is dropped before comparing, so it never stops a pipeline. And a reference is compared only with
what it recorded: a link whose target bytes the stored reference never recorded compares by its
target and kind alone.

The other half is the decision a comparison feeds: `judge` says, per change, whether it is a write
Praxion itself makes (`Eligibility`), and `restore_unattended` whether a restore may run without
a person. Both are fail-safe by construction: anything not positively recognised is not Praxion's
own, and a restore needs every change recognised.

Stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`.
"""

from __future__ import annotations

import enum
import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import NoReturn, Optional, Union

from _contract_machinery import MERGE_DRIVER_KEY as _CONTRACT_MERGE_DRIVER_KEY

REFERENCE_VERSION = 1
# git writes these sections for its own bookkeeping, so a change under them is never a disturbance.
BOOKKEEPING_KEY_PREFIXES = ("branch.", "remote.")

# The two configuration keys Praxion writes, spelled as `git config --list` spells them (lower case).
MERGE_DRIVER_KEY = _CONTRACT_MERGE_DRIVER_KEY.lower()
HOOKS_PATH_KEY = "core.hookspath"
# Checklist: these mirror what the hook writer and the contract write
# (`_hook_files.GATE_FILENAME`, `_contract_machinery.SHIM_NAME`, the merge driver value);
# `test__shared_state_judge.py` holds each equal, so change them together.
GATE_FILENAME = "praxion-pre-commit-gate"
RUNNER_NAME = "praxion-run"
MERGE_SCRIPT = "merge_driver_observations.py"
MERGE_ARGUMENTS = "%O %A %B"
# A hook an installer displaced is kept beside the slot under this suffix, byte for byte.
DISPLACED_SUFFIX = ".pre-praxion"


class Surface(enum.Enum):
    """Where an entry lives; closed, so a new place to watch is a deliberate edit here."""

    HOOKS = "hooks"
    PRAXION_HOOKS = "praxion-hooks"
    GIT_CONFIG = "git-config"
    PRAXION_HOME = "praxion-home"
    CLAUDE = "claude"


@dataclass(frozen=True)
class Entry:
    """One watched thing: a hook file, a configuration key, a path under the home or Claude dir."""

    surface: Surface
    name: str

    @property
    def label(self) -> str:
        return f"{self.surface.value}:{self.name}"


@dataclass(frozen=True)
class Absent:
    pass


@dataclass(frozen=True)
class File:
    digest: str
    executable: bool


@dataclass(frozen=True)
class TargetNotRecorded:
    """A link from a reference stored before every Claude link's target bytes were read.

    Only the store's decoder builds it; a capture never does.
    """


# `Union`, not `X | Y`, for the same 3.9 reason as `EntryState` below.
TargetBytes = Union[str, None, TargetNotRecorded]  # noqa: UP007


@dataclass(frozen=True)
class Link:
    """A symbolic link and, for the entries that read it, the bytes it leads to.

    A `str` `target_digest` is the target's sha256, read. `None` means no target bytes belong to
    this record: on the Claude surface the target is gone, in the hook directories and the Praxion
    home the surface watches the target path only. The two readings never meet, because an entry's
    surface is fixed. `TargetNotRecorded` is a stored link whose bytes an earlier release never read.
    """

    target: str
    target_digest: TargetBytes


@dataclass(frozen=True)
class Directory:
    pass


@dataclass(frozen=True)
class Store:
    """A project state store present when the reference was taken; its contents are not read."""


@dataclass(frozen=True)
class Values:
    """A configuration key's values in file order; kept only for the two keys a restore reads."""

    fingerprint: str
    values: Optional[tuple[str, ...]]  # noqa: UP045


@dataclass(frozen=True)
class Unreadable:
    reason: str


# `Union`, not `X | Y`: a runtime alias in that form needs Python 3.10 (`scripts/**` targets 3.9+).
EntryState = Union[Absent, File, Link, Directory, Store, Values, Unreadable]  # noqa: UP007


@dataclass(frozen=True)
class Locations:
    """The four places a snapshot was read from, pinned so a comparison names what it compared."""

    checkout: Path
    common_dir: Path
    praxion_home: Path
    claude_dir: Path


@dataclass(frozen=True)
class Snapshot:
    """An immutable reading of the machine: each entry's state, and where it was read from.

    An entry the reading holds no state for is `Absent`; `state` answers that for any entry.
    """

    locations: Locations
    states: Mapping[Entry, EntryState]

    def __post_init__(self) -> None:
        object.__setattr__(self, "states", MappingProxyType(dict(self.states)))

    def state(self, entry: Entry) -> EntryState:
        return self.states.get(entry, Absent())

    def unreadable(self) -> tuple[tuple[Entry, Unreadable], ...]:
        return tuple(
            (entry, state)
            for entry, state in _in_order(self.states)
            if isinstance(state, Unreadable)
        )


class TakenBy(enum.Enum):
    INTAKE = "intake"
    DRIVER_FIRST_CALL = "driver-first-call"


@dataclass(frozen=True)
class Reference:
    """The snapshot a pipeline keeps for its whole run, with when and by whom it was taken."""

    snapshot: Snapshot
    taken_at: str
    taken_by: TakenBy
    v: int = REFERENCE_VERSION


@dataclass(frozen=True)
class StepReturn:
    step: str
    request: str
    agent: str


@dataclass(frozen=True)
class StepCommit:
    step: str
    request: str


@dataclass(frozen=True)
class ShellCommit:
    pass


@dataclass(frozen=True)
class AgentReturn:
    agent: str


@dataclass(frozen=True)
class Exit:
    pass


@dataclass(frozen=True)
class Recheck:
    pass


# Where a comparison ran; the report's location line is rendered from it, so no comparison
# reports without saying where.
CheckPoint = Union[StepReturn, StepCommit, ShellCommit, AgentReturn, Exit, Recheck]  # noqa: UP007


class ChangeKind(enum.Enum):
    ADDED = "added"
    REMOVED = "removed"
    BYTES_CHANGED = "bytes-changed"
    BECAME_LINK = "became-link"
    BECAME_FILE = "became-file"
    LINK_RETARGETED = "link-retargeted"
    EXECUTABLE_BIT = "executable-bit"
    VALUE_CHANGED = "value-changed"
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class Change:
    entry: Entry
    before: EntryState
    after: EntryState
    kind: ChangeKind


class UnreadableReferenceError(ValueError):
    """A reference would hold an entry the check could not read: refused, with each entry named."""

    def __init__(self, unreadable: Iterable[tuple[Entry, Unreadable]]) -> None:
        self.unreadable = tuple(unreadable)
        named = "; ".join(f"{entry.label} ({state.reason})" for entry, state in self.unreadable)
        super().__init__(f"cannot take or use a reference holding unreadable entries: {named}")


def take_reference(snapshot: Snapshot, taken_at: str, taken_by: TakenBy) -> Reference:
    """The snapshot as a reference, refused when it holds an entry that could not be read."""
    _refuse_unreadable(snapshot)
    return Reference(snapshot=snapshot, taken_at=taken_at, taken_by=taken_by)


def compare(reference: Reference, snapshot: Snapshot) -> tuple[Change, ...]:
    """Every difference between the reference and a fresh reading, ordered by surface and name.

    Git's bookkeeping keys are dropped from both sides first. An entry one side lacks counts as
    `Absent`; an `Unreadable` current state is a change whatever the reference held.
    """
    _refuse_unreadable(reference.snapshot)
    entries = _watched(reference.snapshot.states) | _watched(snapshot.states)
    changes = []
    for entry in sorted(entries, key=_order_key):
        before = reference.snapshot.state(entry)
        after = snapshot.state(entry)
        if _differs(before, after) or isinstance(after, Unreadable):
            changes.append(Change(entry, before, after, _kind(before, after)))
    return tuple(changes)


def _differs(before: EntryState, after: EntryState) -> bool:
    if (
        isinstance(before, Link)
        and isinstance(before.target_digest, TargetNotRecorded)
        and isinstance(after, Link)
    ):
        return before.target != after.target
    return before != after


def _refuse_unreadable(snapshot: Snapshot) -> None:
    unreadable = snapshot.unreadable()
    if unreadable:
        raise UnreadableReferenceError(unreadable)


def _watched(states: Mapping[Entry, EntryState]) -> frozenset[Entry]:
    return frozenset(entry for entry in states if not _is_bookkeeping(entry))


def _is_bookkeeping(entry: Entry) -> bool:
    return entry.surface is Surface.GIT_CONFIG and entry.name.startswith(BOOKKEEPING_KEY_PREFIXES)


def _order_key(entry: Entry) -> tuple[str, str]:
    return (entry.surface.value, entry.name)


def _in_order(states: Mapping[Entry, EntryState]) -> list[tuple[Entry, EntryState]]:
    return sorted(states.items(), key=lambda item: _order_key(item[0]))


def _kind(before: EntryState, after: EntryState) -> ChangeKind:
    """What changed, read off the new state; `before` is never `Unreadable` (refused above)."""
    if isinstance(after, Unreadable):
        return ChangeKind.UNREADABLE
    if isinstance(after, Absent):
        return ChangeKind.REMOVED
    if isinstance(before, Absent):
        return ChangeKind.ADDED
    if isinstance(after, File):
        return _file_kind(before, after)
    if isinstance(after, Link):
        return _link_kind(before, after)
    if isinstance(after, Values):
        return ChangeKind.VALUE_CHANGED
    if isinstance(after, (Directory, Store)):
        # Another kind of thing now sits where this entry was; there is no finer name for it.
        return ChangeKind.BYTES_CHANGED
    _unreachable(after)


def _file_kind(before: EntryState, after: File) -> ChangeKind:
    if not isinstance(before, File):
        return ChangeKind.BECAME_FILE
    if before.digest != after.digest:
        return ChangeKind.BYTES_CHANGED
    return ChangeKind.EXECUTABLE_BIT


def _link_kind(before: EntryState, after: Link) -> ChangeKind:
    if not isinstance(before, Link):
        return ChangeKind.BECAME_LINK
    if before.target != after.target:
        return ChangeKind.LINK_RETARGETED
    return ChangeKind.BYTES_CHANGED


def _unreachable(value: NoReturn) -> NoReturn:
    """Closes an exhaustive `isinstance` chain: the type checker narrows `value` to `Never` only
    when every case above it is handled. `typing.assert_never` is 3.11+, and this module keeps
    its 3.9 runtime floor."""
    raise AssertionError(f"unhandled case: {value!r}")


class OwnKind(enum.Enum):
    """Which of Praxion's own writes a change is."""

    COMPOSED_HOOK = "composed-hook"
    RECORDED_GATE = "recorded-gate"
    MERGE_DRIVER_SHAPE = "merge-driver-shape"
    PRAXION_HOOKS_PATH = "praxion-hooks-path"


class Refusal(enum.Enum):
    """Why a change is not Praxion's own; closed, so a new reason is a deliberate edit here."""

    FOREIGN_BYTES = "foreign-bytes"
    REMOVED = "removed"
    DISPLACED_COPY = "displaced-copy"
    OTHER_KEY = "other-key"
    VALUE_NOT_A_PRAXION_SHAPE = "value-not-a-praxion-shape"
    PRAXION_HOME = "praxion-home"
    CLAUDE_FILE = "claude-file"
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class PraxionOwn:
    kind: OwnKind


@dataclass(frozen=True)
class NotPraxionOwn:
    reason: Refusal


Eligibility = Union[PraxionOwn, NotPraxionOwn]  # noqa: UP007


@dataclass(frozen=True)
class Recognisers:
    """What `judge` knows Praxion writes, gathered once at the edge and then only read.

    `planned_hooks` and `planned_praxion_hooks` list, per file name of the two hook directories,
    every body the installed release's writer may leave there. `recorded_gate_digests` are the
    sha256 of the commit gates earlier releases wrote. `hooks_dir` and `praxion_hooks_dir` are
    this project's own, and `merge_script_roots` the plugin roots that hold the merge script.
    """

    planned_hooks: Mapping[str, tuple[bytes, ...]]
    planned_praxion_hooks: Mapping[str, tuple[bytes, ...]]
    recorded_gate_digests: frozenset[str]
    hooks_dir: Path
    praxion_hooks_dir: Path
    merge_script_roots: frozenset[Path]

    def __post_init__(self) -> None:
        object.__setattr__(self, "planned_hooks", MappingProxyType(dict(self.planned_hooks)))
        object.__setattr__(
            self, "planned_praxion_hooks", MappingProxyType(dict(self.planned_praxion_hooks))
        )


def judge(change: Change, recognisers: Recognisers) -> Eligibility:
    """Whether a change is a write Praxion itself makes. Pure; the answer reads `change.after`.

    A hook counts only when its bytes are what the installed release would write in that very
    slot, or (the commit gate alone) what an earlier release recorded, and only while executable.
    A configuration key counts
    only when it is one of Praxion's two and holds a value Praxion writes in this project.
    """
    entry, after = change.entry, change.after
    surface = entry.surface
    if surface in _HOOK_SURFACES and entry.name.endswith(DISPLACED_SUFFIX):
        return NotPraxionOwn(Refusal.DISPLACED_COPY)
    if isinstance(after, Unreadable):
        return NotPraxionOwn(Refusal.UNREADABLE)
    if surface is Surface.HOOKS:
        return _judge_hook(entry, after, recognisers.planned_hooks, recognisers)
    if surface is Surface.PRAXION_HOOKS:
        return _judge_hook(entry, after, recognisers.planned_praxion_hooks, recognisers)
    if surface is Surface.GIT_CONFIG:
        return _judge_config(entry, after, recognisers)
    if surface is Surface.PRAXION_HOME:
        return NotPraxionOwn(Refusal.PRAXION_HOME)
    if surface is Surface.CLAUDE:
        return NotPraxionOwn(Refusal.CLAUDE_FILE)
    _unreachable(surface)


def restore_unattended(
    authorised: bool,
    earlier_disturbances: int,
    eligibilities: Iterable[Eligibility],
    check_point: CheckPoint,
) -> bool:
    """Whether a restore may run with no person: only on a first disturbance, authorised, with
    every change Praxion's own, and never at the exit. An accepted disturbance still counts as
    earlier. No change at all is nothing to restore, so it never qualifies."""
    judged = tuple(eligibilities)
    return (
        authorised
        and earlier_disturbances == 0
        and not isinstance(check_point, Exit)
        and bool(judged)
        and all(isinstance(each, PraxionOwn) for each in judged)
    )


_HOOK_SURFACES = (Surface.HOOKS, Surface.PRAXION_HOOKS)
# The one slot of each hook directory a recorded earlier gate may sit in.
_GATE_SLOTS = frozenset(
    {Entry(Surface.HOOKS, "pre-commit"), Entry(Surface.PRAXION_HOOKS, GATE_FILENAME)}
)


def _judge_hook(
    entry: Entry,
    after: EntryState,
    planned: Mapping[str, tuple[bytes, ...]],
    recognisers: Recognisers,
) -> Eligibility:
    if isinstance(after, Absent):
        return NotPraxionOwn(Refusal.REMOVED)
    # The hook writer leaves every file it writes executable, so one that is not was switched off
    # (`chmod -x`, the standard way to disable a hook): restoring it would undo a user's write.
    if not isinstance(after, File) or not after.executable:
        return NotPraxionOwn(Refusal.FOREIGN_BYTES)
    if after.digest in _digests(planned.get(entry.name, ())):
        return PraxionOwn(OwnKind.COMPOSED_HOOK)
    if entry in _GATE_SLOTS and after.digest in recognisers.recorded_gate_digests:
        return PraxionOwn(OwnKind.RECORDED_GATE)
    return NotPraxionOwn(Refusal.FOREIGN_BYTES)


def _judge_config(entry: Entry, after: EntryState, recognisers: Recognisers) -> Eligibility:
    if entry.name == MERGE_DRIVER_KEY:
        own, is_shape = OwnKind.MERGE_DRIVER_SHAPE, _is_merge_driver_shape
    elif entry.name == HOOKS_PATH_KEY:
        own, is_shape = OwnKind.PRAXION_HOOKS_PATH, _is_praxion_hooks_path
    else:
        return NotPraxionOwn(Refusal.OTHER_KEY)
    if isinstance(after, Absent):
        return NotPraxionOwn(Refusal.REMOVED)
    value = _only_value(after)
    if value is None or not is_shape(value, recognisers):
        return NotPraxionOwn(Refusal.VALUE_NOT_A_PRAXION_SHAPE)
    return PraxionOwn(own)


def _only_value(state: EntryState) -> Optional[str]:  # noqa: UP045
    """The one value of a key, or `None` when it holds several or none were kept."""
    if isinstance(state, Values) and state.values is not None and len(state.values) == 1:
        return state.values[0]
    return None


def _is_merge_driver_shape(value: str, recognisers: Recognisers) -> bool:
    """The three values a release writes: 0.70.0's runner in one of this project's hook
    directories, an earlier installer's relative script, and an earlier pin upgrade's script under
    a plugin root that holds it. Anything else, a look-alike included, is not Praxion's here."""
    runners = (
        f'"{directory}/{RUNNER_NAME}" {MERGE_SCRIPT} {MERGE_ARGUMENTS}'
        for directory in (recognisers.hooks_dir, recognisers.praxion_hooks_dir)
    )
    rooted = (
        f"python3 {root}/scripts/{MERGE_SCRIPT} {MERGE_ARGUMENTS}"
        for root in recognisers.merge_script_roots
    )
    relative = f"python3 scripts/{MERGE_SCRIPT} {MERGE_ARGUMENTS}"
    return value in (*runners, relative, *rooted)


def _is_praxion_hooks_path(value: str, recognisers: Recognisers) -> bool:
    return value == str(recognisers.praxion_hooks_dir)


def _digests(bodies: Iterable[bytes]) -> frozenset[str]:
    return frozenset(hashlib.sha256(body).hexdigest() for body in bodies)
