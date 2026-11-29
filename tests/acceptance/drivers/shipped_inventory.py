"""Driver for the inventory of the files onboarding ships, read the way an auditor would read it.

The inventory lists every file under the six shipped template and baseline directories. Each
entry says whether onboarding (`praxion-project`) writes the file into a project and, when it does,
which capability writes it, for which stacks and where it lands; and it
lists each tool that reads the file there, with one standing per reader: pinned (with where the
pin is written and the version it holds), run by the shipped-template check, or not run (with a
reason).

Bound here: the six directories, the three standings, the canonical tool names a scenario looks
for, and the design's file, `scripts/shipped_inventory.toml`. The file holds a head (its
`schema`, the run invocations, the stand-ins, the canary), then every `[[entry]]` table last:

    [[entry]]
    shipped = "claude/aac-templates/fitness-import-linter.cfg.tmpl"
    placement = { capability = "aac", stacks = ["python"], destination = "fitness/import-linter.cfg" }
    reader = [ { tool = "import-linter", standing = "run" } ]

An entry with no `placement` key is a file onboarding writes into no project. A pinned reader adds
`pin_location` and `pin_version`; a not-run reader adds `reason`. This driver parses the file with
`tomllib` and imports nothing from `scripts/`.
"""

from __future__ import annotations

import json
import subprocess
import tomllib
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

INVENTORY_RELATIVE_PATH = "scripts/shipped_inventory.toml"
ENTRY_HEADER = "[[entry]]"

# Spellings the inventory may use for a tool, read as the canonical name a scenario looks for.
_TOOL_SPELLINGS = {"tsc": "typescript"}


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
    return root / INVENTORY_RELATIVE_PATH


def inventory_entries(root: Path = REPO_ROOT) -> list[Entry]:
    """Every entry of the inventory inside `root`, in the order it lists them.

    A missing file raises `FileNotFoundError` naming its path.
    """
    path = inventory_path(root)
    if not path.is_file():
        raise FileNotFoundError(f"the shipped-file inventory does not exist: {path}")
    tables = tomllib.loads(path.read_text(encoding="utf-8")).get("entry", [])
    return [_entry_from_table(table) for table in tables]


def write_inventory(root: Path, entries: list[Entry]) -> None:
    """Rewrite the inventory inside `root` (a scratch copy) to hold exactly `entries`.

    Everything before the first `[[entry]]` line stays as it was; the entries follow it.
    """
    path = inventory_path(root)
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    path.write_text(_head_of(text) + "\n".join(_entry_text(e) for e in entries), encoding="utf-8")


def _head_of(text: str) -> str:
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if line.strip() == ENTRY_HEADER:
            return "".join(lines[:index])
    return text if not text or text.endswith("\n") else text + "\n"


def _entry_from_table(table: dict) -> Entry:
    placement = table.get("placement")
    return Entry(
        shipped=table["shipped"],
        placement=None
        if placement is None
        else Placement(
            capability=placement["capability"],
            stacks=tuple(placement["stacks"]),
            destination=placement["destination"],
        ),
        readers=tuple(_reader_from_table(r) for r in table.get("reader", [])),
    )


def _reader_from_table(table: dict) -> Reader:
    tool = table["tool"].lower()
    return Reader(
        tool=_TOOL_SPELLINGS.get(tool, tool),
        standing=table["standing"],
        pin_location=table.get("pin_location"),
        pin_version=table.get("pin_version"),
        reason=table.get("reason"),
    )


def _entry_text(entry: Entry) -> str:
    lines = [ENTRY_HEADER, f"shipped = {json.dumps(entry.shipped)}"]
    if entry.placement is not None:
        placement = entry.placement
        stacks = ", ".join(json.dumps(stack) for stack in placement.stacks)
        lines.append(
            f"placement = {{ capability = {json.dumps(placement.capability)}, "
            f"stacks = [{stacks}], destination = {json.dumps(placement.destination)} }}"
        )
    readers = ", ".join(_reader_text(reader) for reader in entry.readers)
    lines.append(f"reader = [ {readers} ]" if readers else "reader = []")
    return "\n".join(lines) + "\n"


def _reader_text(reader: Reader) -> str:
    fields = {
        "tool": reader.tool,
        "standing": reader.standing,
        "pin_location": reader.pin_location,
        "pin_version": reader.pin_version,
        "reason": reader.reason,
    }
    pairs = ", ".join(
        f"{key} = {json.dumps(value)}" for key, value in fields.items() if value is not None
    )
    return "{ " + pairs + " }"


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
