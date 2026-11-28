"""The status view: the text `praxion-project status` prints and the JSON it answers with.

Like every view it reads nothing from the world: it takes a `StatusReport` and returns text or a
JSON-ready dict. The report's values, the dressing and the pieces both views share are in
`_project_render`; the plan view is `_project_render_plan`.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from _project_plan import PLUGIN_UPDATE
from _project_render import (
    FACT_GUTTER,
    GAP,
    GREEN,
    INDENT,
    SEPARATOR,
    YELLOW,
    ClonePiece,
    PieceStatus,
    StatusReport,
    StatusRow,
    Style,
    ToolInfo,
    Verdict,
    absolute,
    capability_values,
    envelope,
    external_json,
    external_lines,
    fit_detail,
    join_blocks,
    label_cell,
    paint,
    path_column,
    plugin_source,
    plural,
    project_block,
)
from _project_surface import (
    Absent,
    Decision,
    Foreign,
    Modified,
    Ok,
    Scope,
    Stale,
    Unchecked,
    awaits_decision,
    state_to_wire,
)


def render_status(report: StatusReport, tool: ToolInfo, style: Style = Style()) -> str:  # noqa: B008 -- frozen
    """The `status` view: header, facts, one group per kind of work, the verdict and its fix."""
    blocks: list[list[str]] = [[_status_header(report)]]
    if report.answers is not None:
        blocks.append(_facts(report, tool))
        blocks.append([*_state_groups(report, style), *external_lines(report.external)])
    blocks.append([_verdict_line(report, style), *_fix_lines(report)])
    return join_blocks(blocks)


def _status_header(report: StatusReport) -> str:
    name = report.project.name
    if report.answers is None:
        return (
            f"{name} — {'not set up' if report.recorded is None else 'set up by a newer Praxion'}"
        )
    return f"{name} — {report.answers.mode.value} · {report.answers.placement.value}"


def _facts(report: StatusReport, tool: ToolInfo) -> list[str]:
    project = report.project
    assert report.answers is not None  # set-up reports only: not-set-up prints no facts
    origin = f"  (origin {project.origin})" if project.origin else ""
    checkout_kind = "linked worktree" if project.linked_worktree else "main checkout"
    facts = (
        ("Project", f"{_tilde(project.root, report.home)}{origin}"),
        ("Checkout", f"{_tilde(project.checkout, report.home)}  ({checkout_kind})"),
        ("Capabilities", ", ".join(capability_values(report.answers.capabilities))),
        ("Contract", _contract_fact(report, tool)),
        ("This clone", _clone_fact(report.clone)),
    )
    return [f"{INDENT}{label:<{FACT_GUTTER}}{value}" for label, value in facts]


def _contract_fact(report: StatusReport, tool: ToolInfo) -> str:
    if report.recorded is None:
        contract = f"not recorded{SEPARATOR}{report.current} current"
    elif report.recorded == report.current:
        contract = report.current
    else:
        contract = f"{report.recorded} here{SEPARATOR}{report.current} current"
    return f"{contract}  (plugin {tool.version}, {plugin_source(tool)})"


def _clone_fact(clone: tuple[ClonePiece, ...] | None) -> str:
    if clone is None:
        return "not checked (--committed-only)"
    return SEPARATOR.join(f"{piece.name} {piece.status.value}" for piece in clone)


_STATE_GROUPS: tuple[tuple[type, str], ...] = (
    (Absent, "Missing"),
    (Stale, "Out of date"),
    (Modified, "Changed by you"),
    (Foreign, "Not Praxion's"),
    (Unchecked, "Not checked"),
)


def _state_groups(report: StatusReport, style: Style) -> list[str]:
    listed = (row for row in report.rows if style.verbose or not isinstance(row.state, Ok))
    width = path_column(row.surface.shown for row in listed)
    lines: list[str] = []
    for kind, label in _STATE_GROUPS:
        lines.extend(_group_lines(label, report.with_state(kind), width, style))
    current = report.with_state(Ok)
    if style.verbose:
        lines.extend(_group_lines("Current", current, width, style))
    elif current:
        lines.append(
            f"{INDENT}{label_cell('Current', FACT_GUTTER, style)}{plural(len(current), 'surface')}"
        )
    return lines


def _group_lines(label: str, rows: Sequence[StatusRow], width: int, style: Style) -> list[str]:
    lines: list[str] = []
    for position, row in enumerate(rows):
        shown = row.surface.shown
        lead = len(INDENT) + FACT_GUTTER + max(len(shown), width) + len(GAP)
        detail = fit_detail(lead, _state_detail(row), style)
        gutter = label_cell(label if position == 0 else "", FACT_GUTTER, style)
        lines.append(f"{INDENT}{gutter}{shown:<{width}}{GAP}{detail}".rstrip())
        if style.verbose and isinstance(row.state, Foreign):
            blank = " " * (FACT_GUTTER + width)
            lines.append(f"{INDENT}{blank}{GAP}Evidence: {row.state.evidence}")
    return lines


def _state_detail(row: StatusRow) -> str:
    surface = row.surface
    parts = [surface.capability.value]
    if surface.scope is Scope.LOCAL:
        parts.append("local")
    note = _state_note(row)
    if note:
        parts.append(note)
    return SEPARATOR.join(parts)


def _foreign_note(state: Foreign) -> str:
    if awaits_decision(state):
        return "yours, where Praxion's goes — decide"
    if state.chainable:
        return "yours; apply chains it behind Praxion's"
    if state.decision is None:
        return "yours, in Praxion's way — move it aside, then apply"
    return "yours, left as is"


def _state_note(row: StatusRow) -> str:
    state = row.state
    if isinstance(state, Stale):
        return f"changed in {row.changed_in}"
    if isinstance(state, Modified):
        return (
            "Praxion's changed too — decide"
            if state.decision is Decision.PENDING
            else "kept by you"
        )
    if isinstance(state, Foreign):
        return _foreign_note(state)
    if isinstance(state, Unchecked):
        return state.reason
    return ""


# --- Verdict and fix lines ------------------------------------------------------------------


_VERDICT_WORDS: Mapping[Verdict, str] = {
    Verdict.NOT_SET_UP: "Not set up",
    Verdict.AHEAD: "Ahead",
    Verdict.BEHIND: "Behind",
    Verdict.INCOMPLETE: "Incomplete",
    Verdict.LOCAL_MISSING: "This clone is missing",
    Verdict.DECISION_PENDING: "Decision pending",
    Verdict.UNCHECKED: "Not checked",
    Verdict.CURRENT: "Current",
}


def _verdict_line(report: StatusReport, style: Style) -> str:
    """The verdict sentence, its leading word colored: green when current, yellow otherwise."""
    word = _VERDICT_WORDS[report.verdict]
    text = _verdict_text(report)
    assert text.startswith(word), f"{text!r} does not open with {word!r}"
    code = GREEN if report.verdict is Verdict.CURRENT else YELLOW
    return paint(word, code, style) + text[len(word) :]


def _verdict_text(report: StatusReport) -> str:
    verdict = report.verdict
    if verdict is Verdict.NOT_SET_UP:
        return "Not set up: Praxion has not been applied here."
    if verdict is Verdict.AHEAD:
        return (
            f"Ahead: this project's setup is contract {report.recorded}; the installed plugin "
            f"is older (contract {report.current}) and will not change it."
        )
    if verdict is Verdict.BEHIND:
        return f"Behind: {_counts(report)}."
    if verdict is Verdict.INCOMPLETE:
        return f"Incomplete: {_counts(report)}."
    if verdict is Verdict.LOCAL_MISSING:
        return f"This clone is missing Praxion's {_missing_pieces(report)}."
    if verdict is Verdict.DECISION_PENDING:
        return f"Decision pending: {_pending_text(report)}."
    if verdict is Verdict.UNCHECKED:
        unchecked = report.with_state(Unchecked)
        reason = unchecked[0].state.reason  # type: ignore[union-attr]
        count = plural(len(unchecked), "surface")
        return f"Not checked: {count} could not be inspected ({reason})."
    kept = len(report.kept)
    if not kept:
        return "Current."
    verb = "is" if kept == 1 else "are"
    return f"Current. ({plural(kept, 'surface')} you changed {verb} kept.)"


def _pending_text(report: StatusReport) -> str:
    edited = sum(isinstance(row.state, Modified) for row in report.pending)
    held = len(report.pending) - edited
    terms = (
        (edited, f"you changed {plural(edited, 'surface')} that Praxion has also changed"),
        (held, f"you have your own file at {plural(held, 'place')} Praxion writes to"),
    )
    return "; ".join(text for count, text in terms if count)


def _counts(report: StatusReport) -> str:
    missing = len(report.with_state(Absent))
    stale = len(report.with_state(Stale))
    pending = len(report.pending)
    held = sum(isinstance(row.state, Foreign) for row in report.unmet())
    terms = (
        (missing, "missing"),
        (stale, "out of date"),
        (held, "held by your own file"),
        (pending, f"{'decision' if pending == 1 else 'decisions'} pending"),
    )
    return ", ".join(f"{count} {word}" for count, word in terms if count)


def _missing_pieces(report: StatusReport) -> str:
    pieces = [piece.name for piece in report.clone or () if piece.status is not PieceStatus.OK]
    return ", ".join(pieces) if pieces else "local machinery"


@dataclass(frozen=True)
class _Fix:
    """A fix line: `command` is the one runnable thing, `lead` and `tail` frame it in prose."""

    command: str
    lead: str = ""
    tail: str = ""


_ONBOARD_HINT = "   (in a session: /praxion:onboard-project)"
_UPGRADE_HINT = "   (in a session: /praxion:upgrade-project)"
_FIXES: Mapping[Verdict, _Fix] = {
    Verdict.NOT_SET_UP: _Fix("{tool} apply", tail=_ONBOARD_HINT),
    Verdict.AHEAD: _Fix(PLUGIN_UPDATE),
    Verdict.BEHIND: _Fix("{tool} upgrade", tail=_UPGRADE_HINT),
    Verdict.INCOMPLETE: _Fix("{tool} apply", tail=_ONBOARD_HINT),
    Verdict.LOCAL_MISSING: _Fix(
        "{tool} apply --local-only",
        tail="   (changes no committed file; in a session: /praxion:onboard-project)",
    ),
    Verdict.DECISION_PENDING: _Fix(
        "{tool} plan --diff {surface}",
        tail=f", then apply --take or --keep{_UPGRADE_HINT}",
    ),
    Verdict.UNCHECKED: _Fix("{tool} status", lead="resolve the reason above, then: "),
}


def _fix_command(report: StatusReport) -> str | None:
    fix = _FIXES.get(report.verdict)
    if fix is None:
        return None
    surface = report.pending[0].surface.id if report.pending else ""
    return fix.command.format(tool=report.tool, surface=surface)


def _fix_lines(report: StatusReport) -> list[str]:
    command = _fix_command(report)
    if command is None:
        return []
    fix = _FIXES[report.verdict]
    return [f"Fix: {fix.lead}{command}{fix.tail}"]


# --- Status JSON ----------------------------------------------------------------------------


def status_json(report: StatusReport, tool: ToolInfo) -> dict[str, Any]:
    """The single JSON object of `status --json`."""
    command = _fix_command(report)
    document = envelope(tool, "status", report.exit_status, [command] if command else [])
    document.update(
        project_block(report.project, report.answers, report.recorded, report.current, tool)
    )
    document["verdict"] = report.verdict.value
    document["problems"] = [problem.value for problem in report.problems]
    document["counts"] = _state_counts(report.rows)
    document["surfaces"] = [_surface_json(row, report.project.root) for row in report.rows]
    if report.external:
        document["external"] = external_json(report.external)
    return document


def _surface_json(row: StatusRow, root: str) -> dict[str, Any]:
    surface = row.surface
    return {
        "id": surface.id,
        "path": absolute(root, surface.path),
        "label": surface.label,
        "capability": surface.capability.value,
        "scope": surface.scope.value,
        "class": surface.klass.value,
        **state_to_wire(row.state),
        "changed_in": row.changed_in,
    }


def _state_counts(rows: Iterable[StatusRow]) -> dict[str, int]:
    return dict(Counter(state_to_wire(row.state)["state"] for row in rows))


def _tilde(path: str, home: str) -> str:
    if home and (path == home or path.startswith(home + "/")):
        return "~" + path[len(home) :]
    return path
