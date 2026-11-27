"""One read of a repository into an immutable `ProjectSnapshot`: the gather step of the project
lifecycle. Everything that classifies, plans or renders afterwards is pure over this value.

`gather(start, contract)` takes the repository root from the project's root, a subdirectory or a
linked worktree (all three agree: the main checkout; a Praxion checkout is the one exception, read
at the top level the run starts in), then reads each thing the contract names exactly once:

- the stamp, parsed (`StampReading`, or `None` for a project Praxion never touched);
- one `Reading` per contract row that lives in a file, a git setting or a link: the hash of the
  bytes, of the declared region or of the JSON value at a row's pointer, or which of the row's
  own elements are present;
- the hook slots with their markers (`core.hooksPath`, what the slot holds, its hash, the
  capability blocks marked in it, the `.pre-praxion` sibling);
- the tracked paths with uncommitted changes;
- and, only when no answers are recorded, `DetectedSignals`: with recorded answers nothing is
  detected, so a later plan cannot change because the machine did.

The readings state what was found and never judge it: `Content` carries a digest, and whether
that digest is the current render, a past one or the user's own is the classifier's call. The
digest helpers (`bytes_digest`, `block_digest`, `declared_region`, `text_digest`,
`setting_digest`) are public so
the classifier hashes a template the way a live file was hashed here.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import hashlib
import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import NoReturn, Union

from _exit_contract import EnvironmentProblem
from _git_runner import GitUnavailableError, run_git
from _hook_composition import COMPOSED_SLOT, chain_call_marker, is_chaining_wrapper
from _hook_files import GATE_FILENAME
from _project_answers import DetectedSignals
from _project_contract import Contract
from _project_stamp import (
    NOT_RECORDED,
    STAMP_PATH,
    LegacyStamp,
    Profile,
    Stamp,
    StampReading,
    StampUnreadable,
    parse_stamp,
)
from _project_surface import (
    CreateIfAbsent,
    Declination,
    EnsureLines,
    External,
    Fence,
    GitConfig,
    HookBlock,
    HookSlot,
    HubPin,
    JsonEntries,
    JsonSetting,
    Link,
    ManagedBlock,
    ManagedHeader,
    Mode,
    Policy,
    Remote,
    Seed,
    SurfaceSpec,
)
from _state_repo import Placement as StatePlacement
from _state_repo import resolve_placement
from _yaml_key_block import key_block
from canonical_block_identity import extract_live_body, hash_block_body

PLUGIN_MANIFEST = ".claude-plugin/plugin.json"
PLUGIN_NAME = "praxion"
STATE_DIRECTORY = ".ai-state"
PRE_PRAXION_SUFFIX = ".pre-praxion"
OBSIDIAN_PLUGIN = "obsidian@obsidian-skills"
OBSIDIAN_CLI = "claude"

STACK_MARKERS = (
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
    "package.json",
    "Cargo.toml",
    "go.mod",
)
ARCHITECTURE_DOCUMENTS = (f"{STATE_DIRECTORY}/DESIGN.md", "docs/architecture.md")
ML_ENTRY_POINTS = ("train.py", "prepare.py")
ML_DEPENDENCY_FILES = ("pyproject.toml", "requirements.txt", "setup.py", "Pipfile")
ML_PROGRAM_FILE = "program.md"
_ML_FRAMEWORKS = re.compile(r"torch|jax|tensorflow")
# A bare `program.md` is not an ML signal: the name is generic, so its text must say so.
_ML_VOCABULARY = re.compile(r"train|checkpoint|epoch|gpu|loss|dataset|ml-training", re.IGNORECASE)

# `# >>> praxion:<capability> >>>` ... `# <<< praxion:<capability> <<<`, as the composed hook
# writes them; a block whose closing marker is gone is not Praxion's any more.
_HOOK_BLOCK = re.compile(
    r"^# >>> praxion:(?P<name>[\w-]+) >>>$.*?^# <<< praxion:(?P=name) <<<$",
    re.MULTILINE | re.DOTALL,
)
_RENAME_OR_COPY = ("R", "C")


class Kind(enum.Enum):
    MANAGED = "managed"
    PLUGIN_SOURCE = "plugin-source"
    UNMANAGED = "unmanaged"


# --- Readings: what a surface's place in the repository holds ------------------------------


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


# --- The snapshot ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProjectSnapshot:
    """The repository as read once. `surfaces` holds a reading for each contract row that lives
    in a file, a setting or a link, keyed by row id; hook rows are read into `hooks`, and an
    `External` or `Remote` row is read by its owner. `signals` is `None` whenever answers are
    recorded, unless they record hackathon mode."""

    root: Path
    is_praxion_checkout: bool
    placement: StatePlacement
    stamp: StampReading | None
    surfaces: Mapping[str, Reading]
    hooks: HookDirectory
    dirty_tracked_paths: frozenset[str]
    signals: DetectedSignals | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "surfaces", MappingProxyType(dict(self.surfaces)))

    @property
    def profile(self) -> Profile:
        """The profile whose rows this project is brought to: a Praxion checkout is the plugin
        source, whatever its stamp records."""
        return Profile.PLUGIN_SOURCE if self.is_praxion_checkout else Profile.MANAGED

    @property
    def kind(self) -> Kind:
        if self.is_praxion_checkout:
            return Kind.PLUGIN_SOURCE
        return Kind.UNMANAGED if self.stamp is None else Kind.MANAGED


class NotARepository(EnvironmentProblem):
    """The path is not inside a git repository."""

    code = "not-a-repo"
    fixes = ("git init",)

    def __init__(self, path: Path) -> None:
        super().__init__(f"{path} is not inside a git repository.")
        self.cause = str(self)


class GitFailed(EnvironmentProblem):
    """Git ran and could not answer a question the snapshot needs."""

    code = "git-failed"
    fixes = ("git status",)

    def __init__(self, cause: str) -> None:
        super().__init__(cause)
        self.cause = cause


def gather(
    start: Path,
    contract: Contract,
    *,
    plugin_registry: Path | None = None,
    search_path: str | None = None,
) -> ProjectSnapshot:
    """Read the project containing `start` against `contract`. `plugin_registry` (default
    `~/.claude/plugins/installed_plugins.json`) and `search_path` (default `PATH`) are where the
    Obsidian signals are looked for, and are read only for a project with no recorded answers or
    with hackathon mode recorded."""
    root = project_root(start)
    stamp = _read_stamp(root, contract)
    rows = contract.every_row
    return ProjectSnapshot(
        root=root,
        is_praxion_checkout=_is_praxion_checkout(root),
        placement=resolve_placement(root),
        stamp=stamp,
        surfaces=_read_surfaces(root, rows),
        hooks=_read_hooks(root, _hook_names(rows)),
        dirty_tracked_paths=_dirty_tracked_paths(root),
        signals=_detect_signals(root, plugin_registry, search_path)
        if _needs_signals(stamp)
        else None,
    )


def project_root(start: Path) -> Path:
    """The root of the project containing `start`: the main checkout's, whether `start` is the
    root, a subdirectory or a linked worktree of it. A Praxion checkout is read at its own top
    level instead, a linked worktree's included: each one is the plugin source a run there means
    to manage. A repository whose common directory is not a `.git` is taken at its top level."""
    try:
        result = run_git(start, "rev-parse", "--show-toplevel", "--git-common-dir")
    except GitUnavailableError as error:
        raise NotARepository(start) from error
    if result.returncode != 0:
        raise NotARepository(start)
    toplevel_text, relative_common_dir = result.stdout.splitlines()
    toplevel = Path(toplevel_text).resolve()
    common_dir = (start / relative_common_dir).resolve()
    if common_dir.name != ".git" or _is_praxion_checkout(toplevel):
        return toplevel
    return common_dir.parent


# --- The stamp ------------------------------------------------------------------------------


def _read_stamp(root: Path, contract: Contract) -> StampReading | None:
    """A record directory with no stamp is a v0 project: it is read as such here, because
    `parse_stamp` only reads a file that exists."""
    try:
        text = (root / STAMP_PATH).read_text(encoding="utf-8")
    except FileNotFoundError:
        return LegacyStamp(NOT_RECORDED) if (root / STATE_DIRECTORY).is_dir() else None
    except (OSError, UnicodeDecodeError) as error:
        raise StampUnreadable(str(error)) from error
    return parse_stamp(text, contract.every_row, contract.version)


def _needs_signals(stamp: StampReading | None) -> bool:
    """No answers recorded, or hackathon mode recorded, which a promotion preselects from."""
    if isinstance(stamp, Stamp):
        return stamp.answers.mode is Mode.HACKATHON
    return stamp is None or isinstance(stamp, LegacyStamp)


def _is_praxion_checkout(root: Path) -> bool:
    return _names_praxion(root / PLUGIN_MANIFEST)


def _names_praxion(manifest: Path) -> bool:
    try:
        return json.loads(manifest.read_text(encoding="utf-8")).get("name") == PLUGIN_NAME
    except (OSError, ValueError, AttributeError):
        return False


# --- The surfaces ---------------------------------------------------------------------------


def _read_surfaces(root: Path, rows: Iterable[SurfaceSpec]) -> dict[str, Reading]:
    readings = ((spec.id, _read_surface(root, spec.policy)) for spec in rows)
    return {surface_id: reading for surface_id, reading in readings if reading is not None}


def _read_surface(root: Path, policy: Policy) -> Reading | None:
    if isinstance(policy, CreateIfAbsent):
        return _from_bytes(root / policy.path, lambda data: Content(bytes_digest(data)))
    if isinstance(policy, Seed):
        return _seed_reading(root, policy)
    if isinstance(policy, ManagedBlock):
        return _from_bytes(
            root / policy.path,
            lambda data: _region(
                fenced_digest(data.decode("utf-8"), policy.fence_id, policy.fence)
            ),
        )
    if isinstance(policy, ManagedHeader):
        return _from_bytes(root / policy.path, lambda data: _header_reading(data, policy.region))
    if isinstance(policy, EnsureLines):
        wanted = (*policy.lines, *policy.retired)
        return _from_bytes(
            root / policy.path, lambda data: Elements(present_lines(data.decode("utf-8"), wanted))
        )
    if isinstance(policy, JsonEntries):
        return _from_bytes(root / policy.path, lambda data: _entries_reading(data, policy))
    if isinstance(policy, JsonSetting):
        return _from_bytes(root / policy.path, lambda data: _setting_reading(data, policy.pointer))
    if isinstance(policy, GitConfig):
        return _read_config(root, policy.key)
    if isinstance(policy, Link):
        return _read_link(root / policy.path)
    if isinstance(policy, (HookSlot, HookBlock, External, Remote)):
        return None
    _unreachable(policy)


def _seed_reading(root: Path, policy: Seed) -> Reading:
    reading = _from_bytes(root / policy.path, lambda data: _seed_content(data, policy))
    if isinstance(reading, Missing) and _declines(root, policy.declined_by):
        return Declined()
    return reading


def _seed_content(data: bytes, policy: Seed) -> Reading:
    if policy.pin is None:
        return Content(bytes_digest(data))
    return _pin_reading(data.decode("utf-8"), policy.pin)


def _pin_reading(text: str, pin: HubPin) -> Reading:
    """The commit a pinned workflow runs at, as the region the row watches: present when exactly
    one `uses:` line runs the hub's workflow at a 40-hex commit. Any other file is not one whose
    pin Praxion can move: a foreign hub, a branch or tag, a path inside the repository, a renamed
    workflow or several pinned lines."""
    commits = pinned_commits(text, pin.workflow)
    if len(commits) == 1:
        return Content(text_digest(commits[0]))
    workflow = pin.workflow.rsplit("/", 1)[-1]
    return Occupied(f"{len(commits)} lines run the hub's {workflow} at a pinned commit")


def _declines(root: Path, declination: Declination | None) -> bool:
    if declination is None:
        return False
    data = _read_bytes(root / declination.path)
    if not isinstance(data, bytes):
        return False
    return declared_value(data.decode("utf-8", errors="replace"), declination.key) == (
        declination.value
    )


def _from_bytes(path: Path, read: Callable[[bytes], Reading]) -> Reading:
    data = _read_bytes(path)
    if not isinstance(data, bytes):
        return data
    try:
        return read(data)
    except ValueError as error:  # a decoding failure is one; so is a document that is not JSON
        return Unreadable(f"{path.name} cannot be read: {error}")


def _read_bytes(path: Path) -> bytes | Missing | Occupied | Unreadable:
    try:
        if path.is_symlink() and not path.exists():
            return Unreadable(f"{path.name} is a link that leads nowhere")
        if not path.exists():
            return Missing()
        if path.is_dir():
            return Occupied("a directory")
        return path.read_bytes()
    except OSError as error:
        return Unreadable(f"{path.name} cannot be read: {error.strerror or error}")


def _region(digest: str | None) -> Reading:
    return RegionAbsent() if digest is None else Content(digest)


def _header_reading(data: bytes, region: str) -> Reading:
    found = declared_region(data.decode("utf-8"), region)
    return RegionAbsent() if found is None else Content(text_digest(found), bytes_digest(data))


def _entries_reading(data: bytes, policy: JsonEntries) -> Reading:
    text = data.decode("utf-8")
    entries = json_array_at(text, policy.pointer)
    wanted = {*policy.entries, *policy.retired}
    present = {entry for entry in entries if entry in wanted}
    present |= {
        setting.pointer
        for setting in policy.retired_settings
        if json_value_at(text, setting.pointer) == setting.value
    }
    return Elements(frozenset(present))


def _setting_reading(data: bytes, pointer: str) -> Reading:
    found, value = json_lookup(data.decode("utf-8"), pointer)
    return Content(setting_digest(value)) if found else RegionAbsent()


def _read_link(path: Path) -> Reading:
    try:
        if path.is_symlink():
            return LinkTarget(os.readlink(path))
        return Missing() if not path.exists() else Occupied("not a link")
    except OSError as error:
        return Unreadable(f"{path.name} cannot be read: {error.strerror or error}")


def _read_config(root: Path, key: str) -> Reading:
    result = _git(root, "config", "--local", "--get", key)
    if result.returncode == 0:
        return ConfigValue(result.stdout.rstrip("\n"))
    if result.returncode == 1:  # git's answer for a key that is not set
        return ConfigValue(None)
    return Unreadable(f"git config {key} failed: {result.stderr.strip()}")


# --- Pure readings of text ------------------------------------------------------------------


def bytes_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def text_digest(text: str) -> str:
    return bytes_digest(text.encode("utf-8"))


def block_digest(text: str, heading: str) -> str | None:
    """The identity hash of the block under `heading` (its body up to the next `## `
    heading, whitespace-normalized), `None` when the heading is not in `text`."""
    body = extract_live_body(text, heading)
    return None if body is None else hash_block_body(body)


def fenced_digest(text: str, fence_id: str, fence: Fence) -> str | None:
    """The identity hash of the block `fence_id` names in `text`, by the way `fence` bounds it;
    `None` when the block is not there."""
    if fence is Fence.HEADING:
        return block_digest(text, fence_id)
    region = key_block(text, fence_id)
    return None if region is None else text_digest(region)


def pinned_commits(text: str, workflow: str) -> list[str]:
    """The 40-hex commits `uses:` lines of `text` run the hub's `workflow` at, in order."""
    return [match.group(1) for match in hub_pin_pattern(workflow).finditer(text)]


