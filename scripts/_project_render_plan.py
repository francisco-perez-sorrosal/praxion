"""The plan half of what `praxion-project` prints: the `plan` view, which `--dry-run` prints byte
for byte, and its single JSON object.

Like `_project_render`, it reads nothing: a `PlanReport` carries every value a view needs, and
the view derives its exit status from the rows alone.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from _exit_contract import EXIT_ACTIONABLE, EXIT_OK
from _project_answers import Answers
from _project_plan import ActionVerb
from _project_render import (
    BOLD,
    DEFAULT_TOOL,
    EXTERNAL_LABEL,
    GAP,
    INDENT,
    SEPARATOR,
    ExternalRow,
    ProjectInfo,
    Style,
    SurfaceRow,
    ToolInfo,
    absolute,
    envelope,
    external_json,
    external_lines,
    fit_detail,
    join_blocks,
    paint,
    path_column,
    plural,
    project_block,
    uninstall_json,
    uninstall_lines,
)
from _project_surface import Capability, Scope


@dataclass(frozen=True)
class PlanRow:
    """One listed surface. `settled` marks a keep that is no decision: the user changed the
    surface and Praxion's text is the same as when they did, so there is nothing to choose."""

    surface: SurfaceRow
    verb: ActionVerb
    settled: bool = False
    # False for a record no commit holds: it is deleted, not archived, and is listed as such.
    in_git: bool = True


@dataclass(frozen=True)
class NewCapability:
    """A capability this project has not selected that the contract gained after the project's
    own setup: `since` is the contract version that added it."""

    id: str
    since: str
    summary: str


@dataclass(frozen=True)
class NotInstalledRow:
    """A file the chosen capabilities would write in the project and its placement withholds:
    under sidecar placement a tracked file is written only when it is named with `--share`."""

    id: str
    capability: Capability
    path: str


NOT_INSTALLED_LABEL = "Not installed — tracked in the project, not shared"


# One line per capability a person can add; `core` is always on and is never offered.
CAPABILITY_SUMMARIES: Mapping[Capability, str] = {
    Capability.OBSERVABILITY: "Observability: a log of what agents did in each session",
    Capability.ARCH: "Architecture: a design target checked at commit time",
    Capability.QUALITY: "Quality: linter, formatter and type-check baselines",
    Capability.TESTS: "Tests: test layout and the conventions that keep them honest",
    Capability.CI: "CI: workflows that check and repair a pull request",
    Capability.AAC: "Architecture-as-Code: fitness tests, diagrams, golden-rule gate",
    Capability.ML: "ML: evaluation-driven conventions for model work",
    Capability.OBSIDIAN: "Obsidian: the project's notes readable as a vault",
    Capability.CODEX: "Codex: AGENTS.md and the Codex adapter, set up by its installer",
    Capability.CURSOR: "Cursor: the project's .cursor/ rules and skills, set up by its installer",
}


@dataclass(frozen=True)
class PlanReport:
    """What a run would do. `verb` is the command the person typed (`plan`, or `apply` with
    `--dry-run`), `run_next` the command that would carry the plan out. `recorded` is the
    stamp's contract, `None` without one; `new_setup` marks a project Praxion never touched.
    `ok_count` counts the surfaces already current. `digest` is `Plan.digest`."""

    project: ProjectInfo
    answers: Answers
    recorded: str | None
    current: str
    rows: tuple[PlanRow, ...]
    ok_count: int
    digest: str
    verb: str = "plan"
    run_next: str = "apply"
    new_setup: bool = False
    added: tuple[Capability, ...] = ()
    removed: tuple[Capability, ...] = ()
    dry_run: bool = True
    tool: str = DEFAULT_TOOL
    new_capabilities: tuple[NewCapability, ...] = ()
    external: tuple[ExternalRow, ...] = ()
    not_installed: tuple[NotInstalledRow, ...] = ()
    uninstalls: tuple[ExternalRow, ...] = ()

    def rows_of(self, verb: ActionVerb) -> tuple[PlanRow, ...]:
        return tuple(row for row in self.rows if row.verb is verb)

    @property
    def acting(self) -> tuple[PlanRow, ...]:
        return tuple(row for row in self.rows if row.verb not in _NOT_A_CHANGE)

    @property
    def decisions(self) -> tuple[PlanRow, ...]:
        return tuple(row for row in self.rows_of(ActionVerb.KEEP) if not row.settled)

    @property
    def has_work(self) -> bool:
        """A run would write something or run an uninstaller."""
        return bool(self.acting or self.uninstalls)

    @property
    def exit_status(self) -> int:
        return EXIT_ACTIONABLE if self.has_work else EXIT_OK


