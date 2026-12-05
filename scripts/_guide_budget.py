"""What each directory guide costs an agent on touch, read and shaped for the budget report.

A `CLAUDE.md` below the repository root is attached to an agent's context when the agent
touches a file in that directory. `measure_token_budget.py` reports what each costs; the
reading is report-only and never enters the always-loaded figure, the ratchet or the baseline.

The reading covers the tracked guides below the root: `git ls-files` names them, so the root
project file, untracked and ignored guides and nested worktree checkouts are out by
construction. A guide that cannot be read is `Unreadable` and names its reason; it is never
`Read` with zero bytes and tokens. When git cannot answer (not a repository, git absent or hung)
the whole reading is `NotListed` and names its reason, so a listing that failed is never taken
for a repository with no nested guide.

The token counter is an argument, so this module imports nothing from the budget command and
tests count with a stub. Stdlib-only: the sentinel runs the budget command on the ambient
interpreter.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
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


@dataclass(frozen=True)
class NotListed:
    """The tracked files could not be listed, so no guide was looked for; says why."""

    reason: str


# `Union`, not `|`: these aliases are evaluated at import, and `|` between classes needs 3.10.
GuideReading = Union[Read, Unreadable]  # noqa: UP007
OnTouch = Union[tuple[GuideReading, ...], NotListed]  # noqa: UP007


def select_guides(ls_files_output: str) -> tuple[str, ...]:
    """The directory guides in `git ls-files -z` output: `CLAUDE.md` below the root, sorted."""
    return tuple(
        sorted(
            path
            for path in ls_files_output.split("\0")
            if "/" in path and path.rsplit("/", 1)[-1] == GUIDE_BASENAME
        )
    )


def guide_paths(repo_root: Path, run: Callable = run_git) -> Union[tuple[str, ...], NotListed]:  # noqa: UP007
    """The tracked directory guides of the repository, POSIX paths relative to `repo_root`."""
    try:
        listing = run(repo_root, "ls-files", "-z")
    except GitUnavailableError as exc:
        return NotListed(f"git could not run: {exc}")
    if listing.returncode != 0:
        detail = (listing.stderr or "").strip().splitlines()
        reason = f"git ls-files exited {listing.returncode}"
        return NotListed(f"{reason}: {detail[0]}" if detail else reason)
    return select_guides(listing.stdout)


def read_on_touch(
    repo_root: Path,
    count_tokens: Callable[[str], int],
    basis: str,
    ruler: str | None,
    run: Callable = run_git,
) -> OnTouch:
    """Every tracked directory guide read, or `NotListed` when git could not name them."""
    paths = guide_paths(repo_root, run)
    if isinstance(paths, NotListed):
        return paths
    return read_guides(repo_root, paths, count_tokens, basis, ruler)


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


def to_json(on_touch: OnTouch, basis: str, ruler: str | None) -> dict:
    """The additive `on_touch` object of the `--json` report.

    A listing that failed has no guides and carries `not_listed`, its reason, beside them.
    """
    if isinstance(on_touch, NotListed):
        return {"basis": basis, "ruler": ruler, "guides": [], "not_listed": on_touch.reason}
    return {"basis": basis, "ruler": ruler, "guides": [_guide_json(r) for r in on_touch]}


def _guide_json(reading: GuideReading) -> dict:
    if isinstance(reading, Unreadable):
        return {"path": reading.path, "reason": reading.reason}
    return {"path": reading.path, "bytes": reading.bytes, "tokens": reading.tokens}


def render_lines(on_touch: OnTouch) -> list:
    """One text line per guide, as the report prints them; one line when none could be listed."""
    if isinstance(on_touch, NotListed):
        return [f"  on-touch: not listed — {on_touch.reason}"]
    return [_render_one(reading) for reading in on_touch]


def _render_one(reading: GuideReading) -> str:
    if isinstance(reading, Unreadable):
        return f"  on-touch: {reading.path} — unreadable: {reading.reason}"
    basis = reading.basis if reading.ruler is None else f"{reading.basis}, {reading.ruler}"
    return (
        f"  on-touch: {reading.path} — {reading.bytes:,} bytes, {reading.tokens:,} tokens ({basis})"
    )
