"""Praxion's own writes, recognised and put back: the edge that gathers what `judge` needs, and the
byte-exact restore of what it calls Praxion's.

`gather_recognisers` is the one place the recognisers of `_shared_state.judge` are read from the
machine: the bytes the installed release's hook writer would put in each slot (and the bare
installer's), the commit-gate digests the contract history records for earlier releases, this
project's two hook directories, and the plugin roots a merge-driver value names that really hold
the merge script. A damaged history yields no recorded gate (fewer entries recognised, never more).

`restore` then puts back, from the pipeline's stored copies, every change judged `PraxionOwn`:

    hooks, praxion-hooks   the file's bytes and executable bit, a link and its target, a directory;
                           an entry Praxion added is removed, one it removed is recreated
    git-config             the two Praxion keys, set to the reference's values or unset when the
                           reference had none

It never recomposes an entry from the installed release, so an older release's hooks come back as
they were. It is built in three steps, each of which can stop it before the next: refuse any change
that is not Praxion's (defence in depth: `judge` already decided), plan every write from the
reference and the stored bytes (so a missing copy or an unsafe name stops it with nothing written),
then write, and read the machine again. `Restored` is returned only when that reading equals the
reference; anything else is `RestoreFailed(reason)`. Every write is under the reference's common
directory and nowhere else.

`Restored` and `RestoreFailed` share their names with the event log's lifecycle statuses
(`_shared_state_log`), which are folded from events, not returned by this module: a caller that
needs both aliases one on import.

Stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`.
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from _git_runner import GitUnavailableError, run_git
from _hook_composition import COMPOSED_SLOT
from _hook_files import EXECUTABLE_MODE, planned_hook_files
from _project_renders import read_past_digests
from _shared_state import (
    MERGE_ARGUMENTS,
    MERGE_SCRIPT,
    Absent,
    Change,
    Directory,
    Entry,
    EntryState,
    File,
    Link,
    Locations,
    NotPraxionOwn,
    Recognisers,
    Reference,
    Surface,
    UnreadableReferenceError,
    Values,
    compare,
)
from _shared_state_capture import (
    CONFIG_FILENAME,
    HOOKS_DIRNAME,
    KEYS_WITH_VALUES,
    PRAXION_HOOKS_DIRNAME,
    CommonDirUnresolvedError,
    capture,
)
from _shared_state_report import ReportedChange
from _shared_state_store import PipelineStore, StoreError, existing_stores
from install_git_hooks import ALL_HOOK_NAMES, read_recorded_delegate

# Checklist: `_shared_state._is_merge_driver_shape` spells the same script command; change both.
INTERPRETER_PREFIX = "python3 "
SCRIPT_SUFFIX = f"/scripts/{MERGE_SCRIPT} {MERGE_ARGUMENTS}"

PLAIN_FILE_MODE = 0o644
NO_SUCH_KEY_EXIT = 5
SHOWN_REMAINING = 10

# Checklist: the store keeps bytes for exactly these two surfaces (`_shared_state_store`).
_HOOK_DIRECTORIES = {Surface.HOOKS: HOOKS_DIRNAME, Surface.PRAXION_HOOKS: PRAXION_HOOKS_DIRNAME}


@dataclass(frozen=True)
class Restored:
    """The machine equals the reference again; `entries` are the ones put back."""

    entries: tuple[Entry, ...]


@dataclass(frozen=True)
class RestoreFailed:
    """The restore did not take, or was refused before it wrote anything; `reason` says why."""

    reason: str


RestoreOutcome = Union[Restored, RestoreFailed]  # noqa: UP007


# --- The edge: what `judge` recognises -------------------------------------------------------


def gather_recognisers(
    locations: Locations,
    changes: Iterable[Change],
    *,
    blocks: Mapping[str, str],
    plugin_root: Path,
) -> Recognisers:
    """Everything `judge` recognises as Praxion's, read once for this project.

    `blocks` is the project's capability set (the commit gate's blocks), `plugin_root` the
    installed release. `changes` supply the plugin roots a merge-driver value names: a root counts
    only when it holds the merge script. Raises when a shipped template cannot be read.
    """
    common = locations.common_dir
    praxion_hooks_dir = common / PRAXION_HOOKS_DIRNAME
    return Recognisers(
        planned_hooks=planned_hook_files(
            blocks, hook_names=ALL_HOOK_NAMES, plugin_root=plugin_root
        ),
        planned_praxion_hooks=_planned_wrapper_files(praxion_hooks_dir, blocks, plugin_root),
        recorded_gate_digests=_recorded_gate_digests(plugin_root),
        hooks_dir=common / HOOKS_DIRNAME,
        praxion_hooks_dir=praxion_hooks_dir,
        merge_script_roots=frozenset(
            root
            for root in {plugin_root, *_roots_named_by(changes)}
            if (root / "scripts" / MERGE_SCRIPT).is_file()
        ),
    )


def _planned_wrapper_files(
    praxion_hooks_dir: Path, blocks: Mapping[str, str], plugin_root: Path
) -> Mapping[str, tuple[bytes, ...]]:
    """The wrapper directory's files, planned from the delegate Praxion recorded there; none when
    no delegate is recorded (or it cannot be read), so nothing in that directory is recognised."""
    try:
        delegate = read_recorded_delegate(praxion_hooks_dir)
    except (OSError, ValueError):
        return {}
    if delegate is None:
        return {}
    return planned_hook_files(
        blocks,
        hook_names=ALL_HOOK_NAMES,
        plugin_root=plugin_root,
        wrapper_delegate=delegate.raw,
    )


def _recorded_gate_digests(plugin_root: Path) -> frozenset[str]:
    try:
        return read_past_digests(plugin_root).hooks.get(COMPOSED_SLOT, frozenset())
    except ValueError:
        # A damaged history recognises no earlier gate: the restore then does less, never more.
        return frozenset()


def _roots_named_by(changes: Iterable[Change]) -> tuple[Path, ...]:
    """The plugin roots written into a merge-driver value of the form
    `python3 <root>/scripts/<merge script> <arguments>`; whether each holds the script is the
    caller's check."""
    roots = []
    for change in changes:
        state = change.after
        if change.entry.surface is not Surface.GIT_CONFIG or not isinstance(state, Values):
            continue
        for value in state.values or ():
            if value.startswith(INTERPRETER_PREFIX) and value.endswith(SCRIPT_SUFFIX):
                root = value[len(INTERPRETER_PREFIX) : -len(SCRIPT_SUFFIX)]
                if Path(root).is_absolute():
                    roots.append(Path(root))
    return tuple(roots)


