"""What one `gather` finds at a surface's place, and in a hook slot, as immutable values.

A `Reading` states what was found and never judges it: `Content` carries a digest, and whether
that digest is the current render, a past one or the user's own is the classifier's call. The
hook values (`HookSlotReading`, `HookDirectory`) describe the slot a hook lives in. The read
itself is `_project_snapshot`, which re-exports every name here: importers keep reading them there.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Union


@dataclass(frozen=True)
class Missing:
    """Nothing at the path (or no setting)."""


@dataclass(frozen=True)
class RegionAbsent:
    """The file is there but the fence or region the row declares is not in it."""


@dataclass(frozen=True)
class Content:
    """The sha256 of the file's bytes, or of the row's declared region of it. A ledger's reading
    also carries `file_digest`, the sha256 of the whole file, since only an untouched copy of an
    earlier release's template can be told from the region alone being current."""

    digest: str
    file_digest: str | None = None


@dataclass(frozen=True)
class Declined:
    """The file is not there, and the project's own policy says it is not wanted."""


@dataclass(frozen=True)
class Elements:
    """Which of the row's own elements (required and retired) are present; elements Praxion
    never shipped are not read."""

    present: frozenset[str]


@dataclass(frozen=True)
class Occupied:
    """The path holds something that is not a file of the kind the row expects."""

    evidence: str


@dataclass(frozen=True)
class Unreadable:
    """The reading itself failed; the only source of an `unchecked` state."""

    reason: str


@dataclass(frozen=True)
class LinkTarget:
    """A symbolic link, and where it points as written."""

    target: str


@dataclass(frozen=True)
class ConfigValue:
    """This clone's value of a git config key, `None` when unset."""

    value: str | None


Reading = Union[  # noqa: UP007 -- runtime value, 3.9 floor
    Missing,
    Declined,
    RegionAbsent,
    Content,
    Elements,
    Occupied,
    Unreadable,
    LinkTarget,
    ConfigValue,
]


# --- Hooks ----------------------------------------------------------------------------------


class SlotKind(enum.Enum):
    ABSENT = "absent"
    FILE = "file"  # a regular file, or a link to one
    OTHER = "other"  # a directory, or a link that leads nowhere


class WrapperChain(enum.Enum):
    """Whether a Praxion chaining wrapper still runs Praxion's own step, in the form the writer
    composes now. The delegate it also runs is the user's, and never the reason it is behind."""

    INTACT = "intact"
    BEHIND = "behind"  # an earlier release's chain call, or one that is gone or leads nowhere


@dataclass(frozen=True)
class HookSlotReading:
    """What one hook slot holds. `digest`, `blocks`, `base_digest` and `wrapper` describe a file;
    a slot Praxion installed before the shim was a link to the finalize dispatcher, and `wrapper`
    is set only for a file that carries the chaining wrapper's marker. `symlink_target` is set for
    a link whether or not it leads anywhere: a link that leads nowhere is `OTHER` and still names
    where it was meant to go, which is what tells a Praxion link from somebody else's.

    `blocks` are the capability blocks the commit gate carries: marked in the slot's own file, or,
    behind a chaining wrapper, in the gate file beside it. `base_digest` is the digest of the
    slot's file up to its first marked block, set only when the file holds one: the part of a
    composed hook that does not depend on the capabilities a project chose."""

    kind: SlotKind
    digest: str | None = None
    blocks: frozenset[str] = frozenset()
    symlink_target: str | None = None
    pre_praxion_sibling: bool = False
    wrapper: WrapperChain | None = None
    base_digest: str | None = None

    def __post_init__(self) -> None:
        is_file = self.kind is SlotKind.FILE
        if is_file != (self.digest is not None):
            raise ValueError("a hook slot has a digest exactly when it holds a file")
        if self.blocks and not is_file:
            raise ValueError("only a file can carry marked blocks")
        if self.base_digest is not None and not is_file:
            raise ValueError("only a file has a base before its marked blocks")
        if self.wrapper is not None and not is_file:
            raise ValueError("only a file can be a chaining wrapper")


@dataclass(frozen=True)
class HookDirectory:
    """Where the hooks live for this clone. `configured_path` is `core.hooksPath` as set, `None`
    when git's own directory is in use."""

    directory: Path
    configured_path: str | None
    slots: Mapping[str, HookSlotReading]

    def __post_init__(self) -> None:
        object.__setattr__(self, "slots", MappingProxyType(dict(self.slots)))
