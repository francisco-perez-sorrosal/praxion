"""`praxion-project list` and `upgrade --all`: the projects this machine manages, each with the
state `status` gives it, and the one command that upgrades those the plugin would change.

The registry (`_project_registry`) says which projects Praxion has set up here; each one's state is
read live, never cached. A listing is gather -> compute -> use: the registry, the optional folder
walk and one reading per project are gathered (`list_projects`); `reconcile` decides, from those
values alone, what is listed, what leaves the registry and what joins it; the registry is then
changed and the listing rendered (`render_listing`, `listing_json`).

A project is what the caller's `read_project` says it is: a `Listed` row, or the reason it is not
managed (a directory that is gone, or one with no Praxion setup left in it). The scan registers
exactly the stamped projects `read_project` accepts, so a scan and a list never disagree on what a
managed project is. Nothing scans unless a folder is named.

`upgrade --all` takes `Listing.behind()` as its selection and runs one upgrade per project, one
after another. This module holds what each project's run leaves (`Upgraded` or `Stopped`) and the
views over them; running an upgrade is the command line's, since it reads and writes the project.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Union

from _exit_contract import EXIT_ACTIONABLE, EXIT_OK, EXIT_REFUSED
from _project_args import UsageProblem
from _project_messages import Problem
from _project_registry import add, drop, read_registry
from _project_render import StatusReport, ToolInfo, Verdict, envelope
from _project_snapshot import NotARepository, project_root
from _project_stamp import STAMP_PATH

DEFAULT_SCAN_DEPTH = 4
NOT_RECORDED_TEXT = "not recorded"
FIX_BEHIND = "praxion-project upgrade --all"
SCAN_HINT = "praxion-project list --scan <folder>"
# Directories a scan never enters; any name starting with a dot is skipped as well.
SKIPPED_DIRECTORIES = frozenset({"node_modules"})
SEPARATOR = " · "
INDENT = "  "
NO_PROJECTS_TEXT = (
    "No projects are registered on this machine. Projects join when you set them up or "
    f"upgrade them; to find existing ones: {SCAN_HINT}"
)
# The plan's action words in the past tense, for the line an upgraded project gets.
PERFORMED_WORDS = {"add": "added", "update": "updated", "remove": "removed", "keep": "kept"}

# --- Values -------------------------------------------------------------------------------------


class PruneReason(enum.Enum):
    """Why a registered project left the registry."""

    MISSING = "missing"
    NOT_SET_UP = "not-set-up"


@dataclass(frozen=True)
class Listed:
    """One managed project as the list shows it. `mode` and `placement` are `None` for a project
    whose setup is newer than this plugin, which has no answers this plugin can read."""

    root: str
    recorded: str | None
    verdict: Verdict
    mode: str | None
    placement: str | None


@dataclass(frozen=True)
class Pruned:
    root: str
    reason: PruneReason


@dataclass(frozen=True)
class Walk:
    """What a folder walk found: the repositories it counted, those carrying a stamp, and the
    directories it could not read."""

    directories: int
    repositories: int
    stamped: tuple[Path, ...]
    unreadable: tuple[Path, ...]


@dataclass(frozen=True)
class Scan:
    """What a `--scan` did, as roots of main checkouts."""

    folder: str
    depth: int
    walk: Walk
    registered: tuple[str, ...]
    already_registered: tuple[str, ...]


@dataclass(frozen=True)
class Listing:
    projects: tuple[Listed, ...]
    pruned: tuple[Pruned, ...]
    scan: Scan | None = None

    def behind(self) -> tuple[Listed, ...]:
        """The projects the installed plugin would change: a `behind` verdict says it would
        write a surface, where a newer version number alone changes nothing."""
        return tuple(project for project in self.projects if project.verdict is Verdict.BEHIND)


@dataclass(frozen=True)
class Changes:
    """What reading the world decided about the registry."""

    projects: tuple[Listed, ...]
    pruned: tuple[Pruned, ...]
    to_add: tuple[str, ...]
    already_registered: tuple[str, ...]


# --- The listing: gather, decide, change the registry -------------------------------------------


def list_projects(
    registry: Path,
    *,
    folder: Path | None,
    depth: int,
    at: str,
    read_project: Callable[[Path], Listed | PruneReason],
) -> Listing:
    """The registered projects, after the registry is pruned of those no longer managed and, when
    `folder` is named, joined by the managed projects found under it. An unreadable registry stops
    the call with `RegistryUnreadable` before anything is scanned or changed."""
    known = tuple(entry.root for entry in read_registry(registry).entries)
    walk = walk_for_stamps(folder, depth) if folder is not None else None
    found = _main_checkouts(walk.stamped) if walk is not None else ()
    readings = {root: read_project(Path(root)) for root in dict.fromkeys((*known, *found))}
    changes = reconcile(known, found, readings)
    for root in changes.to_add:
        add(registry, Path(root), at)
    for pruned in changes.pruned:
        drop(registry, Path(pruned.root))
    scan = None
    if walk is not None and folder is not None:
        scan = Scan(str(folder), depth, walk, changes.to_add, changes.already_registered)
    return Listing(changes.projects, changes.pruned, scan)


def reconcile(
    known: Sequence[str], found: Sequence[str], readings: Mapping[str, Listed | PruneReason]
) -> Changes:
    """Decide from the readings alone: a registered project that reads as a reason is pruned, a
    registered one that reads as a row is listed, and a found one that reads as a row and is not
    registered joins, after the registered ones. A found root that reads as a reason is ignored:
    it was never registered, so there is nothing to prune."""
    rows = {root: reading for root, reading in readings.items() if isinstance(reading, Listed)}
    reasons = {root: why for root, why in readings.items() if isinstance(why, PruneReason)}
    to_add = tuple(root for root in found if root in rows and root not in known)
    already = tuple(root for root in found if root in rows and root in known)
    return Changes(
        tuple(rows[root] for root in (*known, *to_add) if root in rows),
        tuple(Pruned(root, reasons[root]) for root in known if root in reasons),
        to_add,
        already,
    )


def _main_checkouts(stamped: Sequence[Path]) -> tuple[str, ...]:
    """The distinct main checkouts of the stamped repositories (a linked worktree names its
    main one), in path order; a directory that stopped being a repository is left out."""
    roots: dict[str, None] = {}
    for path in stamped:
        try:
            roots[str(project_root(path))] = None
        except NotARepository:
            continue
    return tuple(sorted(roots))


def scan_folder(named: str | None, start: Path) -> Path | None:
    """The folder `--scan` names, as a directory that exists; no folder named is no scan."""
    if named is None:
        return None
    folder = (start / named).resolve()
    if not folder.is_dir():
        raise UsageProblem("scan-folder-missing", f"{folder} is not a directory.")
    return folder


# --- The folder walk: the one effect of a scan --------------------------------------------------


def walk_for_stamps(folder: Path, depth: int) -> Walk:
    """Walk `folder` down `depth` levels without following links. A git repository is counted,
    checked for Praxion's stamp and not entered; hidden directories and `node_modules` are not
    entered either, and a directory that cannot be read is reported, never skipped silently."""
    directories = repositories = 0
    stamped: list[Path] = []
    unreadable: list[Path] = []
    pending = [(folder, 0)]
    while pending:
        directory, level = pending.pop()
        directories += 1
        try:
            if (directory / ".git").exists():
                repositories += 1
                if (directory / STAMP_PATH).is_file():
                    stamped.append(directory)
            elif level < depth:
                pending.extend((child, level + 1) for child in _subdirectories(directory))
        except OSError:
            unreadable.append(directory)
    return Walk(directories, repositories, tuple(sorted(stamped)), tuple(sorted(unreadable)))


def _subdirectories(directory: Path) -> list[Path]:
    with os.scandir(directory) as entries:
        return [
            Path(entry.path)
            for entry in entries
            if entry.is_dir(follow_symlinks=False)
            and not entry.name.startswith(".")
            and entry.name not in SKIPPED_DIRECTORIES
        ]


# --- From a status report to a row --------------------------------------------------------------


def listed_from(report: StatusReport) -> Listed:
    answers = report.answers
    return Listed(
        report.project.root,
        report.recorded,
        report.verdict,
        answers.mode.value if answers else None,
        answers.placement.value if answers else None,
    )


# --- The views: text, warnings and one JSON object ----------------------------------------------


def exit_status(listing: Listing, *, behind_only: bool) -> int:
    """Only `--behind` can make a list actionable: it reports work when it shows any."""
    return EXIT_ACTIONABLE if behind_only and listing.behind() else EXIT_OK


def render_listing(listing: Listing, current: str, *, behind_only: bool) -> str:
    shown = listing.behind() if behind_only else listing.projects
    blocks = []
    if listing.scan is not None:
        blocks.append(_scan_lines(listing.scan))
    blocks.append(_table_lines(shown, current, behind_only=behind_only, none=not listing.projects))
    return "\n\n".join("\n".join(lines) for lines in blocks) + "\n"


def _scan_lines(scan: Scan) -> list[str]:
    walked = scan.walk
    found = (
        f"{len(scan.registered) + len(scan.already_registered)} set up with Praxion"
        if scan.registered or scan.already_registered
        else "none set up with Praxion"
    )
    lines = [
        f"Scanned {scan.folder} (depth {scan.depth}): {walked.directories} directories, "
        f"{walked.repositories} git repositories, {found}."
    ]
    if not (scan.registered or scan.already_registered):
        lines.append("Nothing registered.")
        return lines
    registered = f"Registered {len(scan.registered)}: {', '.join(scan.registered) or '-'}"
    if scan.already_registered:
        registered += f"{SEPARATOR}{len(scan.already_registered)} already registered"
    return [*lines[:1], registered + "."]


def _table_lines(
    shown: Sequence[Listed], current: str, *, behind_only: bool, none: bool
) -> list[str]:
    if none:
        return [NO_PROJECTS_TEXT]
    if not shown:
        return [none_behind_text(current)]
    noun = "project" if len(shown) == 1 else "projects"
    title = "Behind contract" if behind_only else "Registered projects — contract"
    lines = [f"{title} {current}{SEPARATOR}{len(shown)} {noun}", ""]
    roots = max(len(project.root) for project in shown)
    recorded = max(len(_recorded_text(project)) for project in shown)
    states = max(len(project.verdict.value) for project in shown)
    for project in shown:
        lines.append(
            f"{INDENT}{project.root:<{roots}}   {_recorded_text(project):<{recorded}}   "
            f"{project.verdict.value:<{states}}   {_answers_text(project)}".rstrip()
        )
    lines.extend(_attention_lines(shown))
    return lines


def none_behind_text(current: str) -> str:
    return f"No registered project is behind contract {current}."


def _attention_lines(shown: Sequence[Listed]) -> list[str]:
    needing = [project for project in shown if project.verdict is not Verdict.CURRENT]
    if not needing:
        return []
    verb = "needs" if len(needing) == 1 else "need"
    lines = ["", f"{len(needing)} {verb} attention."]
    if any(project.verdict is Verdict.BEHIND for project in needing):
        lines[-1] += f" Upgrade every project that is behind: {FIX_BEHIND}"
    return lines


def _recorded_text(project: Listed) -> str:
    return project.recorded or NOT_RECORDED_TEXT


def _answers_text(project: Listed) -> str:
    if project.mode is None or project.placement is None:
        return ""
    return f"{project.mode}{SEPARATOR}{project.placement}"


def warnings_of(listing: Listing) -> tuple[str, ...]:
    """What goes to stderr: the registry entries removed and the directories a scan could not read."""
    lines = []
    if listing.pruned:
        count = len(listing.pruned)
        entries = "entry" if count == 1 else "entries"
        paths = ", ".join(pruned.root for pruned in listing.pruned)
        lines.append(f"Removed {count} registry {entries} no longer on disk or set up: {paths}")
    if listing.scan is not None and listing.scan.walk.unreadable:
        unreadable = listing.scan.walk.unreadable
        directories = "directory" if len(unreadable) == 1 else "directories"
        paths = ", ".join(str(path) for path in unreadable)
        lines.append(f"Warning: skipped {len(unreadable)} unreadable {directories}: {paths}")
    return tuple(lines)


def listing_json(
    listing: Listing, tool: ToolInfo, *, behind_only: bool, status: int
) -> dict[str, Any]:
    shown = listing.behind() if behind_only else listing.projects
    document = envelope(tool, "list", status, [FIX_BEHIND] if listing.behind() else [])
    document["contract_current"] = tool.contract
    document["projects"] = [
        {
            "root": project.root,
            "name": Path(project.root).name,
            "verdict": project.verdict.value,
            "contract_recorded": project.recorded,
            "mode": project.mode,
            "placement": project.placement,
        }
        for project in shown
    ]
    document["pruned"] = [
        {"root": pruned.root, "reason": pruned.reason.value} for pruned in listing.pruned
    ]
    if listing.scan is not None:
        document["scan"] = _scan_json(listing.scan)
    return document


def _scan_json(scan: Scan) -> dict[str, Any]:
    walked = scan.walk
    return {
        "folder": scan.folder,
        "depth": scan.depth,
        "directories": walked.directories,
        "repositories": walked.repositories,
        "set_up": len(scan.registered) + len(scan.already_registered),
        "registered": list(scan.registered),
        "already_registered": list(scan.already_registered),
        "unreadable": [str(path) for path in walked.unreadable],
    }


# --- `upgrade --all`: what each project's upgrade left, and the views over them -----------------


@dataclass(frozen=True)
class Upgraded:
    """A project whose upgrade ran. `counts` is the plan's tally by action word; `decision_pending`
    says a file the person changed is still waiting for their say (a preview has none)."""

    root: str
    recorded: str | None
    counts: Mapping[str, int]
    decision_pending: bool


@dataclass(frozen=True)
class Stopped:
    """A project whose upgrade did not finish: Praxion refused it (`skipped`, nothing changed) or
    could not carry it out (`failed`, and `problem.changes_made` says how far it got)."""

    root: str
    recorded: str | None
    problem: Problem

    @property
    def word(self) -> str:
        return "skipped" if self.problem.status == EXIT_REFUSED else "failed"


ProjectUpgrade = Union[Upgraded, Stopped]  # noqa: UP007 -- runtime value, 3.9 floor


def upgrade_all_status(results: Sequence[ProjectUpgrade]) -> int:
    """A project that stopped outranks one with a decision left, which outranks a clean run."""
    if any(isinstance(result, Stopped) for result in results):
        return EXIT_REFUSED
    pending = any(isinstance(result, Upgraded) and result.decision_pending for result in results)
    return EXIT_ACTIONABLE if pending else EXIT_OK


def render_upgrades(
    results: Sequence[ProjectUpgrade], *, registered: int, current: str, dry_run: bool
) -> str:
    if not registered:
        return NO_PROJECTS_TEXT + "\n"
    if not results:
        return none_behind_text(current) + "\n"
    noun = "project" if registered == 1 else "projects"
    lead = "Would upgrade" if dry_run else "Upgrading"
    lines = [f"{lead} {len(results)} of {registered} registered {noun} to contract {current}", ""]
    width = max(len(result.root) for result in results)
    for result in results:
        lines.append(f"{INDENT}{result.root:<{width}}   {_upgrade_text(result, current, dry_run)}")
        if isinstance(result, Stopped) and result.problem.fixes:
            lines.append(f"{INDENT}{' ' * width}   Fix: {result.problem.fixes[0]}")
    lines.extend(["", _upgrade_summary(results, dry_run=dry_run)])
    return "\n".join(lines) + "\n"


def _upgrade_text(result: ProjectUpgrade, current: str, dry_run: bool) -> str:
    journey = f"{result.recorded or NOT_RECORDED_TEXT} → {current}"
    if isinstance(result, Stopped):
        return f"{journey}   {result.word}: {result.problem.cause}"
    done = SEPARATOR.join(
        f"{count} {PERFORMED_WORDS.get(word, word)}"
        for word, count in result.counts.items()
        if word != "ok"
    )
    if result.decision_pending:
        done += f"{SEPARATOR}a decision is pending"
    verdict = "would be upgraded" if dry_run else "upgraded"
    return f"{journey}   {verdict}: {done}" if done else f"{journey}   {verdict}"


def _upgrade_summary(results: Sequence[ProjectUpgrade], *, dry_run: bool) -> str:
    tally = {"upgraded": 0, "skipped": 0, "failed": 0}
    for result in results:
        tally["upgraded" if isinstance(result, Upgraded) else result.word] += 1
    shown = SEPARATOR.join(f"{count} {word}" for word, count in tally.items() if count)
    return f"{shown}{SEPARATOR}nothing {'is changed' if dry_run else 'was committed or staged'}."


def upgrades_json(
    results: Sequence[ProjectUpgrade],
    tool: ToolInfo,
    *,
    registered: int,
    dry_run: bool,
    status: int,
) -> dict[str, Any]:
    document = envelope(tool, "upgrade", status, [])
    document["scope"] = "all"
    document["dry_run"] = dry_run
    document["registered"] = registered
    document["results"] = [_upgrade_json(result, tool.contract) for result in results]
    return document


def _upgrade_json(result: ProjectUpgrade, current: str) -> dict[str, Any]:
    row: dict[str, Any] = {
        "root": result.root,
        "name": Path(result.root).name,
        "from": result.recorded,
        "to": current,
    }
    if isinstance(result, Stopped):
        problem = result.problem
        row["outcome"] = result.word
        row["reason"] = {"code": problem.code, "message": problem.cause, "fix": list(problem.fixes)}
        return row
    row["outcome"] = "upgraded"
    row["counts"] = dict(result.counts)
    row["decision_pending"] = result.decision_pending
    return row