def hub_pin_pattern(workflow: str) -> re.Pattern[str]:
    """A `uses:` line running `workflow` at a 40-hex commit: group 1 is the commit."""
    return re.compile(rf"uses:[ \t]*{re.escape(workflow)}@([0-9a-f]{{40}})(?![0-9A-Za-z])")


def declared_value(text: str, key: str) -> str | None:
    """The first value `key` is given in a YAML `text`, its trailing comment dropped; `None`
    when no line gives one. Read by line, since a policy file is the project's to lay out."""
    found = re.search(rf"^[ \t]*{re.escape(key)}:[ \t]*([^\s#]*)", text, re.MULTILINE)
    return found.group(1) if found else None


def declared_region(text: str, region: str) -> str | None:
    """The part of `text` a `ManagedHeader` row watches. A region that opens with `|` is a
    table header: the file's first table line. Any other region is a label, which is its own
    live text, present when a line begins with it. `None` when the file lacks it."""
    lines = text.splitlines()
    if region.startswith("|"):
        return next((line.rstrip() for line in lines if line.startswith("|")), None)
    return region if any(line.startswith(region) for line in lines) else None


def present_lines(text: str, wanted: Iterable[str]) -> frozenset[str]:
    """The `wanted` lines found in `text`, compared without surrounding whitespace. A line
    counts anywhere in the file: git reads an ignore or attributes file as one list."""
    found = {line.strip() for line in text.splitlines()}
    return frozenset(line for line in wanted if line.strip() in found)


