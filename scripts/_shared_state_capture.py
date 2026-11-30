"""Reads the machine into a `Snapshot`: the one place the shared-state check touches it.

`resolve_locations` pins the four places a check reads (the git common directory the checkout
shares with its linked worktrees, the Praxion home, the Claude directory), and `capture` turns
them into the immutable snapshot that `_shared_state.compare` trusts. What it reads, per surface:

    hooks, praxion-hooks   every entry of the common directory's two hook directories (a file's
                           digest and executable bit, a link and its target, a directory)
    git-config             one entry per key of the common directory's configuration, as git
                           spells it; values are kept only for the two keys a restore reads
    praxion-home           every file and directory, except a state store's inside (a store is one
                           `Store` entry) and the registry's write lock
    claude                 `settings.json`, `CLAUDE.md` (link, target and the target's bytes) and
                           `plugins/installed_plugins.json`

It fails closed. An entry it cannot read becomes `Unreadable(reason)`, which a comparison always
reports and a reference refuses; a common directory it cannot resolve raises
`CommonDirUnresolvedError`, which every caller turns into a refusal. A reason names the operating
system's error and never a watched file's contents.

Two surfaces whose own listing fails are named `.` (`SOURCE_ENTRY`): the directory, or the whole
configuration file, rather than one entry in it.

Stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
from collections.abc import Collection, Mapping
from pathlib import Path, PurePosixPath
from typing import Optional

from _git_runner import GitUnavailableError, run_git
from _project_registry import LOCK_SUFFIX, REGISTRY_RELATIVE_PATH
from _shared_state import (
    HOOKS_PATH_KEY,
    MERGE_DRIVER_KEY,
    Absent,
    Directory,
    Entry,
    EntryState,
    File,
    Link,
    Locations,
    Snapshot,
    Store,
    Surface,
    Unreadable,
    Values,
)

PRAXION_HOME_VARIABLE = "PRAXION_HOME"
CLAUDE_DIR_VARIABLE = "CLAUDE_CONFIG_DIR"
CLAUDE_DIRNAME = ".claude"

HOOKS_DIRNAME = "hooks"
# Checklist: the wrapper directory `install_git_hooks.py` writes when another hook manager owns
# the hook location; `test__shared_state_capture.py` holds this equal to its `WRAPPER_DIRNAME`.
PRAXION_HOOKS_DIRNAME = "praxion-hooks"
CONFIG_FILENAME = "config"

# Values are read back by a restore for these two keys only; every other key keeps a fingerprint.
KEYS_WITH_VALUES = frozenset({MERGE_DRIVER_KEY, HOOKS_PATH_KEY})

STORES_DIRNAME = "sidecars"
REGISTRY_LOCK_NAME = REGISTRY_RELATIVE_PATH.name + LOCK_SUFFIX

CLAUDE_INSTRUCTIONS = "CLAUDE.md"
CLAUDE_FILES = ("settings.json", CLAUDE_INSTRUCTIONS, "plugins/installed_plugins.json")

SOURCE_ENTRY = "."
READ_CHUNK_BYTES = 1 << 16
# What `errors="replace"` leaves in text git printed from bytes that were not UTF-8.
REPLACEMENT_CHARACTER = "�"


class CommonDirUnresolvedError(Exception):
    """The git common directory cannot be resolved, so nothing can be compared: callers refuse."""

    def __init__(self, checkout: Path, reason: str) -> None:
        self.checkout = checkout
        self.reason = reason
        super().__init__(f"cannot resolve the git common directory of {checkout}: {reason}")


def resolve_locations(checkout: Path, environ: Optional[Mapping[str, str]] = None) -> Locations:  # noqa: UP045
    """The places a check reads for `checkout`, from `environ` (the process's, by default)."""
    env = os.environ if environ is None else environ
    home = _user_home(env)
    return Locations(
        checkout=checkout,
        common_dir=_git_common_dir(checkout),
        praxion_home=_location(
            env.get(PRAXION_HOME_VARIABLE), home / REGISTRY_RELATIVE_PATH.parent
        ),
        claude_dir=_location(env.get(CLAUDE_DIR_VARIABLE), home / CLAUDE_DIRNAME),
    )


def capture(locations: Locations, existing_stores: Collection[str]) -> Snapshot:
    """Every watched entry's state. `existing_stores` are the Praxion-home-relative names
    (`sidecars/<name>`) of the state stores the reference holds; each is one `Store` entry, and
    any other store is walked in full."""
    if not locations.common_dir.is_dir():
        raise CommonDirUnresolvedError(locations.checkout, "the directory is gone")
    common = locations.common_dir
    states: dict[Entry, EntryState] = {}
    states.update(_directory_states(Surface.HOOKS, common / HOOKS_DIRNAME))
    states.update(_directory_states(Surface.PRAXION_HOOKS, common / PRAXION_HOOKS_DIRNAME))
    states.update(_config_states(common))
    states.update(_home_states(locations.praxion_home, frozenset(existing_stores)))
    states.update(_claude_states(locations.claude_dir))
    present = {entry: state for entry, state in states.items() if not isinstance(state, Absent)}
    return Snapshot(locations, present)


# --- Locations ---------------------------------------------------------------------------------


def _user_home(env: Mapping[str, str]) -> Path:
    return Path(env.get("HOME") or Path.home())


def _location(configured: Optional[str], default: Path) -> Path:  # noqa: UP045
    """The configured directory made absolute, else the default; empty counts as not set."""
    if not configured:
        return default
    return Path(os.path.abspath(os.path.expanduser(configured)))


def _git_common_dir(checkout: Path) -> Path:
    try:
        result = run_git(checkout, "rev-parse", "--path-format=absolute", "--git-common-dir")
    except (GitUnavailableError, ValueError) as error:
        raise CommonDirUnresolvedError(checkout, str(error)) from error
    if result.returncode != 0:
        raise CommonDirUnresolvedError(checkout, _first_line(result.stderr) or "git refused")
    printed = result.stdout.rstrip("\n")
    if not printed or not Path(printed).is_absolute():
        raise CommonDirUnresolvedError(checkout, "git printed no absolute path")
    return Path(printed)


def _first_line(text: str) -> str:
    lines = text.strip().splitlines()
    return lines[0] if lines else ""


# --- Hooks and the Praxion home: files, links and directories ---------------------------------


def _directory_states(surface: Surface, directory: Path) -> dict[Entry, EntryState]:
    """The entries directly inside a hook directory; none when there is no such directory."""
    missing = _unless_present(Entry(surface, SOURCE_ENTRY), directory)
    if missing is not None:
        return missing
    try:
        names = sorted(os.listdir(directory))
    except OSError as error:
        return {Entry(surface, SOURCE_ENTRY): _unreadable(error)}
    return {Entry(surface, name): _read_path(directory / name) for name in names}


def _home_states(home: Path, stores: frozenset[str]) -> dict[Entry, EntryState]:
    missing = _unless_present(Entry(Surface.PRAXION_HOME, SOURCE_ENTRY), home)
    if missing is not None:
        return missing
    states: dict[Entry, EntryState] = {}
    _walk_home(home, "", stores, states)
    return states


def _walk_home(
    directory: Path, prefix: str, stores: frozenset[str], states: dict[Entry, EntryState]
) -> None:
    """Record each entry under `directory`; `prefix` is its home-relative name plus a slash."""
    try:
        names = sorted(os.listdir(directory))
    except OSError as error:
        states[Entry(Surface.PRAXION_HOME, prefix.rstrip("/") or SOURCE_ENTRY)] = _unreadable(error)
        return
    for name in names:
        relative = prefix + name
        if relative == REGISTRY_LOCK_NAME:
            continue
        state = _read_path(directory / name)
        if isinstance(state, Directory) and _is_store(relative, stores):
            state = Store()
        states[Entry(Surface.PRAXION_HOME, relative)] = state
        if isinstance(state, Directory):
            _walk_home(directory / name, relative + "/", stores, states)


def _is_store(relative: str, stores: frozenset[str]) -> bool:
    """A store sits directly under `sidecars/`; a name deeper than that is never one."""
    return relative in stores and PurePosixPath(relative).parent == PurePosixPath(STORES_DIRNAME)


def _unless_present(source: Entry, path: Path) -> Optional[dict[Entry, EntryState]]:  # noqa: UP045
    """`None` when `path` exists (a dangling link included), `{}` when it is truly gone, else
    `source` as `Unreadable`. `os.path.lexists` is not used: it reads any failure to look, a
    permission refusal included, as "no such path", which would report a surface never read as
    absent."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except OSError as error:
        return {source: _unreadable(error)}
    return None


def _read_path(path: Path, target_digest: bool = False) -> EntryState:
    """What `path` is, without following a link; `target_digest` also reads a link's target bytes."""
    try:
        mode = os.lstat(path).st_mode
        if stat.S_ISLNK(mode):
            return Link(os.readlink(path), _digest_of(path) if target_digest else None)
        if stat.S_ISDIR(mode):
            return Directory()
        if stat.S_ISREG(mode):
            return File(_digest_of(path), bool(mode & stat.S_IXUSR))
        return Unreadable("neither a file, a link nor a directory")
    except (FileNotFoundError, NotADirectoryError):
        # Also a link whose target is gone: the link is recorded, with no bytes to digest.
        return _vanished(path, target_digest)
    except OSError as error:
        return _unreadable(error)


def _vanished(path: Path, target_digest: bool) -> EntryState:
    """`Absent` when `path` itself is gone; the bare link when only its target is."""
    if target_digest and os.path.islink(path):
        return Link(os.readlink(path), None)
    return Absent()


def _digest_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(READ_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _unreadable(error: OSError) -> Unreadable:
    return Unreadable(error.strerror or type(error).__name__)


# --- Git configuration -------------------------------------------------------------------------


def _config_states(common_dir: Path) -> dict[Entry, EntryState]:
    config = common_dir / CONFIG_FILENAME
    source = Entry(Surface.GIT_CONFIG, SOURCE_ENTRY)
    missing = _unless_present(source, config)
    if missing is not None:
        return missing
    try:
        result = run_git(common_dir, "config", "--file", str(config), "--list", "-z")
    except (GitUnavailableError, ValueError) as error:
        return {source: Unreadable(str(error))}
    if result.returncode != 0:
        reason = _first_line(result.stderr) or f"git config exited {result.returncode}"
        return {source: Unreadable(reason)}
    return {
        Entry(Surface.GIT_CONFIG, key): _values_state(key, values)
        for key, values in _config_values(result.stdout).items()
    }


def _config_values(listing: str) -> dict[str, list[Optional[str]]]:  # noqa: UP045
    """Each key's values in file order from `--list -z`: `key\\nvalue\\0`, or `key\\0` when the
    key has no `=` at all (kept as `None`, which an empty value is not)."""
    grouped: dict[str, list[Optional[str]]] = {}  # noqa: UP045
    for item in listing.split("\0"):
        if not item:
            continue
        key, separator, value = item.partition("\n")
        grouped.setdefault(key, []).append(value if separator else None)
    return grouped


def _values_state(key: str, values: list[Optional[str]]) -> EntryState:  # noqa: UP045
    if any(value is not None and REPLACEMENT_CHARACTER in value for value in values):
        # `run_git` decodes with replacement, so two different byte strings could fingerprint
        # alike: such a key cannot be compared faithfully.
        return Unreadable("a value is not valid UTF-8")
    fingerprint = hashlib.sha256(json.dumps(values).encode("utf-8")).hexdigest()
    kept = tuple(value or "" for value in values) if key in KEYS_WITH_VALUES else None
    return Values(fingerprint, kept)


# --- The Claude directory ----------------------------------------------------------------------


def _claude_states(claude_dir: Path) -> dict[Entry, EntryState]:
    return {
        Entry(Surface.CLAUDE, name): _read_path(
            claude_dir / name, target_digest=name == CLAUDE_INSTRUCTIONS
        )
        for name in CLAUDE_FILES
    }
