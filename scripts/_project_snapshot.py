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

The values a reading takes are in `_project_snapshot_readings` and the pure readings of text in
`_project_snapshot_text`; both are re-exported here, so every name stays importable from this module.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import NoReturn

from _exit_contract import EnvironmentProblem
from _git_runner import GitUnavailableError, run_git
from _hook_files import GATE_FILENAME
from _project_answers import DetectedSignals
from _project_contract import Contract
from _project_snapshot_readings import (
    ConfigValue,
    Content,
    Declined,
    Elements,
    HookDirectory,
    HookSlotReading,
    LinkTarget,
    Missing,
    Occupied,
    Reading,
    RegionAbsent,
    SlotKind,
    Unreadable,
    WrapperChain,  # noqa: F401 -- re-exported: importers read it here
)
from _project_snapshot_text import (
    block_digest,  # noqa: F401 -- re-exported: importers read it here
    bytes_digest,
    declared_region,
    declared_value,
    fenced_digest,
    hub_pin_pattern,  # noqa: F401 -- re-exported: importers read it here
    json_array_at,
    json_lookup,
    json_value_at,
    parse_porcelain_z,
    pinned_commits,
    present_lines,
    read_wrapper,
    setting_digest,
    text_digest,
)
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


# --- Hooks and the working tree -------------------------------------------------------------


def marked_blocks(text: str) -> frozenset[str]:
    """The capability blocks marked, opened and closed, in a composed hook."""
    return frozenset(match.group("name") for match in _HOOK_BLOCK.finditer(text))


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