# Rows a plan lists without writing for them: the user's choices and what is left alone.
_NOT_A_CHANGE = frozenset({ActionVerb.KEEP, ActionVerb.UNTOUCHED, ActionVerb.EXTERNAL})

# A group longer than this prints one line per capability, unless `--verbose` expands it.
COLLAPSE_ABOVE = 12

# The fixed group order and each group's label and count phrase (None: not counted as a change).
_PLAN_GROUPS: tuple[tuple[ActionVerb, str, str | None], ...] = (
    (ActionVerb.ADD, "Add", "to add"),
    (ActionVerb.UPDATE, "Update", "to update"),
    (ActionVerb.CHAIN, "Chain with yours", "to chain"),
    (ActionVerb.TAKE, "Replace yours (--take)", "to replace"),
    (ActionVerb.UNARCHIVE, "Bring back from git history", "to bring back"),
    (ActionVerb.REMOVE, "Remove", "to remove"),
    (ActionVerb.RESTORE, "Restore yours", "to restore"),
    (ActionVerb.ARCHIVE, "Archive to git history", "to archive"),
    (ActionVerb.PURGE, "Delete for good", "to delete"),
    (ActionVerb.DISCARD, "Delete with the record — ignored by git", "ignored to delete"),
    (ActionVerb.KEEP, "You changed it — kept", None),
    (ActionVerb.UNTOUCHED, "Not Praxion's — untouched", None),
    (ActionVerb.EXTERNAL, EXTERNAL_LABEL, None),
)
# The archive's sibling: a record no commit holds is deleted and cannot be brought back.
UNHELD_LABEL = "Delete — not in git history"
UNHELD_PHRASE = "to delete"


def render_plan(report: PlanReport, style: Style = Style()) -> str:  # noqa: B008 -- frozen
    """The `plan` view, which `--dry-run` prints byte for byte."""
    return join_blocks([*plan_listing(report, style), _plan_trailer(report)])


def plan_listing(report: PlanReport, style: Style) -> list[list[str]]:
    """The header and the grouped rows, the same in `plan`, `--dry-run` and a real run: only the
    trailer after them differs."""
    return [[_plan_header(report)], _plan_groups(report, style)]


def _plan_header(report: PlanReport) -> str:
    answers = report.answers
    lead = f"{answers.mode.value}{SEPARATOR}{answers.placement.value}"
    if report.new_setup:
        lead = f"new setup: {lead}"
    if report.recorded is None:
        contract = f"contract {'' if report.new_setup else 'not recorded → '}{report.current}"
    elif report.recorded == report.current:
        contract = f"contract {report.current}"
    else:
        contract = f"contract {report.recorded} → {report.current}"
    header = f"{report.project.name} — {lead}{SEPARATOR}{contract}"
    changes = [f"+{c.value}" for c in report.added] + [f"-{c.value}" for c in report.removed]
    return f"{header}{SEPARATOR}capabilities {' '.join(changes)}" if changes else header


def _listed_groups(report: PlanReport) -> list[tuple[str, str | None, tuple[PlanRow, ...]]]:
    """The non-empty groups in their fixed order, each as (label, count phrase, rows)."""
    groups: list[tuple[str, str | None, tuple[PlanRow, ...]]] = []
    for verb, label, phrase in _PLAN_GROUPS:
        rows = report.rows_of(verb)
        if verb is ActionVerb.ARCHIVE:
            groups.append((label, phrase, tuple(row for row in rows if row.in_git)))
            unheld = tuple(row for row in rows if not row.in_git)
            groups.append((UNHELD_LABEL, UNHELD_PHRASE, unheld))
        else:
            groups.append((label, phrase, rows))
    return [group for group in groups if group[2]]


