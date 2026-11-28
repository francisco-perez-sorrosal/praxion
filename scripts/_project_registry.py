"""The registry of the projects this machine manages: `~/.praxion/projects.json`.

It answers one question, "which projects has Praxion set up here?", so that a person can list
them and upgrade them all. Nothing else is cached in it: every state shown for a project is
computed live. A project is keyed by the realpath of its main checkout, which the caller resolves
(a linked worktree names its main checkout) and which is normalised once more here.

    {"schema": 1, "projects": [{"root": "/abs/main/checkout", "added": "2026-11-24T10:00:00Z"}]}

The file is read through `read_registry` and changed only through `add` and `drop`. Each change
takes an advisory lock on a sibling file, reads the registry under it, applies a pure change and
writes the result to a temporary file that is renamed over the registry, so a reader never sees
half a file and two runs never lose each other's entry. A file that cannot be read is never overwritten: the change stops with
`RegistryUnreadable`, and what the caller does with it (an error for `list`, a warning for a
setup) is the caller's.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import fcntl
import json
import os
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from _exit_contract import EnvironmentProblem

SCHEMA = 1
REGISTRY_RELATIVE_PATH = Path(".praxion") / "projects.json"
LOCK_SUFFIX = ".lock"

# --- The registry as a value: parsed once at the boundary, changed without touching a file ---


class RegistryUnreadable(EnvironmentProblem):
    """The registry file cannot be read or updated, so it is left exactly as it is."""

    code = "registry-unreadable"

    def __init__(self, path: Path, reason: str) -> None:
        self.cause = f"{path} cannot be read or updated ({reason})."
        self.why = "Praxion will not replace a registry it cannot read, so its entries are kept."
        self.fixes = (f"fix or delete {path}, then run the command again",)
        super().__init__(self.cause)


@dataclass(frozen=True)
class Entry:
    root: str
    added: str


@dataclass(frozen=True)
class Registry:
    entries: tuple[Entry, ...] = ()

    def with_project(self, root: str, added: str) -> Registry:
        """The registry with `root` in it; one already there keeps the instant it was added."""
        if any(entry.root == root for entry in self.entries):
            return self
        return Registry((*self.entries, Entry(root, added)))

    def without(self, root: str) -> Registry:
        return Registry(tuple(entry for entry in self.entries if entry.root != root))


def parse_registry(text: str) -> Registry:
    """The registry `text` holds; `ValueError` names what is wrong with it."""
    document = json.loads(text)
    if not isinstance(document, dict) or document.get("schema") != SCHEMA:
        raise ValueError(f"it is not a registry of schema {SCHEMA}")
    projects = document.get("projects")
    if not isinstance(projects, list):
        raise ValueError("its `projects` is not a list")
    return Registry(tuple(_parse_entry(item) for item in projects))


def _parse_entry(item: object) -> Entry:
    if (
        not isinstance(item, dict)
        or not isinstance(item.get("root"), str)
        or not isinstance(item.get("added"), str)
    ):
        raise ValueError("an entry lacks its `root` or its `added`")
    return Entry(item["root"], item["added"])


def render_registry(registry: Registry) -> str:
    """The registry's file text: indented, in order, and ASCII (JSON escapes the rest)."""
    projects = [{"root": entry.root, "added": entry.added} for entry in registry.entries]
    return json.dumps({"schema": SCHEMA, "projects": projects}, indent=2) + "\n"


# --- The file: read and changed under the lock, at the edge -----------------------------------


def registry_file(home: Path) -> Path:
    """Where `home`'s registry lives, so a sandboxed `HOME` gets its own."""
    return home / REGISTRY_RELATIVE_PATH


def read_registry(path: Path) -> Registry:
    """The registry at `path`, empty when there is none. It is read without the lock, since a
    change replaces the file whole."""
    try:
        return _read(path)
    except OSError as error:
        raise RegistryUnreadable(path, str(error)) from error


def add(path: Path, root: Path, at: str) -> None:
    """Register `root`, the main checkout of a project, as added at `at`."""
    key = os.path.realpath(root)
    _update(path, lambda registry: registry.with_project(key, at))


def drop(path: Path, root: Path) -> None:
    """Take `root` out of the registry; a registry without it is left untouched."""
    key = os.path.realpath(root)
    _update(path, lambda registry: registry.without(key))


def _update(path: Path, change: Callable[[Registry], Registry]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with _locked(path):
            current = _read(path)
            updated = change(current)
            if updated != current:
                _write(path, updated)
    except OSError as error:
        raise RegistryUnreadable(path, str(error)) from error


@contextmanager
def _locked(path: Path) -> Iterator[None]:
    """Hold the registry's advisory lock; closing the lock file releases it, a crash included."""
    with open(path.with_name(path.name + LOCK_SUFFIX), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _read(path: Path) -> Registry:
    try:
        return parse_registry(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Registry()
    except ValueError as error:
        raise RegistryUnreadable(path, str(error)) from error


def _write(path: Path, registry: Registry) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(render_registry(registry))
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
