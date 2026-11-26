"""What `praxion-project remove` finds in the two directories it deletes, and when it refuses.

- `.ai-state/`, the record. Git history is its archive, so its working copy may go only when git
  holds every file of it, unchanged (`CommittedRecord`, which carries the commit that restores
  it). A file git does not hold (modified, untracked, or ignored such as the observation log) is
  lost with the directory: the removal refuses naming it, and `--purge` deletes it anyway.
- `.ai-work/`, the pipelines' scratch space. It goes with the removal unless a pipeline directory
  in it is unfinished: its `WIP.md` progress list still has an unchecked step, or a
  `REWORK_MANIFEST.md` is there (the manifest is deleted once its rework is done, so one that
  exists is open). Any other pipeline directory is finished.

The gathering reads the repository once; everything after it is a pure function of those values.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import re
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

# --- The record ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class NoRecord:
    """No record directory of the project's own here: absent, or a link into a sidecar."""


@dataclass(frozen=True)
class CommittedRecord:
    """Every file in the record directory is held, unchanged, by git history. `commit` is where
    that history can be read from: `None` only when the repository has no commit yet."""

    commit: str | None


@dataclass(frozen=True)
class UncommittedRecord:
    """Files in the record directory that git history does not hold, or holds differently:
    modified, untracked or ignored."""

    paths: tuple[str, ...]


RecordFacts = Union[NoRecord, CommittedRecord, UncommittedRecord]  # noqa: UP007 -- 3.9 floor


def gather_record(root: Path) -> RecordFacts:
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
    paths = parse_porcelain_z(done.stdout)
    if paths:
        return UncommittedRecord(tuple(sorted(paths)))
    return CommittedRecord(git_output(root, "rev-parse", "--verify", "HEAD"))


def restore_command(record: CommittedRecord) -> str | None:
    """The command that brings the archived record back into the project, run from its root."""
    if record.commit is None:
        return None
    return f"git checkout {record.commit} -- {STATE_DIRECTORY}"


def refuse_uncommitted_record(record: RecordFacts, purge: bool, command: str) -> None:
    if not isinstance(record, UncommittedRecord) or purge:
        return
    raise PlanRefused(
        "record-uncommitted",
        f"{STATE_DIRECTORY}/ has changes that are not committed.",
        "Its working copy is deleted on removal and git history is the only copy kept.",
        f'git add {STATE_DIRECTORY} && git commit -m "chore: record Praxion state", '
        f"then: {command} remove",
        f"{command} remove --purge   (deletes them for good)",
        paths=record.paths,
    )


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
_UNCHECKED_STEP = re.compile(r"^\s*[-*+]\s+\[ \]")


def has_unchecked_progress_step(wip: str) -> bool:
    """Whether the progress list of a `WIP.md` still has a step not ticked: an unchecked item
    under the heading `Progress`, up to the next heading of the same or a higher level."""
    section_level: int | None = None
    for line in wip.splitlines():
        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            if section_level is not None and level <= section_level:
                section_level = None
            if section_level is None and heading.group(2).lower().startswith(PROGRESS_HEADING):
                section_level = level
        elif section_level is not None and _UNCHECKED_STEP.match(line):
            return True
    return False


def is_unfinished(wip: str | None, has_open_rework: bool) -> bool:
    """A pipeline directory is unfinished when its rework list is open or its progress list has
    an unchecked step. `wip` is `None` for a `WIP.md` that is absent."""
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
        f"(an unchecked step in {WIP_FILE}, or an open {REWORK_MANIFEST_FILE}):",
        f"finish or close them, then: {command} remove",
        f"{command} remove --purge   (deletes them)",
        paths=working.unfinished,
    )