def _plan_groups(report: PlanReport, style: Style) -> list[str]:
    width = path_column(row.surface.shown for row in report.rows)
    lines: list[str] = []
    for label, _, group in _listed_groups(report):
        lines.append(paint(f"{label} ({len(group)})", BOLD, style))
        if len(group) > COLLAPSE_ABOVE and not style.verbose:
            lines.extend(_collapsed(group))
            continue
        for row in group:
            shown = row.surface.shown
            lead = len(INDENT) + max(len(shown), width) + len(GAP)
            detail = fit_detail(lead, _plan_detail(row, report), style)
            lines.append(f"{INDENT}{shown:<{width}}{GAP}{detail}".rstrip())
    lines.extend(external_lines(report.external))
    lines.extend(uninstall_lines(report.uninstalls))
    lines.extend(_not_installed_lines(report.not_installed))
    if report.ok_count:
        lines.append(f"Up to date: {plural(report.ok_count, 'surface')}.")
    return lines


def _not_installed_lines(rows: Sequence[NotInstalledRow]) -> list[str]:
    if not rows:
        return []
    width = max(len(row.capability.value) for row in rows)
    lines = [f"{NOT_INSTALLED_LABEL} ({len(rows)})"]
    for row in rows:
        share = f"{row.path}{GAP}to write it: --share {row.path}"
        lines.append(f"{INDENT}{row.capability.value:<{width}}{GAP}{share}")
    return lines


def _collapsed(group: Sequence[PlanRow]) -> list[str]:
    """One line per capability, in the capability order, in place of a group too long to read."""
    by_capability = {
        capability: [row for row in group if row.surface.capability is capability]
        for capability in Capability
    }
    named = {capability: rows for capability, rows in by_capability.items() if rows}
    width = max(len(capability.value) for capability in named)
    return [
        f"{INDENT}{capability.value:<{width}}{GAP}{_summary(rows)}"
        for capability, rows in named.items()
    ]


def _summary(rows: Sequence[PlanRow]) -> str:
    """What a capability's rows come to: files counted by their top directory, a shared file's
    several parts counted together, a lone row by its own name, and this clone's pieces last."""
    local = [row for row in rows if row.surface.scope is Scope.LOCAL]
    by_place: dict[str, list[PlanRow]] = {}
    for row in rows:
        if row.surface.scope is not Scope.LOCAL:
            by_place.setdefault(row.surface.path.split("/")[0], []).append(row)
    parts = [_place_summary(place, group) for place, group in by_place.items()]
    if local:
        parts.append(plural(len(local), "local piece"))
    return ", ".join(parts)


def _place_summary(place: str, group: Sequence[PlanRow]) -> str:
    if len(group) == 1:
        return group[0].surface.shown
    if all("/" in row.surface.path for row in group):
        return f"{len(group)} files under {place}/"
    return f"{len(group)} parts of {place}"


_PLAN_DETAILS: Mapping[ActionVerb, str] = {
    ActionVerb.ADD: "not there yet",
    ActionVerb.UPDATE: "replaced with the {current} text",
    ActionVerb.CHAIN: "your hook keeps running first; restored by remove",
    ActionVerb.TAKE: "yours is replaced with the {current} text",
    ActionVerb.REMOVE: "no longer selected; unchanged since Praxion wrote it",
    ActionVerb.DISCARD: "named by Praxion's own ignore line; no commit holds it",
    ActionVerb.KEEP: "yours; Praxion's differs — see: {tool} plan --diff {path}",
    ActionVerb.UNTOUCHED: "yours; Praxion's baseline is not installed over it",
}
_SETTLED_KEEP_DETAIL = "yours; Praxion's text has not changed since"
_UNHELD_DETAIL = "no commit holds it, so nothing brings it back"