def setting_digest(value: object) -> str:
    """The hash of a JSON value, the same for every layout of the document that holds it."""
    return text_digest(json.dumps(value, sort_keys=True, separators=(",", ":")))


def json_value_at(text: str, pointer: str) -> object:
    """The value at the RFC 6901 `pointer`, `None` when the document has no such key. A
    document that is not JSON raises `ValueError`."""
    return json_lookup(text, pointer)[1]


def json_lookup(text: str, pointer: str) -> tuple[bool, object]:
    """Whether the document has the RFC 6901 `pointer`, and the value there (`None` when it has
    not), so a key holding `null` is told from a missing one. A document that is not JSON
    raises `ValueError`."""
    node: object = json.loads(text)
    for token in pointer.split("/")[1:]:
        key = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or key not in node:
            return False, None
        node = node[key]
    return True, node


def json_array_at(text: str, pointer: str) -> list[str]:
    """The string elements of the array at the RFC 6901 `pointer`; empty when the document has
    no such key. A document that is not JSON, or a pointer that leads to a non-array, raises
    `ValueError`."""
    node = json.loads(text)
    for token in pointer.split("/")[1:]:
        key = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict):
            raise ValueError(f"{pointer} passes through a value that is not an object")
        if key not in node:
            return []
        node = node[key]
    if not isinstance(node, list):
        raise ValueError(f"{pointer} is not an array")
    return [element for element in node if isinstance(element, str)]