# --- The restore -----------------------------------------------------------------------------


def restore(store: PipelineStore, changes: Iterable[ReportedChange]) -> RestoreOutcome:
    """Put back every change in `changes` from the pipeline's reference and stored bytes.

    Every change must be `PraxionOwn`; one that is not stops the restore before anything is read
    or written. The store's lock is held throughout, so no other writer of the pipeline's log
    sees a half-restored machine. A store that cannot be locked or read, or a stored copy that
    is gone or no longer hashes to its name, is a `RestoreFailed`, never an exception.
    """
    reported = tuple(changes)
    for item in reported:
        if isinstance(item.eligibility, NotPraxionOwn):
            reason = item.eligibility.reason.value
            return RestoreFailed(f"{item.change.entry.label} is not Praxion's own ({reason})")
    try:
        with store.locked():
            return _restore_entries(store, tuple(item.change.entry for item in reported))
    except StoreError as error:
        return RestoreFailed(str(error))


def _restore_entries(store: PipelineStore, entries: tuple[Entry, ...]) -> RestoreOutcome:
    reference = store.read_reference().reference
    try:
        actions = plan_restore(reference, entries, store.read_blob)
    except RestoreRefusedError as error:
        return RestoreFailed(str(error))
    for action in actions:
        try:
            _EXECUTORS[type(action)](action)
        except (OSError, WriteError, GitUnavailableError) as error:
            return RestoreFailed(f"{action.label}: {error}")
    return _verify(reference, entries)


def _verify(reference: Reference, entries: tuple[Entry, ...]) -> RestoreOutcome:
    """Read the machine again: `Restored` only when it equals the reference."""
    try:
        remaining = compare(
            reference, capture(reference.snapshot.locations, existing_stores(reference))
        )
    except (CommonDirUnresolvedError, UnreadableReferenceError) as error:
        return RestoreFailed(f"the state could not be read back: {error}")
    if not remaining:
        return Restored(entries)
    shown = ", ".join(change.entry.label for change in remaining[:SHOWN_REMAINING])
    more = len(remaining) - SHOWN_REMAINING
    suffix = f" and {more} more" if more > 0 else ""
    return RestoreFailed(f"the state still differs from the reference: {shown}{suffix}")


# --- The plan: every write, decided from the reference alone ---------------------------------


class RestoreRefusedError(Exception):
    """An entry cannot be put back safely; nothing has been written when this is raised."""


class WriteError(Exception):
    """A write did not take for a reason the operating system did not raise itself."""


@dataclass(frozen=True)
class WriteFile:
    path: Path
    data: bytes
    executable: bool
    label: str


@dataclass(frozen=True)
class WriteLink:
    path: Path
    target: str
    label: str


@dataclass(frozen=True)
class RemovePath:
    path: Path
    label: str


@dataclass(frozen=True)
class EnsureDirectory:
    path: Path
    label: str


@dataclass(frozen=True)
class PutKey:
    """`values` in order; none at all means the key is absent."""

    config: Path
    key: str
    values: tuple[str, ...]
    label: str


Action = Union[WriteFile, WriteLink, RemovePath, EnsureDirectory, PutKey]  # noqa: UP007