def _detail_template(row: PlanRow) -> str:
    if row.settled:
        return _SETTLED_KEEP_DETAIL
    return _UNHELD_DETAIL if not row.in_git else _PLAN_DETAILS.get(row.verb, "")


def _plan_detail(row: PlanRow, report: PlanReport) -> str:
    template = _detail_template(row)
    detail = template.format(current=report.current, tool=report.tool, path=row.surface.path)
    if row.surface.scope is Scope.LOCAL:
        return f"{detail}{SEPARATOR}local" if detail else "local"
    return detail


def _plan_trailer(report: PlanReport) -> list[str]:
    run = f"{report.tool} {report.run_next}"
    if report.has_work:
        counts = [f"{len(group)} {phrase}" for _, phrase, group in _listed_groups(report) if phrase]
        if report.uninstalls:
            counts.append(f"{len(report.uninstalls)} to uninstall")
        return [
            f"{SEPARATOR.join(counts)}{SEPARATOR}nothing is committed or staged.",
            f"Run: {run}",
        ]
    waiting = [*_decisions_waiting(report), *_places_held(report)]
    if waiting:
        return [f"Nothing to change; {'; '.join(waiting)}"]
    return [f"Up to date: nothing to change (contract {report.current})."]


def _decisions_waiting(report: PlanReport) -> list[str]:
    if not report.decisions:
        return []
    count = plural(len(report.decisions), "decision")
    first = report.decisions[0].surface.path
    return [f"{count} pending: {report.tool} plan --diff {first}, then --take or --keep"]


def _places_held(report: PlanReport) -> list[str]:
    """The places held by the person's own file that Praxion cannot act on: a plan that leaves
    them unresolved is not up to date, and the person is the one who clears them."""
    held = report.rows_of(ActionVerb.UNTOUCHED)
    if not held:
        return []
    count = plural(len(held), "place")
    names = ", ".join(row.surface.shown for row in held)
    move = "it" if len(held) == 1 else "each"
    return [
        f"{count} held by your own file: {names} — move {move} aside, "
        f"then: {report.tool} {report.run_next}"
    ]


def plan_json(report: PlanReport, tool: ToolInfo) -> dict[str, Any]:
    """The single JSON object of `plan --json` (and of a `--dry-run`)."""
    run = f"{report.tool} {report.run_next}"
    document = envelope(tool, report.verb, report.exit_status, [run] if report.has_work else [])
    document.update(
        project_block(report.project, report.answers, report.recorded, report.current, tool)
    )
    document["dry_run"] = report.dry_run
    if report.added or report.removed:
        document["answers_change"] = {
            "capabilities_added": [c.value for c in report.added],
            "capabilities_removed": [c.value for c in report.removed],
        }
    document["digest"] = report.digest
    document["actions"] = [_action_json(row, report) for row in report.rows]
    counts = {verb.value: len(report.rows_of(verb)) for verb, _, _ in _PLAN_GROUPS}
    counts = {word: count for word, count in counts.items() if count}
    if report.ok_count:
        counts["ok"] = report.ok_count
    document["counts"] = counts
    if report.external:
        document["external"] = external_json(report.external)
    if report.uninstalls:
        document["uninstall"] = uninstall_json(report.uninstalls)
    if report.not_installed:
        document["not_installed"] = [
            {"id": row.id, "capability": row.capability.value, "path": row.path}
            for row in report.not_installed
        ]
    if report.new_capabilities:
        document["new_capabilities"] = [
            {"id": new.id, "since": new.since, "summary": new.summary}
            for new in report.new_capabilities
        ]
    return document


def _action_json(row: PlanRow, report: PlanReport) -> dict[str, Any]:
    surface = row.surface
    return {
        "action": row.verb.value,
        "surface": surface.id,
        "path": absolute(report.project.root, surface.path),
        "label": surface.label,
        "scope": surface.scope.value,
        "class": surface.klass.value,
        "detail": _plan_detail(row, report),
    }
