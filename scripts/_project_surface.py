"""The surface values of the project contract: what Praxion manages in a project, and the state
each surface is found in.

A `SurfaceSpec` is one row of the contract table: an id, the capability that brings it, where it
lives (`Scope`), whose it is (`Klass`), the modes and placements it applies to, the contract
versions that introduced and last changed it, and its `Policy`. The policy is a sum type, and
each variant has its own state space (`legal_states`): a record file the pipeline appends to is
judged by presence only, a set of lines or JSON entries can never read as edited, and a surface
another installer owns is never classified here at all.

A row applies when its capability is chosen; a row whose `when` is `Condition.NOT_CHOSEN`
applies exactly when its capability is not, which is how an opt-out is said.

A `SurfaceState` is computed, never stored. Six wire values (`ok`, `absent`, `stale`,
`modified`, `foreign`, `unchecked`); a decision is on the wire for `modified` and for a
`foreign` place the person's own file holds, a reason only for `unchecked`.

Every value is checked once, at construction, so the modules that classify, plan and apply never
re-check a path or a scope. Stdlib only, and 3.9-safe: managed projects run this under a stock
`python3`.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import NoReturn, Union


class Capability(enum.Enum):
    CORE = "core"
    OBSERVABILITY = "observability"
    ARCH = "arch"
    QUALITY = "quality"
    TESTS = "tests"
    CI = "ci"
    AAC = "aac"
    ML = "ml"
    OBSIDIAN = "obsidian"
    CODEX = "codex"
    CURSOR = "cursor"


class Scope(enum.Enum):
    COMMITTED = "committed"
    LOCAL = "local"
    OUTSIDE = "outside"


class Klass(enum.Enum):
    MACHINERY = "machinery"
    RECORD = "record"
    ASSET = "asset"


class Mode(enum.Enum):
    FULL = "full"
    HACKATHON = "hackathon"


class Placement(enum.Enum):
    IN_REPO = "in-repo"
    SIDECAR = "sidecar"


class Condition(enum.Enum):
    """Whether a row applies when its capability is chosen, or when it is not."""

    CHOSEN = "chosen"
    NOT_CHOSEN = "not-chosen"


class Decision(enum.Enum):
    PENDING = "pending"
    KEPT = "kept"


EVERY_MODE: frozenset[Mode] = frozenset(Mode)
EVERY_PLACEMENT: frozenset[Placement] = frozenset(Placement)


@dataclass(frozen=True)
class SurfaceSpec:
    """One surface of the contract. `since` and `changed_in` are contract versions, dotted
    integers, and a surface cannot have changed before it existed."""

    id: str
    scope: Scope
    klass: Klass
    policy: Policy
    since: str
    changed_in: str
    capability: Capability = Capability.CORE
    modes: frozenset[Mode] = field(default=EVERY_MODE)
    placements: frozenset[Placement] = field(default=EVERY_PLACEMENT)
    when: Condition = Condition.CHOSEN

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.id):
            raise ValueError(f"surface id must be one non-blank word, got {self.id!r}")
        _require_members("modes", self.modes, Mode)
        _require_members("placements", self.placements, Placement)
        if not isinstance(self.when, Condition):
            raise TypeError(f"when must be a Condition, got {self.when!r}")
        if self.when is Condition.NOT_CHOSEN and self.capability is Capability.CORE:
            raise ValueError("core is always chosen, so a row cannot wait for it to be absent")
        if _version_key(self.changed_in) < _version_key(self.since):
            raise ValueError(f"changed_in {self.changed_in} precedes since {self.since}")
        _require_scope_fits(self.policy, self.scope)


# --- Policies: how Praxion owns a surface --------------------------------------------------


class Fence(str, enum.Enum):  # noqa: UP042 -- StrEnum is 3.11+, the floor is 3.9
    """What bounds a managed block inside its shared file: a markdown heading, up to the next
    heading of its level, or a top-level YAML key, from the key line through the line before the
    next top-level key. The text is a string so the contract digest can describe it."""

    HEADING = "heading"
    TOP_LEVEL_KEY = "top-level-key"


@dataclass(frozen=True)
class HubPin:
    """The commit of the Praxion hub that a seeded workflow runs `workflow` (`owner/repo/path`) at.
    A seed carrying one is still the project's file, but the `@<commit>` token of its one
    `uses:` line moves with the contract, and nothing else in the file does."""

    workflow: str
    commit: str

    def __post_init__(self) -> None:
        _require_text("workflow", self.workflow)
        if not _COMMIT.fullmatch(self.commit):
            raise ValueError(f"a hub pin names a 40-hex commit, got {self.commit!r}")


@dataclass(frozen=True)
class Declination:
    """A project's own way to decline a seeded file: its policy file `path` holds `key` set to
    `value`. While it does, a missing file is not Praxion's to add; one the project has is
    judged like any seed."""

    path: str
    key: str
    value: str

    def __post_init__(self) -> None:
        _require_repository_path(self.path)
        _require_text("key", self.key)
        _require_text("value", self.value)


@dataclass(frozen=True)
class CreateIfAbsent:
    """A whole file Praxion writes from `template`."""

    path: str
    template: str

    def __post_init__(self) -> None:
        _require_repository_path(self.path)
        _require_template(self.template)


@dataclass(frozen=True)
class ManagedBlock:
    """The fenced region `fence_id` inside a shared file; the text around it is the user's.
    `fence` says what `fence_id` names: a heading (the default) or a top-level key."""

    path: str
    fence_id: str
    template: str
    fence: Fence = Fence.HEADING

    def __post_init__(self) -> None:
        _require_repository_path(self.path)
        _require_text("fence_id", self.fence_id)
        _require_template(self.template)


@dataclass(frozen=True)
class Seed:
    """A record file Praxion creates once; from then on it is the project's, so only its
    presence is Praxion's business. Two exceptions, each declared: `pin` moves the hub commit a
    workflow runs at, and `declined_by` withholds the file from a project that opted out."""

    path: str
    template: str
    pin: HubPin | None = None
    declined_by: Declination | None = None

    def __post_init__(self) -> None:
        _require_repository_path(self.path)
        _require_template(self.template)


@dataclass(frozen=True)
class ManagedHeader:
    """A seeded file whose `region` (a table header, a schema line) Praxion still repairs; rows
    the pipeline appends outside it never count as edits."""

    path: str
    region: str
    template: str

    def __post_init__(self) -> None:
        _require_repository_path(self.path)
        _require_text("region", self.region)
        _require_template(self.template)


@dataclass(frozen=True)
class EnsureLines:
    """Lines that must be present in the `block_id` block of a line-oriented file, and retired
    lines that must be gone. Lines Praxion never shipped are ignored."""

    path: str
    block_id: str
    lines: tuple[str, ...]
    retired: tuple[str, ...]

    def __post_init__(self) -> None:
        _require_repository_path(self.path)
        _require_text("block_id", self.block_id)
        _require_element_sets(self.lines, self.retired)


@dataclass(frozen=True)
class RetiredSetting:
    """A key at `pointer` (RFC 6901) an earlier release wrote with `value`. It is Praxion's to
    remove only while it still holds that value: any other value is the user's choice."""

    pointer: str
    value: str

    def __post_init__(self) -> None:
        _require_pointer(self.pointer)


