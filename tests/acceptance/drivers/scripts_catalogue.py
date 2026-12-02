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
- The *coverage record* is `.ai-state/scripts_catalogue_coverage.json`; `coverage_records`
  reads it into `Record`s of `Part`s, and `passages_missing` names the quoted passages a file
  does not hold verbatim.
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
COVERAGE_RECORD = ".ai-state/scripts_catalogue_coverage.json"
COVERAGE_SCHEMA = 1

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


# -- The coverage record ---------------------------------------------------------------------


@dataclass(frozen=True)
class Part:
    """One consecutive part of an entry's base text and its one disposition.

    `disposition` is `carried`, `kept` or `superseded`. A carried part names `file`, a verbatim
    `passage` of it and `origin` (`added` by the step or `existing` before it); a superseded
    part names the `file` and `passage` stating the current behaviour; a kept part names its
    `reason` (`spans-scripts` or `line-ceiling`) and the passage it keeps in the README, held
    here as `passage` with `file` left `None`."""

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


# The fields each disposition carries, exactly: a part with more or fewer is a record defect.
_PART_FIELDS = {
    "carried": {"text", "disposition", "file", "passage", "origin"},
    "kept": {"text", "disposition", "reason", "readme_passage"},
    "superseded": {"text", "disposition", "file", "passage"},
}


def coverage_records() -> dict[str, Record]:
    """Every coverage record on disk, keyed by the head of the base entry it splits; none
    when the record file does not exist yet."""
    path = REPO_ROOT / COVERAGE_RECORD
    if not path.is_file():
        return {}
    return parse_records(json.loads(path.read_text(encoding="utf-8")))


def parse_records(data: dict) -> dict[str, Record]:
    """The records of a coverage file's content. A malformed record raises `AssertionError`
    naming its head: an unknown disposition, or a part whose fields are not exactly its
    disposition's own."""
    if data.get("schema") != COVERAGE_SCHEMA:
        raise AssertionError(f"coverage record schema {data.get('schema')!r}, expected 1")
    records: dict[str, Record] = {}
    for raw in data["records"]:
        head = raw["head"]
        if head in records:
            raise AssertionError(f"coverage record {head}: two records for one head")
        parts = tuple(_part_of(head, part) for part in raw["parts"])
        records[head] = Record(head, COVERAGE_RECORD, parts)
    return records


def _part_of(head: str, raw: dict) -> Part:
    disposition = raw.get("disposition")
    fields = _PART_FIELDS.get(disposition)
    if fields is None:
        raise AssertionError(f"coverage record {head}: unknown disposition {disposition!r}")
    if set(raw) != fields:
        raise AssertionError(
            f"coverage record {head}: a {disposition} part carries exactly {sorted(fields)}, "
            f"this one {sorted(raw)}"
        )
    kept = disposition == "kept"
    return Part(
        text=raw["text"],
        disposition=disposition,
        file=raw.get("file"),
        passage=raw["readme_passage"] if kept else raw["passage"],
        origin=raw.get("origin"),
        reason=raw.get("reason"),
    )


def passages_missing(records: dict[str, Record], root: Path) -> list[tuple[str, int, str, str]]:
    """Each quoted passage that is not verbatim in its file under `root`, as
    `(head, part index from 0, file, passage)`. A kept part's passage is checked against the
    README. No whitespace is folded: a paraphrase is a missing passage."""
    missing = []
    for head, record in records.items():
        for index, part in enumerate(record.parts):
            file = part.file or README
            if not part.passage or part.passage not in _text_under(root, file):
                missing.append((head, index, file, part.passage or ""))
    return missing


def _text_under(root: Path, relative: str) -> str:
    path = root / relative
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def committed_records() -> dict[str, Record]:
    """The coverage records as `HEAD` holds them; none when `HEAD` has no record file. Any
    other git failure also reads as none, which makes every record count as open: it checks
    more, never less."""
    shown = subprocess.run(
        ["git", "show", f"HEAD:{COVERAGE_RECORD}"], cwd=REPO_ROOT, capture_output=True
    )
    if shown.returncode != 0:
        return {}
    return parse_records(json.loads(shown.stdout.decode("utf-8")))


def open_records() -> dict[str, Record]:
    """The records in the working tree that are new or changed against `HEAD`: the ones a
    step has written and not yet landed."""
    landed = committed_records()
    return {head: r for head, r in coverage_records().items() if landed.get(head) != r}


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