def marked_blocks(text: str) -> frozenset[str]:
    """The capability blocks marked, opened and closed, in a composed hook."""
    return frozenset(match.group("name") for match in _HOOK_BLOCK.finditer(text))


def read_wrapper(text: str, hook_name: str, *, gate_file_present: bool) -> WrapperChain | None:
    """`None` for a hook that is not Praxion's chaining wrapper. For one that is, whether its
    chain call still runs Praxion's step: the commit gate runs the gate file written beside the
    wrapper, so that file must be there; a finalize hook sources the plugin's dispatcher."""
    if not is_chaining_wrapper(text):
        return None
    if hook_name == COMPOSED_SLOT:
        intact = GATE_FILENAME in text and gate_file_present
    else:
        intact = chain_call_marker(hook_name) in text
    return WrapperChain.INTACT if intact else WrapperChain.BEHIND


def parse_porcelain_z(output: str) -> frozenset[str]:
    """The paths in `git status --porcelain=v1 -z` output: for a rename or a copy both the new
    path and the one it came from, which follows as its own record."""
    paths: set[str] = set()
    records = iter(record for record in output.split("\0") if record)
    for record in records:
        paths.add(record[3:])
        if record[0] in _RENAME_OR_COPY or record[1] in _RENAME_OR_COPY:
            paths.add(next(records, ""))
    paths.discard("")
    return frozenset(paths)


