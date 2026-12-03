"""The transcript directories of a repository and its worktrees, read as one corpus.

Claude Code files a session's transcripts under `~/.claude/projects/<mangled cwd>/`, so a
session run from a worktree lands beside the primary checkout's directory, not in it:
`<mangled primary>--claude-worktrees-<name>` for a worktree under `.claude/worktrees/`. This
module names the directories that belong to one repository, reads them through a loader it is
handed, and merges their rows so that a session or spawn whose files lie under two directories
counts once.

The primary checkout comes from `git rev-parse --git-common-dir`, so the same corpus is named
whether the caller stands in the primary checkout or in one of its worktrees. A directory
belongs to the repository when its name is the primary's name plus `--claude-worktrees-` and a
suffix; a sibling checkout whose name is the primary's plus a suffix does not match. Worktrees
since removed are read from the directories they left on disk; the legacy `.trees/` layout is a
declared limit and is not read.

The decisions are pure functions over strings, names and rows; the git call and the listing of
the projects root are two thin adapters, each injectable so tests need no subprocess.
Stdlib-only and Python 3.9 safe, like its caller.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from _git_runner import GitUnavailableError, run_git

WORKTREE_INFIX = "--claude-worktrees-"
_COMMON_DIR_NAME = ".git"


class CombinedReadingError(Exception):
    """The repository's directories cannot be named; the caller exits 2 with the message."""


@dataclass(frozen=True)
class Skipped:
    """A directory that could not be read, with the reason; it enters no figure."""

    directory: str
    reason: str


@dataclass(frozen=True)
class Corpus:
    """The rows of every directory read, once each, and what was read and skipped."""

    source_root: str
    rows: list[dict]
    read: tuple[str, ...]
    skipped: tuple[Skipped, ...]


# --------------------------------------------------------------------------- #
# pure core
# --------------------------------------------------------------------------- #
def primary_checkout(common_dir_output: str, project_root: Path) -> Path:
    """The primary checkout, from what `git rev-parse --git-common-dir` printed in `project_root`:
    the common directory is `<primary>/.git`, relative to `project_root` in the primary itself
    and absolute inside a worktree."""
    common = Path(os.path.normpath(project_root / common_dir_output))
    if common.name != _COMMON_DIR_NAME:
        raise CombinedReadingError(
            f"cannot name the primary checkout: git's common directory is {common}, "
            f"not a `{_COMMON_DIR_NAME}` directory"
        )
    return common.parent


def directories_to_read(primary_directory: Path, names: Iterable[str]) -> list[Path]:
    """The primary's transcript directory first, then every sibling directory named for one of
    its worktrees, in name order. `names` are the entries of the projects root."""
    prefix = primary_directory.name + WORKTREE_INFIX
    worktrees = sorted(name for name in names if name.startswith(prefix))
    return [primary_directory, *(primary_directory.parent / name for name in worktrees)]


def _identity(row: dict) -> tuple:
    """A main session by its session id, a spawn by its session id and agent id."""
    return (row["kind"], row["session"], row.get("agent_id"))


def merge_rows(per_directory: Iterable[Iterable[dict]]) -> list[dict]:
    """Concatenate the rows of each directory, in the order given, keeping the first row of
    every session and of every spawn. The one place the corpus is de-duplicated."""
    seen: dict[tuple, None] = {}
    merged: list[dict] = []
    for rows in per_directory:
        for row in rows:
            key = _identity(row)
            if key not in seen:
                seen[key] = None
                merged.append(row)
    return merged


def read_corpus(directories: list[Path], load_directory: Callable[[Path], list[dict]]) -> Corpus:
    """Load each directory, skipping one whose loader raises `OSError`, and merge the rows.
    The first directory is the corpus's `source_root`."""
    loaded: list[list[dict]] = []
    read: list[str] = []
    skipped: list[Skipped] = []
    for directory in directories:
        try:
            loaded.append(load_directory(directory))
        except OSError as exc:
            skipped.append(Skipped(str(directory), str(exc)))
            continue
        read.append(str(directory))
    return Corpus(str(directories[0]), merge_rows(loaded), tuple(read), tuple(skipped))


def with_directories(report: dict, corpus: Corpus) -> dict:
    """The report with `source_roots` and `skipped` beside its unchanged `source_root`."""
    return {
        **report,
        "source_roots": list(corpus.read),
        "skipped": [{"dir": item.directory, "reason": item.reason} for item in corpus.skipped],
    }


def directory_lines(report: dict) -> list[str]:
    """The text report's lines naming every directory read and every one skipped; none when
    the report is a plain one."""
    if "source_roots" not in report:
        return []
    lines = ["", "transcript directories read:", *(f"  {d}" for d in report["source_roots"])]
    if report["skipped"]:
        lines += ["skipped:", *(f"  {s['dir']} ({s['reason']})" for s in report["skipped"])]
    return lines


# --------------------------------------------------------------------------- #
# thin adapters
# --------------------------------------------------------------------------- #
def _git_common_dir(project_root: Path) -> str:
    try:
        result = run_git(project_root, "rev-parse", "--git-common-dir")
    except GitUnavailableError as exc:
        raise CombinedReadingError(f"cannot name the primary checkout: {exc}") from exc
    if result.returncode != 0:
        raise CombinedReadingError(
            f"cannot name the primary checkout: {project_root} is not in a git repository"
        )
    return result.stdout.strip()


def _directory_names(projects_root: Path) -> list[str]:
    try:
        return [entry.name for entry in os.scandir(projects_root) if entry.is_dir()]
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise CombinedReadingError(f"cannot list {projects_root}: {exc}") from exc


def read_combined(
    project_root: Path,
    directory_of: Callable[[Path], Path],
    load_directory: Callable[[Path], list[dict]],
    *,
    git_common_dir: Callable[[Path], str] = _git_common_dir,
    directory_names: Callable[[Path], list[str]] = _directory_names,
) -> Corpus:
    """Read the primary checkout's transcripts and every worktree's as one corpus.

    `directory_of` maps a checkout to its transcript directory, the one place that rule lives."""
    primary = primary_checkout(git_common_dir(project_root), project_root)
    primary_directory = directory_of(primary)
    names = directory_names(primary_directory.parent)
    return read_corpus(directories_to_read(primary_directory, names), load_directory)
