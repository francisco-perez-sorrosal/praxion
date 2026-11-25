"""Driver for the inventory of the files onboarding ships, read the way an auditor would read it.

The inventory lists every file under the five shipped template and baseline directories. Each
entry says whether onboarding places the file in a project (renders it as a file, or appends it
as a block into another file), which onboarding sub-step does so and where the file lands; and it
lists each tool that reads the file there, with one standing per reader: pinned (with where the
pin is written and the version it holds), run by the shipped-template check, or not run (with a
reason).

Bound here, because the specification fixes them: the five directories, the three standings, the
canonical tool names a scenario looks for, and where onboarding's instructions live. Unbound until
the design names them: where the inventory is written and how its entries are read.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

REPO_ROOT = Path(__file__).resolve().parents[3]

SHIPPED_DIRS = (
    "claude/aac-templates",
    "claude/project-baseline",
    "skills/python-development/assets",
    "skills/typescript-development/assets",
    "skills/rust-development/assets",
)
ONBOARDING_INSTRUCTIONS = "skills/onboard-project/references"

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
    "likec4",
    "d2",
)

_UNBOUND = (
    "the inventory of shipped files is not yet bound: where it is written and how each entry "
    "(the shipped file, how and where onboarding places it, and each reader with its standing) "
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
    """How onboarding places a shipped file into a project."""

    action: Literal["renders", "appends"]
    substep: str  # the onboarding sub-step, as its instructions number it (e.g. "8b.2")
    destination: str  # project-relative path the file lands at, or is appended into


@dataclass(frozen=True)
class Entry:
    shipped: str  # repository-relative path of the shipped file
    placement: Placement | None  # None when onboarding never places the file in a project
    readers: tuple[Reader, ...]


def inventory_path(root: Path = REPO_ROOT) -> Path:
    """The inventory file, inside `root`."""
    raise NotImplementedError(_UNBOUND)


def inventory_entries(root: Path = REPO_ROOT) -> list[Entry]:
    """Every entry of the inventory inside `root`, in the order it lists them."""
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
