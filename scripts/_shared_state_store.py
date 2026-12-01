"""The pipeline's keep for the shared-state check: its reference, the bytes a restore needs and its log.

Under `.ai-work/<slug>/shared-state/` a pipeline keeps one reference (`reference.json`, the snapshot
every later comparison measures against), the bytes a restore writes (`blobs/<sha256>`: every file
of the two hook directories, plus one copy of the git configuration), the event log
(`events.jsonl`), the full report of each disturbance (`DISTURBANCE_<n>.md`) and a `.lock` every
writer holds, because the driver, two hooks and the command can run close together.

    reference.json  {"v": 1, "taken_at", "taken_by", "locations", "config_blob", "entries": [...]}
    blobs/          0700; files 0600, each named by the sha256 of its bytes
    events.jsonl    one JSON line per event, appended through `PipelineStore.append_event`

Three guarantees live here. The log has one writer: a line is parsed back and the log with it
folded before a byte is written, so a line no run could have produced never lands. A reader that
meets a version other than 1 refuses; an unknown extra key of `reference.json` is ignored, so a
later release can add one. And `active_references` is the one predicate for "this checkout holds an
active reference" (a `reference.json` whose log holds no clean exit), shared by every check point,
so they cannot disagree. A store this module cannot read counts as active: a check that cannot
tell must not step aside.

Evolution of the link states. A link carries `target_recorded`: false for a link whose target bytes
were never read (`TargetNotRecorded`, `target_digest` null), true otherwise. A reference stored
before the flag existed has none, and the decoder reads it by one legacy rule, applied once: a link
on the Claude surface other than `CLAUDE.md` with a null digest was a link whose bytes that release
never read, so it decodes as `TargetNotRecorded`; every other link decodes as written. `v` stays 1
because the flag is an added key an older reader ignores and the legacy rule fills its absence. The
compatibility rule is that a reference is compared only with what it recorded. The residual: under
a reference stored before the change, the bytes behind a linked `settings.json` or plugin registry
go uncompared for the rest of that pipeline, or until that entry is accepted.

POSIX only (`fcntl`). Stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from types import MappingProxyType
from typing import Any, Optional

from _shared_state import (
    REFERENCE_VERSION,
    Absent,
    Directory,
    Entry,
    EntryState,
    File,
    Link,
    Locations,
    Reference,
    Snapshot,
    Surface,
    TakenBy,
    TargetNotRecorded,
    UnreadableReferenceError,
    Values,
    take_reference,
)
from _shared_state import Store as ProjectStateStore
from _shared_state_capture import (
    CLAUDE_INSTRUCTIONS,
    CONFIG_FILENAME,
    HOOKS_DIRNAME,
    PRAXION_HOOKS_DIRNAME,
)
from _shared_state_log import (
    Event,
    Lifecycle,
    LogError,
    ReferenceTaken,
    fold,
    parse_event,
    parse_log,
    render_event,
)

STORE_DIRNAME = "shared-state"
REFERENCE_FILENAME = "reference.json"
BLOBS_DIRNAME = "blobs"
LOG_FILENAME = "events.jsonl"
LOCK_FILENAME = ".lock"
LEARNINGS_FILENAME = "LEARNINGS.md"
AI_WORK_DIRNAME = ".ai-work"

LOCK_WAIT_SECONDS = 10.0
LOCK_POLL_SECONDS = 0.02

_PRIVATE_DIRECTORY = 0o700
_PRIVATE_FILE = 0o600
_SHARED_FILE = 0o644
_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_DIGEST = re.compile(r"[0-9a-f]{64}")
# Only the two hook directories keep bytes: a restore writes nothing else.
_HOOK_DIRECTORIES = {Surface.HOOKS: HOOKS_DIRNAME, Surface.PRAXION_HOOKS: PRAXION_HOOKS_DIRNAME}


class StoreError(Exception):
    """The store cannot be read, written or trusted; the message says which and why."""


class NoReferenceError(StoreError):
    """The pipeline holds no reference: nothing was taken, or the store is gone."""


@dataclass(frozen=True)
class Blobs:
    """The bytes a reference keeps, by their sha256; a digest that does not match is refused."""

    files: Mapping[str, bytes]
    config: Optional[bytes] = None  # noqa: UP045

    def __post_init__(self) -> None:
        for digest, data in self.files.items():
            if _digest(data) != digest:
                raise StoreError(f"bytes kept under {digest} hash to {_digest(data)}")
        object.__setattr__(self, "files", MappingProxyType(dict(self.files)))


@dataclass(frozen=True)
class StoredReference:
    """What `reference.json` holds: the reference, and the digest of the kept configuration copy."""

    reference: Reference
    config_digest: Optional[str]  # noqa: UP045


def active_references(checkout: Path) -> tuple[str, ...]:
    """The slugs of `checkout`'s pipelines that hold an active reference, sorted.

    Active means a `reference.json` whose log holds no clean exit. No store is not active; one that
    cannot be read is, so the caller's comparison then reports why it cannot read it.
    """
    ai_work = checkout / AI_WORK_DIRNAME
    try:
        slugs = sorted(path.name for path in ai_work.iterdir() if path.is_dir())
    except FileNotFoundError:
        return ()
    except OSError as error:
        raise StoreError(f"cannot list {ai_work}: {error}") from error
    stores = (PipelineStore.for_task(checkout, slug) for slug in slugs if _SLUG.fullmatch(slug))
    return tuple(store.slug for store in stores if store.reference_path.exists() and store.active())


def existing_stores(reference: Reference) -> tuple[str, ...]:
    """The Praxion-home entries that were state stores when the reference was taken."""
    return tuple(
        sorted(
            entry.name
            for entry, state in reference.snapshot.states.items()
            if entry.surface is Surface.PRAXION_HOME and isinstance(state, ProjectStateStore)
        )
    )


def gather_blobs(reference: Reference) -> Blobs:
    """Read the bytes the reference's hook files and the configuration hold, from the machine.

    A file whose bytes are not the ones the snapshot fingerprinted changed after it was read, so
    the reference would not be what the machine held: refused, to be taken again.
    """
    locations = reference.snapshot.locations
    files = {}
    for entry, state in reference.snapshot.states.items():
        directory = _HOOK_DIRECTORIES.get(entry.surface)
        if directory is None or not isinstance(state, File):
            continue
        data = _read_bytes(locations.common_dir / directory / entry.name)
        if _digest(data) != state.digest:
            raise StoreError(f"{entry.label} changed after the snapshot read it; take it again")
        files[state.digest] = data
    config_path = locations.common_dir / CONFIG_FILENAME
    return Blobs(files, _read_bytes(config_path) if config_path.exists() else None)


class PipelineStore:
    """`.ai-work/<slug>/shared-state/` of one pipeline, and the lock every writer of it holds."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._depth = 0
        self._exclusive = False
        self._descriptor = -1

    @classmethod
    def for_task(cls, checkout: Path, slug: str) -> PipelineStore:
        if not _SLUG.fullmatch(slug):
            raise StoreError(f"{slug!r} is not a task slug")
        return cls(checkout / AI_WORK_DIRNAME / slug / STORE_DIRNAME)

    @property
    def slug(self) -> str:
        return self.root.parent.name

    @property
    def reference_path(self) -> Path:
        return self.root / REFERENCE_FILENAME

    @property
    def blobs_dir(self) -> Path:
        return self.root / BLOBS_DIRNAME

    @property
    def log_path(self) -> Path:
        return self.root / LOG_FILENAME

    @property
    def lock_path(self) -> Path:
        return self.root / LOCK_FILENAME

    def report_path(self, n: int) -> Path:
        return self.root / f"DISTURBANCE_{n}.md"

    @property
    def learnings_path(self) -> Path:
        return self.root.parent / LEARNINGS_FILENAME

    # --- the reference and its bytes ---------------------------------------------------------

    def create_reference(self, reference: Reference, blobs: Blobs) -> Lifecycle:
        """Keep a new reference and log that it was taken; a pipeline has one."""
        self._ensure_directories()
        with self.locked():
            if self.reference_path.exists():
                raise StoreError(f"{self.slug} already holds a reference")
            self._keep(reference, blobs)
            return self.append_event(ReferenceTaken(reference.taken_at, reference.taken_by))

    def replace_reference(self, reference: Reference, blobs: Blobs) -> None:
        """Keep `reference` in place of the one held: the one way it changes, an acceptance."""
        with self.locked():
            self.read_reference()
            self._keep(reference, blobs)

    def read_reference(self) -> StoredReference:
        try:
            text = self.reference_path.read_text(encoding="utf-8")
        except FileNotFoundError as error:
            raise NoReferenceError(f"{self.slug} holds no reference") from error
        except (OSError, ValueError) as error:
            raise StoreError(f"cannot read {self.reference_path}: {error}") from error
        return _decode_reference(text)

    def read_blob(self, digest: str) -> bytes:
        """The bytes kept under `digest`, proven to hash to it."""
        if not _DIGEST.fullmatch(digest):
            raise StoreError(f"{digest!r} is not a sha256 digest")
        data = _read_bytes(self.blobs_dir / digest)
        if _digest(data) != digest:
            raise StoreError(f"the bytes kept under {digest} no longer hash to it")
        return data

    def _keep(self, reference: Reference, blobs: Blobs) -> None:
        try:
            take_reference(reference.snapshot, reference.taken_at, reference.taken_by)
        except UnreadableReferenceError as error:
            raise StoreError(str(error)) from error
        missing = _needed_digests(reference) - blobs.files.keys()
        if missing:
            raise StoreError(f"no bytes given for hook files {sorted(missing)}")
        for data in blobs.files.values():
            self._keep_blob(data)
        config_digest = None if blobs.config is None else self._keep_blob(blobs.config)
        _write_atomic(self.reference_path, _encode_reference(reference, config_digest))

    def _keep_blob(self, data: bytes) -> str:
        digest = _digest(data)
        path = self.blobs_dir / digest
        if not path.exists():
            _write_atomic(path, data)
        return digest

    # --- the log -----------------------------------------------------------------------------

    def read_lifecycle(self) -> Lifecycle:
        """The lifecycle the log tells; a log that cannot be read or folded is a `StoreError`."""
        with self.locked(exclusive=False):
            return _fold_text(self._log_text())

    def append_event(self, event: Event) -> Lifecycle:
        """Append `event` as one line, after proving the line reads back and the log still folds."""
        with self.locked():
            text = self._log_text()
            if text and not text.endswith("\n"):
                raise StoreError(f"{self.log_path} ends mid-line; a writer was cut off")
            line = _checked_line(event)
            lifecycle = _fold_text(text + line + "\n")
            _append(self.log_path, line + "\n", _PRIVATE_FILE)
        return lifecycle

    def active(self) -> bool:
        """Whether the reference is still open; one that cannot be read is."""
        try:
            self.read_reference()
            return not self.read_lifecycle().closed
        except StoreError:
            return True

    def _log_text(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""
        except (OSError, ValueError) as error:
            raise StoreError(f"cannot read {self.log_path}: {error}") from error

    # --- reports and notes -------------------------------------------------------------------

    def write_report(self, n: int, text: str) -> Path:
        """Keep the full report of disturbance `n` where the handoff points."""
        with self.locked():
            path = self.report_path(n)
            _write_atomic(path, text.encode("utf-8"))
        return path

    def append_learnings(self, entry: str) -> None:
        """Append one restore record to the pipeline's `LEARNINGS.md`, set apart by a blank line."""
        text = entry.strip("\n")
        if not text:
            raise StoreError("a learnings entry holds some text")
        with self.locked():
            _append(self.learnings_path, "\n" + text + "\n", _SHARED_FILE)

    # --- the lock ----------------------------------------------------------------------------

    @contextlib.contextmanager
    def locked(self, exclusive: bool = True) -> Iterator[None]:
        """Hold the store's lock; a hold taken inside one already held is part of it."""
        if self._depth == 0:
            self._descriptor = _acquire(self.lock_path, exclusive)
            self._exclusive = exclusive
        elif exclusive and not self._exclusive:
            raise StoreError("an exclusive hold cannot be taken inside a shared one")
        self._depth += 1
        try:
            yield
        finally:
            self._depth -= 1
            if self._depth == 0:
                os.close(self._descriptor)

    def _ensure_directories(self) -> None:
        try:
            for directory in (self.root, self.blobs_dir):
                directory.mkdir(mode=_PRIVATE_DIRECTORY, parents=True, exist_ok=True)
                os.chmod(directory, _PRIVATE_DIRECTORY)
        except OSError as error:
            raise StoreError(f"cannot create {self.root}: {error}") from error


# --- the log line and its fold -----------------------------------------------------------------


def _checked_line(event: Event) -> str:
    try:
        line = render_event(event)
        if parse_event(line) != event:
            raise StoreError(f"{line} does not read back as the event it renders from")
    except LogError as error:
        raise StoreError(f"cannot log {event!r}: {error}") from error
    return line


def _fold_text(text: str) -> Lifecycle:
    try:
        return fold(parse_log(text))
    except LogError as error:
        raise StoreError(f"the event log cannot be read: {error}") from error


# --- the reference on disk ---------------------------------------------------------------------

_STATE_KINDS = {
    Absent: "absent",
    File: "file",
    Link: "link",
    Directory: "directory",
    ProjectStateStore: "store",
    Values: "values",
}


def _needed_digests(reference: Reference) -> frozenset[str]:
    return frozenset(
        state.digest
        for entry, state in reference.snapshot.states.items()
        if entry.surface in _HOOK_DIRECTORIES and isinstance(state, File)
    )


def _encode_reference(reference: Reference, config_digest: Optional[str]) -> bytes:  # noqa: UP045
    locations = reference.snapshot.locations
    document = {
        "v": reference.v,
        "taken_at": reference.taken_at,
        "taken_by": reference.taken_by.value,
        "locations": {each.name: str(getattr(locations, each.name)) for each in fields(locations)},
        "config_blob": config_digest,
        "entries": [
            {"entry": entry.label, "state": _encode_state(state)}
            for entry, state in sorted(reference.snapshot.states.items(), key=_label)
        ],
    }
    return (json.dumps(document, indent=1) + "\n").encode("utf-8")


def _label(item: tuple[Entry, EntryState]) -> str:
    return item[0].label


def _encode_state(state: EntryState) -> dict[str, Any]:
    kind = _STATE_KINDS.get(type(state))
    if kind is None:
        raise StoreError(f"a reference cannot keep a state of {type(state).__name__}")
    if isinstance(state, Link):
        return _encode_link(state)
    return {"kind": kind, **{each.name: getattr(state, each.name) for each in fields(state)}}


def _encode_link(link: Link) -> dict[str, Any]:
    # `TargetNotRecorded` is not JSON, so it is written as a null digest the flag explains.
    digest = link.target_digest
    recorded = not isinstance(digest, TargetNotRecorded)
    return {
        "kind": _STATE_KINDS[Link],
        "target": link.target,
        "target_digest": digest if recorded else None,
        "target_recorded": recorded,
    }


def _decode_reference(text: str) -> StoredReference:
    try:
        body = _object(json.loads(text), "reference")
    except ValueError as error:
        raise StoreError(f"reference.json is not JSON: {error}") from error
    version = body.get("v")
    if type(version) is not int or version != REFERENCE_VERSION:
        raise StoreError(f"reference version {version!r} is not {REFERENCE_VERSION}")
    taken_by = _get(body, "taken_by", _is_text, "text")
    try:
        origin = TakenBy(taken_by)
    except ValueError as error:
        raise StoreError(f"{taken_by!r} is not a reference origin") from error
    entries = _get(body, "entries", lambda value: isinstance(value, list), "a list")
    snapshot = Snapshot(_decode_locations(body.get("locations")), _decode_entries(entries))
    try:
        reference = take_reference(snapshot, _get(body, "taken_at", _is_text, "text"), origin)
    except UnreadableReferenceError as error:
        raise StoreError(str(error)) from error
    config_digest = _get(body, "config_blob", _is_optional_text, "text or null")
    return StoredReference(reference, config_digest)


def _decode_locations(value: Any) -> Locations:
    body = _object(value, "locations")
    return Locations(*(Path(_get(body, each.name, _is_text, "text")) for each in fields(Locations)))


def _decode_entries(items: list[Any]) -> dict[Entry, EntryState]:
    states: dict[Entry, EntryState] = {}
    for item in items:
        body = _object(item, "entry")
        entry = _entry_from_label(_get(body, "entry", _is_text, "text"))
        if entry in states:
            raise StoreError(f"{entry.label} is kept twice")
        states[entry] = _decode_state(entry, body.get("state"))
    return states


def _entry_from_label(label: str) -> Entry:
    surface, separator, name = label.partition(":")
    try:
        if separator and name:
            return Entry(Surface(surface), name)
    except ValueError:
        pass
    raise StoreError(f"{label!r} is not a surface:name label")


def _decode_state(entry: Entry, value: Any) -> EntryState:
    body = _object(value, "state")
    kind = _get(body, "kind", _is_text, "text")
    if kind == "absent":
        return Absent()
    if kind == "file":
        return File(
            _get(body, "digest", _is_text, "text"), _get(body, "executable", _is_flag, "a flag")
        )
    if kind == "link":
        return _decode_link(entry, body)
    if kind == "directory":
        return Directory()
    if kind == "store":
        return ProjectStateStore()
    if kind == "values":
        values = _get(body, "values", _is_optional_texts, "a list of text or null")
        return Values(_get(body, "fingerprint", _is_text, "text"), _as_tuple(values))
    raise StoreError(f"{kind!r} is not a kept state")


def _decode_link(entry: Entry, body: dict[str, Any]) -> Link:
    """The one place a `TargetNotRecorded` is built: from the flag, or by the legacy rule without it."""
    target = _get(body, "target", _is_text, "text")
    digest = _get(body, "target_digest", _is_optional_text, "text or null")
    if "target_recorded" in body:
        recorded = _get(body, "target_recorded", _is_flag, "a flag")
        if not recorded and digest is not None:
            raise StoreError(
                f"{entry.label} is marked not recorded but holds the digest {digest!r}"
            )
        if not recorded and _base_release_read_the_target(entry):
            # Writing no for these would silently switch off a comparison every release made.
            raise StoreError(f"{entry.label} is marked not recorded, but its target is always read")
    else:
        recorded = digest is not None or _base_release_read_the_target(entry)
    return Link(target, digest if recorded else TargetNotRecorded())


def _base_release_read_the_target(entry: Entry) -> bool:
    """Whether the release before the flag read this link's target bytes, so a null digest meant no bytes."""
    return entry.surface is not Surface.CLAUDE or entry.name == CLAUDE_INSTRUCTIONS


def _as_tuple(values: Optional[list[str]]) -> Optional[tuple[str, ...]]:  # noqa: UP045
    return None if values is None else tuple(values)


def _object(value: Any, what: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise StoreError(f"a {what} is a JSON object, got {value!r}")
    return value


def _get(body: dict[str, Any], key: str, accepts: Callable[[Any], bool], expected: str) -> Any:
    if key not in body or not accepts(body[key]):
        raise StoreError(f"{key!r} must be {expected}, got {body.get(key)!r}")
    return body[key]


def _is_text(value: Any) -> bool:
    return isinstance(value, str)


def _is_flag(value: Any) -> bool:
    return isinstance(value, bool)


def _is_optional_text(value: Any) -> bool:
    return value is None or isinstance(value, str)


def _is_optional_texts(value: Any) -> bool:
    return value is None or (
        isinstance(value, list) and all(isinstance(each, str) for each in value)
    )


# --- bytes and files ---------------------------------------------------------------------------


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as error:
        raise StoreError(f"cannot read {path}: {error}") from error


def _write_atomic(path: Path, data: bytes, mode: int = _PRIVATE_FILE) -> None:
    """Write beside `path` and rename over it, so a reader never sees half of the bytes."""
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(descriptor, "wb") as handle:
            os.fchmod(handle.fileno(), mode)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as error:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise StoreError(f"cannot write {path}: {error}") from error


def _append(path: Path, text: str, mode: int) -> None:
    data = text.encode("utf-8")
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, mode)
        try:
            while data:
                data = data[os.write(descriptor, data) :]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as error:
        raise StoreError(f"cannot append to {path}: {error}") from error


def _acquire(lock_path: Path, exclusive: bool) -> int:
    """Open the lock file and take `flock` on it, waiting at most `LOCK_WAIT_SECONDS`."""
    flags = os.O_RDWR | os.O_CREAT if exclusive else os.O_RDONLY
    try:
        descriptor = os.open(lock_path, flags, _PRIVATE_FILE)
    except OSError as error:
        raise StoreError(f"cannot open the lock {lock_path}: {error}") from error
    operation = (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    while True:
        try:
            fcntl.flock(descriptor, operation)
            return descriptor
        except BlockingIOError:
            if time.monotonic() >= deadline:
                os.close(descriptor)
                raise StoreError(
                    f"{lock_path} stayed held for {LOCK_WAIT_SECONDS} seconds"
                ) from None
            time.sleep(LOCK_POLL_SECONDS)
        except OSError as error:
            os.close(descriptor)
            raise StoreError(f"cannot lock {lock_path}: {error}") from error