@dataclass(frozen=True)
class JsonEntries:
    """Entries that must be present in the JSON array at `pointer` (RFC 6901), retired entries
    that must be gone, and retired settings elsewhere in the document that must be gone. Entries
    Praxion never shipped are ignored. A retired setting counts among the row's elements by its
    pointer."""

    path: str
    pointer: str
    entries: tuple[str, ...]
    retired: tuple[str, ...]
    retired_settings: tuple[RetiredSetting, ...] = ()

    def __post_init__(self) -> None:
        _require_repository_path(self.path)
        _require_pointer(self.pointer)
        _require_element_sets(self.entries, self.retired)

    @property
    def retired_elements(self) -> tuple[str, ...]:
        return (*self.retired, *(setting.pointer for setting in self.retired_settings))


JsonScalar = Union[str, bool, int]  # noqa: UP007 -- runtime value, 3.9 floor


@dataclass(frozen=True)
class JsonSetting:
    """The scalar `value` at `pointer` (RFC 6901) of a JSON file; every other key is the
    user's. Judged like a file Praxion wrote, so a value the user changed is kept."""

    path: str
    pointer: str
    value: JsonScalar

    def __post_init__(self) -> None:
        _require_repository_path(self.path)
        _require_pointer(self.pointer)
        if self.pointer == "/":
            raise ValueError("a JSON setting names a key, not the document")
        if not isinstance(self.value, (str, bool, int)):
            raise TypeError(f"a JSON setting's value is a scalar, got {self.value!r}")


@dataclass(frozen=True)
class HookSlot:
    """A whole git hook, by its name in the hooks directory."""

    name: str

    def __post_init__(self) -> None:
        _require_hook_name(self.name)


@dataclass(frozen=True)
class HookBlock:
    """A capability's block inside the composed hook in `slot`."""

    slot: str
    capability_block: str

    def __post_init__(self) -> None:
        _require_hook_name(self.slot)
        _require_text("capability_block", self.capability_block)


@dataclass(frozen=True)
class GitConfig:
    """A git config entry of this clone, `key` set to the rendered `value_template`."""

    key: str
    value_template: str

    def __post_init__(self) -> None:
        if "." not in self.key.strip("."):
            raise ValueError(f"git config key must be section.name, got {self.key!r}")
        _require_text("value_template", self.value_template)