# --- Hooks and the working tree -------------------------------------------------------------


def _hook_names(rows: Iterable[SurfaceSpec]) -> frozenset[str]:
    names: set[str] = set()
    for spec in rows:
        if isinstance(spec.policy, HookSlot):
            names.add(spec.policy.name)
        elif isinstance(spec.policy, HookBlock):
            names.add(spec.policy.slot)
    return frozenset(names)


def _read_hooks(root: Path, names: Iterable[str]) -> HookDirectory:
    configured = _git(root, "config", "--get", "core.hooksPath").stdout.strip() or None
    directory = _hooks_directory(root, configured)
    return HookDirectory(
        directory=directory,
        configured_path=configured,
        slots={name: _read_hook_slot(directory, name) for name in sorted(names)},
    )


def _hooks_directory(root: Path, configured: str | None) -> Path:
    if configured is not None:
        return (root / configured).resolve()  # an absolute value replaces `root` in the join
    result = _git(root, "rev-parse", "--git-common-dir")
    if result.returncode != 0:
        raise GitFailed(f"git could not name the common directory of {root}")
    return (root / result.stdout.strip() / "hooks").resolve()


def _read_hook_slot(directory: Path, name: str) -> HookSlotReading:
    slot = directory / name
    sibling = (directory / f"{name}{PRE_PRAXION_SUFFIX}").exists()
    data = _read_bytes(slot)
    if isinstance(data, Missing):
        return HookSlotReading(SlotKind.ABSENT, pre_praxion_sibling=sibling)
    if not isinstance(data, bytes):
        return HookSlotReading(
            SlotKind.OTHER, symlink_target=_link_target(slot), pre_praxion_sibling=sibling
        )
    text = data.decode("utf-8", errors="replace")
    gate_text = _read_gate_file(directory)
    wrapper = read_wrapper(text, name, gate_file_present=gate_text is not None)
    # Behind a chaining wrapper the composed commit gate is the file beside it, never the slot.
    composed = gate_text if wrapper is not None and gate_text is not None else text
    return HookSlotReading(
        SlotKind.FILE,
        digest=bytes_digest(data),
        blocks=marked_blocks(composed),
        symlink_target=_link_target(slot),
        pre_praxion_sibling=sibling,
        wrapper=wrapper,
        base_digest=_base_digest(text),
    )


