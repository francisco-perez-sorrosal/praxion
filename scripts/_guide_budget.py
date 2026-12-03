"""What each directory guide costs an agent on touch, read and shaped for the budget report.

A `CLAUDE.md` below the repository root is attached to an agent's context when the agent
touches a file in that directory. `measure_token_budget.py` reports what each costs; the
reading is report-only and never enters the always-loaded figure, the ratchet or the baseline.

The reading covers the tracked guides below the root: `git ls-files` names them, so the root
project file, untracked and ignored guides and nested worktree checkouts are out by
construction. A guide that cannot be read is `Unreadable` and names its reason; it is never
`Read` with zero bytes and tokens. When git cannot answer (not a repository, git absent or hung)
no guide is listed and the report says so by listing none.

The token counter is an argument, so this module imports nothing from the budget command and
tests count with a stub. Stdlib-only: the sentinel runs the budget command on the ambient
interpreter.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from _git_runner import GitUnavailableError, run_git

GUIDE_BASENAME = "CLAUDE.md"


@dataclass(frozen=True)
class Read:
    """A guide that was read: its size in bytes and in tokens on the run's basis and ruler."""

    path: str
    bytes: int
    tokens: int
    basis: str
    ruler: str | None


@dataclass(frozen=True)
class Unreadable:
    """A guide that could not be read, with the reason; it carries no figures."""

    path: str
    reason: str


# `Union`, not `|`: this alias is evaluated at import, and `|` between classes needs 3.10.
GuideReading = Union[Read, Unreadable]  # noqa: UP007


def select_guides(ls_files_output: str) -> tuple[str, ...]:
    """The directory guides in `git ls-files -z` output: `CLAUDE.md` below the root, sorted."""
    return tuple(
        sorted(
            path
            for path in ls_files_output.split("\0")
            if "/" in path and path.rsplit("/", 1)[-1] == GUIDE_BASENAME
        )
    )


def guide_paths(repo_root: Path, run: Callable = run_git) -> tuple[str, ...]:
    """The tracked directory guides of the repository, POSIX paths relative to `repo_root`."""
    try:
        listing = run(repo_root, "ls-files", "-z")
    except GitUnavailableError:
        return ()
    if listing.returncode != 0:
        return ()
    return select_guides(listing.stdout)


def read_guides(
    repo_root: Path,
    paths: Iterable[str],
    count_tokens: Callable[[str], int],
    basis: str,
    ruler: str | None,
) -> tuple[GuideReading, ...]:
    """One reading per path, sorted by path; an `OSError` on one path leaves the others read.

    `count_tokens` raising `OSError` (a counter whose service is unreachable) makes that guide
    `Unreadable` too, so a figure on a basis other than the run's is never reported.
    """
    return tuple(_read_one(repo_root, path, count_tokens, basis, ruler) for path in sorted(paths))


def _read_one(
    repo_root: Path,
    path: str,
    count_tokens: Callable[[str], int],
    basis: str,
    ruler: str | None,
) -> GuideReading:
    try:
        data = (repo_root / path).read_bytes()
        tokens = count_tokens(data.decode("utf-8", errors="replace"))
    except OSError as exc:
        return Unreadable(path, exc.strerror or str(exc))
    return Read(path, len(data), tokens, basis, ruler)


def to_json(readings: Sequence[GuideReading], basis: str, ruler: str | None) -> dict:
    """The additive `on_touch` object of the `--json` report."""
    return {"basis": basis, "ruler": ruler, "guides": [_guide_json(r) for r in readings]}


def _guide_json(reading: GuideReading) -> dict:
    if isinstance(reading, Unreadable):
        return {"path": reading.path, "reason": reading.reason}
    return {"path": reading.path, "bytes": reading.bytes, "tokens": reading.tokens}


def render_lines(readings: Sequence[GuideReading]) -> list:
    """One text line per guide, as the report prints them."""
    return [_render_one(reading) for reading in readings]


def _render_one(reading: GuideReading) -> str:
    if isinstance(reading, Unreadable):
        return f"  on-touch: {reading.path} — unreadable: {reading.reason}"
    basis = reading.basis if reading.ruler is None else f"{reading.basis}, {reading.ruler}"
    return (
        f"  on-touch: {reading.path} — {reading.bytes:,} bytes, {reading.tokens:,} tokens ({basis})"
    )