@dataclass(frozen=True)
class Link:
    """A symbolic link at `path` in the working tree pointing at `target`."""

    path: str
    target: str

    def __post_init__(self) -> None:
        _require_repository_path(self.path)
        _require_text("target", self.target)


@dataclass(frozen=True)
class External:
    """A surface another installer owns; it is reported from that installer's `check` and never
    planned here. Each entry point is a command run from the plugin root, with `PROJECT` standing
    for the project's directory; `uninstaller` and `check` are `None` when the owner has none."""

    installer: str
    uninstaller: str | None = None
    check: str | None = None

    def __post_init__(self) -> None:
        _require_text("installer", self.installer)
        for name, command in (("uninstaller", self.uninstaller), ("check", self.check)):
            if command is not None:
                _require_text(name, command)


@dataclass(frozen=True)
class Remote:
    """A surface on a remote service (`kind`); reported, never planned, never fetched."""

    kind: str

    def __post_init__(self) -> None:
        _require_text("kind", self.kind)


Policy = Union[  # noqa: UP007 -- runtime value, 3.9 floor
    CreateIfAbsent,
    ManagedBlock,
    Seed,
    ManagedHeader,
    EnsureLines,
    JsonEntries,
    JsonSetting,
    HookSlot,
    HookBlock,
    GitConfig,
    Link,
    External,
    Remote,
]

# Where an `External` entry point takes the project's directory.
PROJECT = "{project}"

# Hooks, git settings and links are read from markers in this clone only, so a committed claim
# about them would be wrong in every other clone.
_LOCAL_ONLY_POLICIES = (HookSlot, HookBlock, GitConfig, Link)
# A path relative to the repository names a file in it, so such a surface cannot lie outside.
_REPOSITORY_PATH_POLICIES = (
    CreateIfAbsent,
    ManagedBlock,
    Seed,
    ManagedHeader,
    EnsureLines,
    JsonEntries,
    JsonSetting,
)


# --- States: what a surface is found to be -------------------------------------------------


@dataclass(frozen=True)
class Ok:
    """Present and equal to what the installed plugin renders."""


@dataclass(frozen=True)
class Absent:
    """Not there."""


@dataclass(frozen=True)
class Stale:
    """Praxion's, unchanged by the user, behind the current contract."""


@dataclass(frozen=True)
class Modified:
    """Praxion installed it and the user changed it; `decision` is derived, never stored."""

    decision: Decision

    def __post_init__(self) -> None:
        if not isinstance(self.decision, Decision):
            raise TypeError(f"decision must be a Decision, got {self.decision!r}")


@dataclass(frozen=True)
class Foreign:
    """Its path or slot holds something Praxion did not install; `evidence` says what.

    `decision` is set when the person's own file holds a place Praxion writes a file, block or
    setting to: theirs to keep or to hand to Praxion, so it waits on them until a keep is
    recorded. It is `None` where there is nothing to decide, and the place is still unresolved:
    `chainable` marks a hook slot that `apply` resolves by chaining the occupant behind Praxion's
    hook; any other (a directory, a link elsewhere, a workflow Praxion cannot move) is the
    person's to move."""

    evidence: str
    decision: Decision | None = None
    chainable: bool = False

    def __post_init__(self) -> None:
        _require_text("evidence", self.evidence)
        if self.decision is not None and not isinstance(self.decision, Decision):
            raise TypeError(f"decision must be a Decision or None, got {self.decision!r}")
        if self.chainable and self.decision is not None:
            raise ValueError("a chainable place is not the person's to decide")


@dataclass(frozen=True)
class Unchecked:
    """It could not be inspected; produced only by a reading that failed."""

    reason: str

    def __post_init__(self) -> None:
        _require_text("reason", self.reason)


SurfaceState = Union[Ok, Absent, Stale, Modified, Foreign, Unchecked]  # noqa: UP007 -- runtime value, 3.9 floor

_EVERY_STATE: frozenset[type] = frozenset({Ok, Absent, Stale, Modified, Foreign, Unchecked})
_PRESENCE_ONLY: frozenset[type] = frozenset({Absent, Ok})
# A pinned seed is behind when its hub commit is, and foreign when its `uses:` line is not one
# Praxion's pin can move.
_PINNED_SEED: frozenset[type] = frozenset({Absent, Ok, Stale, Foreign})
# Judged by set inclusion or by markers: there is no "the user's version" to keep, so a
# difference is always work for Praxion (stale), never an edit.
_NEVER_MODIFIED: frozenset[type] = _EVERY_STATE - {Modified}
_OWNED_ELSEWHERE: frozenset[type] = frozenset()


