"""Driver for the scripts catalogue: the frozen base section, the directory guide's index,
the catalogue's new home and the record that says where each statement it loses went.

The catalogue was the `## Available Scripts` section of `scripts/CLAUDE.md`; its entries at
the base commit are frozen in `fixtures/scripts_guide_split/base_catalogue.json`, so whether
anything was lost is decided without reading git history.

Shapes read here:

- An *entry* (in the README) and an *index line* (in the guide) are list items that open with a
  code span: `- `name` ...`. Their *head* is the leading group of code spans joined by `/`
  (`` `a.py` / `b.py` ``), the names written before the dash that opens the description.
- The guide's *index region* runs from after its opening line to its `## Conventions` heading;
  any other text there is guidance.
- The *coverage record* is not bound yet: `coverage_records` raises until a binding step
  reads the committed record into `Part`s.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
from dataclasses import dataclass
from functools import cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
GUIDE = "scripts/CLAUDE.md"
README = "scripts/README.md"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "scripts_guide_split"
CLOSING_HEADING = "## Conventions"

_HEAD = re.compile(r"^- ((?:`[^`]+`)(?:\s*/\s*`[^`]+`)*)")
_CODE_SPAN = re.compile(r"`([^`]+)`")
_FENCE = re.compile(r"^\s*(```|~~~)")
_LAUNCHERS = (
    ("uv", "run", "python3"),
    ("uv", "run", "python"),
    ("uv", "run"),
    ("pixi", "run"),
    ("python3",),
    ("python",),
    ("bash",),
    ("sh",),
    ("exec",),
)
_ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_SEGMENT_BREAK = re.compile(r"&&|\|\||;|\|")


# -- The frozen base section -----------------------------------------------------------------


@cache
def base_catalogue() -> dict:
    return json.loads((FIXTURE / "base_catalogue.json").read_text(encoding="utf-8"))


def base_entries() -> list[str]:
    return list(base_catalogue()["entries"])


def head_of(line: str) -> str | None:
    """The entry's head as written, whitespace folded; `None` for a line that is no entry."""
    match = _HEAD.match(line)
    return re.sub(r"\s+", " ", match.group(1)) if match else None


def names_in(head: str) -> list[str]:
    return _CODE_SPAN.findall(head)


def base_heads() -> list[str]:
    return [head_of(entry) for entry in base_entries()]


def base_script_names() -> list[str]:
    return [name for head in base_heads() for name in names_in(head)]


# -- Reading the repository's current text ----------------------------------------------------


def read(relative: str) -> str | None:
    path = REPO_ROOT / relative
    return path.read_text(encoding="utf-8") if path.is_file() else None


def readme_lines() -> list[str]:
    text = read(README)
    return text.split("\n") if text is not None else []


def readme_entries() -> list[str]:
    return [line for line in readme_lines() if head_of(line)]


def guide_lines() -> list[str]:
    return (read(GUIDE) or "").split("\n")


def index_region() -> list[str]:
    """The guide's lines after its opening line and before its closing sections."""
    lines = guide_lines()
    opening = len(base_catalogue()["opening_lines"])
    end = lines.index(CLOSING_HEADING) if CLOSING_HEADING in lines else len(lines)
    return lines[opening:end]


def index_lines() -> list[str]:
    return [line for line in index_region() if head_of(line)]


def guidance_before_index() -> str:
    """The guide's text between its opening line and its first index line."""
    region = index_region()
    first = next((i for i, line in enumerate(region) if head_of(line)), len(region))
    return "\n".join(region[:first])


def description_of(line: str) -> str:
    """What an index line or entry says after its head, code spans set aside."""
    rest = line[len(_HEAD.match(line).group(0)) :]
    return _CODE_SPAN.sub(" ", rest)


# -- Command lines that start a script ------------------------------------------------------


def _strip_launcher(tokens: list[str]) -> tuple[list[str], bool]:
    while tokens and _ENV_ASSIGNMENT.match(tokens[0]):
        tokens = tokens[1:]
    for launcher in _LAUNCHERS:
        if tuple(tokens[: len(launcher)]) == launcher:
            rest = tokens[len(launcher) :]
            while rest and rest[0].startswith("-") and launcher[-1].startswith("python"):
                rest = rest[1:]  # interpreter options such as `-I -S`
            return rest, True
    return tokens, False


def _tokens(segment: str) -> list[str]:
    try:
        return shlex.split(segment)
    except ValueError:
        return segment.split()


