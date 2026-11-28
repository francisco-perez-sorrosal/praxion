"""What `praxion-project remove` finds in the two directories it deletes, and when it refuses.

- `.ai-state/`, the record. Git history is its archive, so its working copy may go only when every
  file of it is held, unchanged, by git or reads byte for byte as Praxion wrote it
  (`CommittedRecord`, which carries the commit that restores it). Any other file is lost with the
  directory: the removal refuses naming it, and `--purge` deletes it anyway. A file git ignores
  (the observation log and its archives) is named apart as a local log: no commit can hold it, so
  committing is no way out for it. The exception is a file the contract's own ignore rows name
  (the observation logs, the locks): Praxion's derived files, deleted with the working copy and
  listed (`ignored_own`), never a refusal. The set is read from those rows' lines, so a row that
  changes changes it; any other ignored file is still a local log.
- `.ai-work/`, the pipelines' scratch space. It goes with the removal unless a pipeline directory
  in it is unfinished: its `WIP.md` progress list still has a step not ticked (not started, in
  progress or blocked), or a `REWORK_MANIFEST.md` is there (the manifest is deleted once its rework
  is done, so one that exists is open). Any other pipeline directory is finished.

The gathering reads the repository once; everything after it is a pure function of those values.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from _git_runner import GitUnavailableError, git_output, run_git
from _project_plan import PlanRefused
from _project_snapshot import STATE_DIRECTORY, GitFailed, parse_porcelain_z

WORKING_DIRECTORY = ".ai-work"
PROGRESS_HEADING = "progress"
WIP_FILE = "WIP.md"
REWORK_MANIFEST_FILE = "REWORK_MANIFEST.md"
LOGS_SHOWN = 3  # local logs a refusal names inline; the rest are counted

# --- The record ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class NoRecord:
    """No record directory of the project's own here: absent, or a link into a sidecar."""


@dataclass(frozen=True)
class CommittedRecord:
    """Every file in the record directory is held, unchanged, by git history or reads as Praxion
    wrote it. `commit` is where history can restore the files it holds from: `None` when no commit
    holds any. `ignored_own` are the files git ignores that the contract's own ignore lines name:
    deleted with the directory, held by no commit."""

    commit: str | None
    ignored_own: tuple[str, ...] = ()


@dataclass(frozen=True)
class UncommittedRecord:
    """Files in the record directory that git history does not hold, or holds differently, and
    that are not as Praxion wrote them. `paths` can still be committed (modified or untracked);
    `local_logs` are ignored by git, so no commit can hold them. `ignored_own` is as for
    `CommittedRecord`: they never make a record uncommitted."""

    paths: tuple[str, ...]
    local_logs: tuple[str, ...] = ()
    ignored_own: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not (self.paths or self.local_logs):
            raise ValueError("a record with nothing uncommitted is a CommittedRecord")

    @property
    def named(self) -> tuple[str, ...]:
        return self.paths + self.local_logs


RecordFacts = Union[NoRecord, CommittedRecord, UncommittedRecord]  # noqa: UP007 -- 3.9 floor


def ignored_own_of(record: RecordFacts) -> tuple[str, ...]:
    """The ignored files of Praxion's own that go with the record directory, none for no record."""
    return () if isinstance(record, NoRecord) else record.ignored_own


def gather_record(
    root: Path, as_created: Mapping[str, bytes], ignore_lines: Iterable[str] = ()
) -> RecordFacts:
    """`as_created` is, per record path, the bytes Praxion writes there now: a file of that
    content is Praxion's own and needs no commit. `ignore_lines` are the contract's own ignore
    lines: a file git ignores that one of them names goes with the directory, unlisted as a
    local log and unrefused."""
    record = root / STATE_DIRECTORY
    if record.is_symlink() or not record.is_dir():
        return NoRecord()
    try:
        done = run_git(
            root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored",
            "--", STATE_DIRECTORY,
        )  # fmt: skip
    except GitUnavailableError as error:
        raise GitFailed(str(error)) from error
    if done.returncode != 0:
        raise GitFailed(f"git status failed in {root}: {done.stderr.strip()}")
    ignored = frozenset(entry[3:] for entry in done.stdout.split("\0") if entry.startswith("!!"))
    patterns = [pattern for line in ignore_lines if (pattern := _ignore_pattern(line))]
    own = tuple(sorted(path for path in ignored if any(p.fullmatch(path) for p in patterns)))
    left = sorted(
        path
        for path in parse_porcelain_z(done.stdout)
        if path not in own and not _reads_as_created(root / path, as_created.get(path))
    )
    if left:
        return UncommittedRecord(
            tuple(path for path in left if path not in ignored),
            tuple(path for path in left if path in ignored),
            own,
        )
    return CommittedRecord(_commit_holding_record(root), own)


def _ignore_pattern(line: str) -> re.Pattern[str] | None:
    """The path a gitignore `line` names inside the record directory, as git reads its globs
    (`*` and `?` stop at a slash, `**/` is any depth, the line is anchored by its slash). A line
    this reading does not take (outside the directory, a directory line, a character class)
    names nothing, so a file it would ignore stays a refusal."""
    if not line.startswith(f"{STATE_DIRECTORY}/") or line.endswith("/") or "[" in line:
        return None
    parts = line.split("/")
    last = len(parts) - 1
    regex = "".join(_glob_segment(part, is_last=index == last) for index, part in enumerate(parts))
    return re.compile(regex)