def _link_target(slot: Path) -> str | None:
    """Where `slot` links to, as written, or `None` when it is not a link."""
    return os.readlink(slot) if slot.is_symlink() else None


def _read_gate_file(directory: Path) -> str | None:
    """The commit gate file a chaining wrapper runs, `None` when it is not a readable file."""
    try:
        return (directory / GATE_FILENAME).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _base_digest(text: str) -> str | None:
    """The digest of `text` up to its first marked block; `None` when it has none. The composer
    writes one blank line before each block, and that line belongs to the block.

    Checklist: `_hook_composition._marked_block` owns that separator; change both together."""
    first = _HOOK_BLOCK.search(text)
    if first is None:
        return None
    return text_digest(text[: first.start()].removesuffix("\n"))


def _dirty_tracked_paths(root: Path) -> frozenset[str]:
    result = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=no")
    if result.returncode != 0:
        raise GitFailed(f"git status failed in {root}: {result.stderr.strip()}")
    return parse_porcelain_z(result.stdout)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    try:
        return run_git(root, *args)
    except GitUnavailableError as error:
        raise GitFailed(str(error)) from error


# --- Signals: what a project never set up shows about itself -------------------------------


def _detect_signals(
    root: Path, plugin_registry: Path | None, search_path: str | None
) -> DetectedSignals:
    return DetectedSignals(
        new_project=all(child.name == ".git" for child in root.iterdir()),
        stack_detected=any((root / marker).is_file() for marker in STACK_MARKERS),
        architecture_documented=any((root / path).is_file() for path in ARCHITECTURE_DOCUMENTS),
        ml_signals=_has_ml_signals(root),
        obsidian_available=_obsidian_available(plugin_registry, search_path),
    )


def _has_ml_signals(root: Path) -> bool:
    if any((root / entry).is_file() for entry in ML_ENTRY_POINTS):
        return True
    if any(_text_matches(root / name, _ML_FRAMEWORKS) for name in ML_DEPENDENCY_FILES):
        return True
    return _text_matches(root / ML_PROGRAM_FILE, _ML_VOCABULARY)


def _text_matches(path: Path, pattern: re.Pattern[str]) -> bool:
    try:
        return pattern.search(path.read_text(encoding="utf-8", errors="replace")) is not None
    except OSError:
        return False


def _obsidian_available(plugin_registry: Path | None, search_path: str | None) -> bool:
    registry = plugin_registry or Path.home() / ".claude" / "plugins" / "installed_plugins.json"
    return shutil.which(OBSIDIAN_CLI, path=search_path) is not None and _plugin_installed(
        registry, OBSIDIAN_PLUGIN
    )


def _plugin_installed(registry: Path, plugin_id: str) -> bool:
    try:
        plugins = json.loads(registry.read_text(encoding="utf-8")).get("plugins")
    except (OSError, ValueError, AttributeError):
        return False
    return isinstance(plugins, dict) and bool(plugins.get(plugin_id))


def _unreachable(value: NoReturn) -> NoReturn:
    """Closes an exhaustive `isinstance` chain; `typing.assert_never` is 3.11+."""
    raise AssertionError(f"unhandled case: {value!r}")