def plan_restore(
    reference: Reference, entries: Iterable[Entry], read_blob: Callable[[str], bytes]
) -> tuple[Action, ...]:
    """The writes that return each entry to the reference. Reads blobs and writes nothing."""
    common = reference.snapshot.locations.common_dir
    return tuple(
        _action_for(entry, reference.snapshot.state(entry), common, read_blob) for entry in entries
    )


def _action_for(
    entry: Entry, state: EntryState, common: Path, read_blob: Callable[[str], bytes]
) -> Action:
    if entry.surface in _HOOK_DIRECTORIES:
        directory = common / _HOOK_DIRECTORIES[entry.surface]
        return _hook_action(entry, state, directory / _file_name(entry), read_blob)
    if entry.surface is Surface.GIT_CONFIG:
        return _key_action(entry, state, common / CONFIG_FILENAME)
    raise RestoreRefusedError(f"{entry.label} is outside the git common directory's hooks and keys")


def _file_name(entry: Entry) -> str:
    """The entry's name as one path component: a name from a stored reference is not trusted to
    stay inside its directory."""
    name = entry.name
    if name in ("", ".", "..") or "/" in name or "\0" in name:
        raise RestoreRefusedError(f"{entry.label} does not name a file directly in its directory")
    return name


def _hook_action(
    entry: Entry, state: EntryState, path: Path, read_blob: Callable[[str], bytes]
) -> Action:
    if isinstance(state, Absent):
        return RemovePath(path, entry.label)
    if isinstance(state, File):
        return WriteFile(path, read_blob(state.digest), state.executable, entry.label)
    if isinstance(state, Link):
        return WriteLink(path, state.target, entry.label)
    if isinstance(state, Directory):
        return EnsureDirectory(path, entry.label)
    raise RestoreRefusedError(f"{entry.label} was a {type(state).__name__} in the reference")


def _key_action(entry: Entry, state: EntryState, config: Path) -> Action:
    if entry.name not in KEYS_WITH_VALUES:
        raise RestoreRefusedError(f"{entry.label} is not one of the two keys Praxion writes")
    if isinstance(state, Absent):
        return PutKey(config, entry.name, (), entry.label)
    if isinstance(state, Values) and state.values is not None and state.values:
        _refuse_option_like(entry, state.values)
        return PutKey(config, entry.name, state.values, entry.label)
    raise RestoreRefusedError(f"the reference holds no readable value for {entry.label}")


def _refuse_option_like(entry: Entry, values: tuple[str, ...]) -> None:
    """`git config` reads a value that begins with a dash as an option and has no `--` form."""
    if any(value.startswith("-") for value in values):
        raise RestoreRefusedError(f"{entry.label} holds a value git config cannot be handed")


# --- The writes ------------------------------------------------------------------------------


def _write_file(action: WriteFile) -> None:
    mode = EXECUTABLE_MODE if action.executable else PLAIN_FILE_MODE

    def create(temporary: Path) -> None:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
        with os.fdopen(descriptor, "wb") as handle:
            # `open` applies the umask; the recorded executable bit is not the umask's to drop.
            os.fchmod(handle.fileno(), mode)
            handle.write(action.data)

    _replace_atomically(action.path, create)


def _write_link(action: WriteLink) -> None:
    _replace_atomically(action.path, lambda temporary: os.symlink(action.target, temporary))


def _remove_path(action: RemovePath) -> None:
    with contextlib.suppress(FileNotFoundError):
        action.path.unlink()


def _ensure_directory(action: EnsureDirectory) -> None:
    if action.path.is_dir() and not action.path.is_symlink():
        return
    with contextlib.suppress(FileNotFoundError):
        action.path.unlink()
    action.path.mkdir()


def _put_key(action: PutKey) -> None:
    _git_config(action.config, "--unset-all", action.key, tolerated=(NO_SUCH_KEY_EXIT,))
    for value in action.values:
        _git_config(action.config, "--add", action.key, value)


def _git_config(config: Path, *arguments: str, tolerated: tuple[int, ...] = ()) -> None:
    result = run_git(config.parent, "config", "--file", str(config), *arguments)
    if result.returncode != 0 and result.returncode not in tolerated:
        detail = result.stderr.strip().splitlines()
        raise WriteError(f"git config exited {result.returncode}: {detail[0] if detail else ''}")


def _replace_atomically(path: Path, create: Callable[[Path], None]) -> None:
    """Make the new entry beside `path` and rename it over, so no reader sees half of it."""
    temporary = path.with_name(f".{path.name}.restore-{os.getpid()}")
    try:
        with contextlib.suppress(FileNotFoundError):
            temporary.unlink()
        create(temporary)
        os.replace(temporary, path)
    except OSError:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


_EXECUTORS: Mapping[type, Callable[..., None]] = {
    WriteFile: _write_file,
    WriteLink: _write_link,
    RemovePath: _remove_path,
    EnsureDirectory: _ensure_directory,
    PutKey: _put_key,
}
