"""What the shared machine state holds, and what changed in it: the types and the comparison.

A pipeline records the state every checkout and session on the machine shares (the git common
directory's hooks and configuration, the Praxion home, three files of the Claude directory) as a
reference, and later compares a fresh reading against it. This module is the pure core of that:
the entry identity, the sum type of what an entry can hold, the snapshot and reference built from
them, the check points a comparison can run at, and `compare`. It does no I/O at all; a reader
elsewhere turns the machine into a `Snapshot`, so everything here trusts the types.

    EntryState = Absent | File | Link | Directory | Store | Values | Unreadable

Two invariants live here. An `Unreadable` current state is always a disturbance, and a reference
holding one is refused (`take_reference` and `compare` both), so a check that could not read an
entry never reports a clean comparison it did not make. And git's own bookkeeping (the `branch.*`
and `remote.*` keys, including the `branch.<name>.vscode-merge-base` an editor writes per branch)
is dropped before comparing, so it never stops a pipeline.

Stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`.
"""

from __future__ import annotations

import enum
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import NoReturn, Optional, Union

REFERENCE_VERSION = 1
# git writes these sections for its own bookkeeping, so a change under them is never a disturbance.
BOOKKEEPING_KEY_PREFIXES = ("branch.", "remote.")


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
class Link:
    """A symbolic link; `target_digest` is the target's bytes, read only for `CLAUDE.md`."""

    target: str
    target_digest: Optional[str]  # noqa: UP045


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
        if before != after or isinstance(after, Unreadable):
            changes.append(Change(entry, before, after, _kind(before, after)))
    return tuple(changes)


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