def starts_script(command: str, name: str) -> bool:
    """Whether a command line starts the named script: its first word, after any variable
    assignments and an interpreter or runner, is the script's name or a path ending in it, and
    either an interpreter was named or at least one argument follows (a bare `step_loop.py`
    is a mention, `step_loop.py next` a run)."""
    for segment in _SEGMENT_BREAK.split(command):
        tokens, launched = _strip_launcher(_tokens(segment.strip().removeprefix("$ ")))
        if not tokens:
            continue
        first = tokens[0]
        if (first == name or first.endswith("/" + name)) and (launched or len(tokens) > 1):
            return True
    return False


def command_lines(text: str) -> list[str]:
    """Every code span and every line of a fenced block in a Markdown text."""
    commands: list[str] = []
    fenced = False
    for line in text.split("\n"):
        if _FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            commands.append(line)
        else:
            commands.extend(_CODE_SPAN.findall(line))
    return commands


@cache
def instruction_texts() -> tuple[str, ...]:
    """The agent definitions, skills, rules and commands, as the repository holds them."""
    roots = ("agents", "skills", "rules", "commands")
    return tuple(
        path.read_text(encoding="utf-8")
        for root in roots
        if (REPO_ROOT / root).is_dir()
        for path in sorted((REPO_ROOT / root).rglob("*.md"))
    )


@cache
def scripts_shown_running() -> tuple[str, ...]:
    commands = [command for text in instruction_texts() for command in command_lines(text)]
    return tuple(
        name
        for name in base_script_names()
        if not name.endswith("/")
        and any(name in command and starts_script(command, name) for command in commands)
    )


def shows_usage(line: str, name: str) -> bool:
    return any(starts_script(span, name) for span in _CODE_SPAN.findall(line))


# -- Tracked files --------------------------------------------------------------------------


def tracked_files() -> list[str]:
    listing = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    return [path for path in listing.split("\0") if path]


# -- The coverage record (not bound yet) ----------------------------------------------------


@dataclass(frozen=True)
class Part:
    """One consecutive part of an entry's base text and its one disposition.

    `disposition` is `carried`, `kept` or `superseded`. A carried part names `file`, a verbatim
    `passage` of it and `origin` (`added` by the step or `existing` before it); a superseded
    part names the `file` and `passage` stating the current behaviour; a kept part names its
    `reason` (`spans-scripts` or `line-ceiling`)."""

    text: str
    disposition: str
    file: str | None = None
    passage: str | None = None
    origin: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class Record:
    """The coverage record of one base entry: the file holding it and its ordered parts."""

    head: str
    location: str
    parts: tuple[Part, ...]


def coverage_records() -> dict[str, Record]:
    """Every committed coverage record, keyed by the head of the base entry it splits."""
    raise NotImplementedError(
        "the coverage record is not bound yet: a record kept in the repository that splits "
        "each base catalogue entry the dedupe reduces into consecutive parts, each carried "
        "(file, verbatim passage, added or existing), kept (spans several scripts, or the "
        "line ceiling) or superseded (file and verbatim passage stating the current behaviour)"
    )


def _dedupe_started() -> bool:
    lines = set(readme_lines())
    return any(entry not in lines for entry in base_entries())


def catalogue_files(subject: str) -> list[str]:
    """The files that carry the catalogue's statements on a subject: the README, and once the
    dedupe has taken any entry text out of it, every file the coverage record names for a part
    whose text matches the subject (a regular expression)."""
    if not (REPO_ROOT / README).is_file():
        raise AssertionError(f"{README} does not exist: the catalogue has no home yet")
    files = [README]
    if not _dedupe_started():
        return files
    for record in coverage_records().values():
        for part in record.parts:
            if part.file and part.file not in files and re.search(subject, part.text):
                files.append(part.file)
    return files


def catalogue_text(subject: str, *, with_guide: bool = False) -> str:
    """What a standing text guard reads for the catalogue: the files carrying its statements on
    the subject, and the guide too when the guard forbids a statement rather than requires it."""
    files = ([GUIDE] if with_guide else []) + catalogue_files(subject)
    return "\n".join(read(path) or "" for path in files)


def joins_back(parts: list[str], entry: str) -> bool:
    """Whether the parts, in order with only whitespace between them, give the entry back
    (with or without its leading list marker)."""
    return any(_consumes(parts, text) for text in (entry, entry.removeprefix("- ")))


def _consumes(parts: list[str], text: str) -> bool:
    position = 0
    for part in parts:
        while position < len(text) and text[position].isspace():
            position += 1
        if not part or not text.startswith(part, position):
            return False
        position += len(part)
    return text[position:].strip() == ""


def entry_by_head() -> dict[str, str]:
    return {head_of(entry): entry for entry in base_entries()}


def file_of_script(name: str) -> list[str]:
    """Where a catalogued name can live: under `scripts/` or `hooks/`."""
    return [f"scripts/{name}", f"hooks/{name}"]
