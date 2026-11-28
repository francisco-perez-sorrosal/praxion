"""Driver for the inventory of the files onboarding ships, read the way an auditor would read it.

The inventory lists every file under the six shipped template and baseline directories. Each
entry says whether onboarding (`praxion-project`) writes the file into a project and, when it does,
which capability writes it, for which stacks and where it lands; and it
lists each tool that reads the file there, with one standing per reader: pinned (with where the
pin is written and the version it holds), run by the shipped-template check, or not run (with a
reason).

Bound here, because the specification fixes them: the six directories, the three standings, the
canonical tool names a scenario looks for. Unbound until the design names them: where the
inventory is written, and how its entries are read and (in a scratch copy) rewritten.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

REPO_ROOT = Path(__file__).resolve().parents[3]

SHIPPED_DIRS = (
    "claude/aac-templates",
    "claude/project-baseline",
    "claude/project-contract/templates",
    "skills/python-development/assets",
    "skills/typescript-development/assets",
    "skills/rust-development/assets",
)

Standing = Literal["pinned", "run", "not run"]
STANDINGS: tuple[Standing, ...] = ("pinned", "run", "not run")

# Canonical lower-case tool names. The binding normalises the inventory's spelling to these
# (the TypeScript compiler reads as "typescript", however the inventory writes it).
TOOL_NAMES = (
    "import-linter",
    "pytest",
    "ruff",
    "mypy",
    "biome",
    "eslint",
    "typescript",
    "prettier",
    "pre-commit",
    "rustfmt",
    "clippy",
    "mypy",
    "likec4",
    "d2",
)

_UNBOUND = (
    "the inventory of shipped files is not yet bound: where it is written and how each entry "
    "(the shipped file, which capability writes it for which stacks and where, and each reader) "
    "is read is decided by the design and bound in a driver-binding step"
)


@dataclass(frozen=True)
class Reader:
    """One way a tool comes to read a placed file."""

    tool: str
    standing: Standing
    pin_location: str | None = None  # repository-relative file the pin is written in
    pin_version: str | None = None
    reason: str | None = None  # why a reader is not run


@dataclass(frozen=True)
class Placement:
    """How onboarding writes a shipped file into a project."""

    capability: str  # the `praxion-project` capability id that writes it (e.g. "aac")
    stacks: tuple[str, ...]  # the stacks it is written for (e.g. "python", "typescript")
    destination: str  # project-relative path the file lands at


@dataclass(frozen=True)
class Entry:
    shipped: str  # repository-relative path of the shipped file
    placement: Placement | None  # None when onboarding writes the file into no project
    readers: tuple[Reader, ...]


def inventory_path(root: Path = REPO_ROOT) -> Path:
    """The inventory file, inside `root`."""
    raise NotImplementedError(_UNBOUND)


def inventory_entries(root: Path = REPO_ROOT) -> list[Entry]:
    """Every entry of the inventory inside `root`, in the order it lists them."""
    raise NotImplementedError(_UNBOUND)


def write_inventory(root: Path, entries: list[Entry]) -> None:
    """Rewrite the inventory inside `root` (a scratch copy) to hold exactly `entries`."""
    raise NotImplementedError(_UNBOUND)


# -- Bound: what the specification fixes --------------------------------------------------------


def shipped_files(root: Path = REPO_ROOT) -> list[str]:
    """Every tracked or new, unignored file under the five shipped directories, sorted."""
    listed = subprocess.run(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            *SHIPPED_DIRS,
        ],
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout.decode()
    return sorted({p for p in listed.split("\0") if p and (root / p).is_file()})


def run_pairs(entries: list[Entry]) -> set[tuple[str, str]]:
    """(destination, tool) for every reader the inventory marks run."""
    return {
        (e.placement.destination, r.tool)
        for e in entries
        if e.placement is not None
        for r in e.readers
        if r.standing == "run"
    }


def with_entry(entries: list[Entry], shipped: str, **changes) -> list[Entry]:
    """`entries` with the entry for `shipped` changed; every other entry as it was."""
    entry_for(entries, shipped)
    return [replace(e, **changes) if e.shipped == shipped else e for e in entries]


def entry_for(entries: list[Entry], shipped: str) -> Entry:
    found = [e for e in entries if e.shipped == shipped]
    assert len(found) == 1, f"expected one inventory entry for {shipped}, found {len(found)}"
    return found[0]


def inventory_tests_of(root: Path = REPO_ROOT) -> list[str]:
    """Test files outside the outer loop that read the inventory by its file name."""
    basename = inventory_path(root).name
    outer = ("tests/acceptance/", "tests/e2e/")
    found = []
    for tree in ("tests", "scripts"):
        for path in sorted((root / tree).rglob("test_*.py")):
            rel = path.relative_to(root).as_posix()
            if rel.startswith(outer):
                continue
            if basename in path.read_text(encoding="utf-8", errors="replace"):
                found.append(rel)
    return found