def legal_states(policy: Policy) -> frozenset[type]:
    """The state kinds a surface under `policy` can be classified into."""
    if isinstance(policy, (CreateIfAbsent, ManagedBlock, ManagedHeader, JsonSetting)):
        return _EVERY_STATE
    if isinstance(policy, Seed):
        return _PINNED_SEED if policy.pin is not None else _PRESENCE_ONLY
    if isinstance(policy, (EnsureLines, JsonEntries, HookSlot, HookBlock, GitConfig, Link)):
        return _NEVER_MODIFIED
    if isinstance(policy, (External, Remote)):
        return _OWNED_ELSEWHERE
    _unreachable(policy)


def state_to_wire(state: SurfaceState) -> dict[str, str]:
    """The JSON row fields of a state: `decision` on modified and on a held foreign place,
    `reason` only on unchecked."""
    if isinstance(state, Ok):
        return {"state": "ok"}
    if isinstance(state, Absent):
        return {"state": "absent"}
    if isinstance(state, Stale):
        return {"state": "stale"}
    if isinstance(state, Modified):
        return {"state": "modified", "decision": state.decision.value}
    if isinstance(state, Foreign):
        if state.decision is None:
            return {"state": "foreign"}
        return {"state": "foreign", "decision": state.decision.value}
    if isinstance(state, Unchecked):
        return {"state": "unchecked", "reason": state.reason}
    _unreachable(state)


def awaits_decision(state: SurfaceState) -> bool:
    """The person's own text where Praxion has something to offer, with no keep recorded."""
    return isinstance(state, (Modified, Foreign)) and state.decision is Decision.PENDING


def is_unmet(state: SurfaceState) -> bool:
    """Praxion has work left here: a surface to add or bring up to date, or a place someone else's
    file holds that no keep covers. Nothing counts as set up while a place is held and unresolved,
    whether `apply` chains its occupant or the person has to move it."""
    return isinstance(state, (Absent, Stale)) or (
        isinstance(state, Foreign) and state.decision is None
    )


# --- Construction checks -------------------------------------------------------------------

_ID = re.compile(r"\S+")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_VERSION = re.compile(r"\d+(?:\.\d+)*")


def _require_scope_fits(policy: Policy, scope: Scope) -> None:
    legal_states(policy)  # an unknown variant stops here, before any scope is judged
    if isinstance(policy, _LOCAL_ONLY_POLICIES) and scope is not Scope.LOCAL:
        raise ValueError(f"{type(policy).__name__} is local machinery, got scope {scope.value}")
    if isinstance(policy, Remote) and scope is not Scope.OUTSIDE:
        raise ValueError(f"Remote lies outside the repository, got scope {scope.value}")
    if isinstance(policy, _REPOSITORY_PATH_POLICIES) and scope is Scope.OUTSIDE:
        raise ValueError(
            f"{type(policy).__name__} names a file inside the repository, got scope outside"
        )


def _require_repository_path(path: str) -> None:
    if not _is_relative_inside(path):
        raise ValueError(f"path must be relative and inside the repository, got {path!r}")


def _require_template(template: str) -> None:
    if not _is_relative_inside(template):
        raise ValueError(f"template must be relative and inside the plugin, got {template!r}")


def _is_relative_inside(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return bool(parts) and not PurePosixPath(path).is_absolute() and ".." not in parts


def _require_text(name: str, value: str) -> None:
    if not value.strip():
        raise ValueError(f"{name} must not be blank")


def _require_pointer(pointer: str) -> None:
    if not pointer.startswith("/"):
        raise ValueError(f"JSON pointer must start at the document root, got {pointer!r}")


def _require_hook_name(name: str) -> None:
    if not name.strip() or name in (".", "..") or "/" in name:
        raise ValueError(f"hook name must be a bare file name, got {name!r}")


def _require_element_sets(required: tuple[str, ...], retired: tuple[str, ...]) -> None:
    if not isinstance(required, tuple) or not isinstance(retired, tuple):
        raise TypeError("elements must be given as a tuple")
    if not required:
        raise ValueError("a set-valued policy needs at least one required element")
    overlap = set(required) & set(retired)
    if overlap:
        raise ValueError(f"elements both required and retired: {sorted(overlap)}")


def _require_members(name: str, values: frozenset[enum.Enum], kind: type) -> None:
    if (
        not isinstance(values, frozenset)
        or not values
        or not all(isinstance(value, kind) for value in values)
    ):
        raise ValueError(f"{name} must be a non-empty set of {kind.__name__}, got {values!r}")


def _version_key(version: str) -> tuple[int, ...]:
    if not _VERSION.fullmatch(version):
        raise ValueError(f"contract version must be dotted integers, got {version!r}")
    return tuple(int(part) for part in version.split("."))


def _unreachable(value: NoReturn) -> NoReturn:
    """Closes an exhaustive `isinstance` chain; `typing.assert_never` is 3.11+."""
    raise AssertionError(f"unhandled case: {value!r}")