def _glob_segment(part: str, *, is_last: bool) -> str:
    if part == "**":
        return ".+" if is_last else "(?:[^/]+/)*"
    body = "".join(
        "[^/]*" if char == "*" else "[^/]" if char == "?" else re.escape(char) for char in part
    )
    return body if is_last else f"{body}/"


def _reads_as_created(path: Path, created: bytes | None) -> bool:
    if created is None:
        return False
    try:
        return path.read_bytes() == created
    except OSError:
        return False


def _commit_holding_record(root: Path) -> str | None:
    """`HEAD`, when it holds a file of the record to restore; a record Praxion only just wrote
    is in no commit yet."""
    held = git_output(root, "ls-tree", "-r", "--name-only", "HEAD", "--", STATE_DIRECTORY)
    return git_output(root, "rev-parse", "--verify", "HEAD") if held else None


def restore_command(record: CommittedRecord) -> str | None:
    """The command that brings the archived record back into the project, run from its root."""
    if record.commit is None:
        return None
    return f"git checkout {record.commit} -- {STATE_DIRECTORY}"


def refuse_uncommitted_record(record: RecordFacts, purge: bool, command: str) -> None:
    if not isinstance(record, UncommittedRecord) or purge:
        return
    why = "Its working copy is deleted on removal and git history is the only copy kept."
    purging = f"{command} remove --purge   (deletes them for good)"
    fixes: tuple[str, ...] = (purging,)
    if record.paths:
        fixes = (
            f'git add {STATE_DIRECTORY} && git commit -m "chore: record Praxion state", '
            f"then: {command} remove",
            purging,
        )
    if record.local_logs:
        why += f" {_named_logs(record.local_logs)}."
    raise PlanRefused(
        "record-uncommitted",
        f"{STATE_DIRECTORY}/ has changes that are not committed.",
        why,
        *fixes,
        paths=record.named,
    )


def _named_logs(logs: tuple[str, ...]) -> str:
    shown = ", ".join(logs[:LOGS_SHOWN])
    more = f" and {len(logs) - LOGS_SHOWN} more" if len(logs) > LOGS_SHOWN else ""
    return f"This clone's local logs, which git ignores and no commit can keep: {shown}{more}"


# --- The working directory -----------------------------------------------------------------------


@dataclass(frozen=True)
class NoWorkingDirectory:
    """No `.ai-work/` of the project's own here."""


@dataclass(frozen=True)
class WorkingDirectory:
    """`.ai-work/` is here; `unfinished` names the pipeline directories in it that are not done."""

    unfinished: tuple[str, ...]


WorkingFacts = Union[NoWorkingDirectory, WorkingDirectory]  # noqa: UP007 -- 3.9 floor

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
# A step ticked is `[x]`; `[ ]` (not started), `[~]` (in progress) and `[!]` (blocked) are not.
_UNFINISHED_STEP = re.compile(r"^\s*[-*+]\s+\[[ ~!]\]")


def has_unchecked_progress_step(wip: str) -> bool:
    """Whether the progress list of a `WIP.md` still has a step not ticked: an item under the
    heading `Progress` that is not started, in progress or blocked, up to the next heading of the
    same or a higher level."""
    section_level: int | None = None
    for line in wip.splitlines():
        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            if section_level is not None and level <= section_level:
                section_level = None
            if section_level is None and heading.group(2).lower().startswith(PROGRESS_HEADING):
                section_level = level
        elif section_level is not None and _UNFINISHED_STEP.match(line):
            return True
    return False


def is_unfinished(wip: str | None, has_open_rework: bool) -> bool:
    """A pipeline directory is unfinished when its rework list is open or its progress list has
    a step not ticked. `wip` is `None` for a `WIP.md` that is absent."""
    return has_open_rework or (wip is not None and has_unchecked_progress_step(wip))


def gather_working_directory(root: Path) -> WorkingFacts:
    directory = root / WORKING_DIRECTORY
    if directory.is_symlink() or not directory.is_dir():
        return NoWorkingDirectory()
    unfinished = tuple(
        f"{WORKING_DIRECTORY}/{pipeline.name}"
        for pipeline in sorted(directory.iterdir())
        if pipeline.is_dir() and _reads_as_unfinished(pipeline)
    )
    return WorkingDirectory(unfinished)


def _reads_as_unfinished(pipeline: Path) -> bool:
    try:
        wip_file = pipeline / WIP_FILE
        wip = wip_file.read_text(encoding="utf-8", errors="replace") if wip_file.is_file() else None
        return is_unfinished(wip, (pipeline / REWORK_MANIFEST_FILE).exists())
    except OSError:
        return True  # a progress list that cannot be read is not known to be finished


def refuse_unfinished_pipelines(working: WorkingFacts, purge: bool, command: str) -> None:
    if not isinstance(working, WorkingDirectory) or not working.unfinished or purge:
        return
    raise PlanRefused(
        "pipeline-unfinished",
        f"{WORKING_DIRECTORY}/ holds an unfinished pipeline.",
        f"Removal deletes {WORKING_DIRECTORY}/, and these are not finished "
        f"(a step not ticked in {WIP_FILE}, or an open {REWORK_MANIFEST_FILE}):",
        f"finish or close them, then: {command} remove",
        f"{command} remove --purge   (deletes them)",
        paths=working.unfinished,
    )
