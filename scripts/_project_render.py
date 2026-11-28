"""Everything `praxion-project` prints: the status and plan views, the refusal, the first-steps
card and the single JSON object of a `--json` run.

The rule that shapes the module: **nothing in here reads the world**. Every function takes
already-computed values (a `StatusReport`, a `PlanReport`, a `Problem`) and returns text or a
JSON-ready dict, so a rendering can never become a second, quietly-disagreeing source of truth
about the project (the discipline `_sidecar_render` applies to `praxion-sidecar`).

A report derives its own verdict and exit status from its rows, and nothing else supplies them,
so no caller can print `Current.` over a surface that is missing, behind or unchecked: the
word is only reachable from a report whose rows allow it. A plan with nothing to write says
`Up to date` only when no decision is waiting on the user either.

How a view is dressed (color, `$COLUMNS` cut, `--verbose`) is a `Style` the caller reads from
the terminal and hands in; the plan view is in `_project_render_plan`.

Not here yet, for the step that acts on what it needs: the `Done:` trailers of a real run, the
`remove` row notes and the JSON's `new_capabilities`.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import posixpath
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from _exit_contract import (
    EXIT_ACTIONABLE,
    EXIT_ENVIRONMENT,
    EXIT_OK,
    EXIT_REFUSED,
    EXIT_USAGE,
)
from _project_answers import Answers
from _project_plan import PLUGIN_UPDATE
from _project_surface import (
    Absent,
    Capability,
    Decision,
    Foreign,
    Klass,
    Modified,
    Ok,
    Placement,
    Scope,
    Stale,
    SurfaceState,
    Unchecked,
    _version_key,
    awaits_decision,
    state_to_wire,
)

SCHEMA = 1
DEFAULT_TOOL = "praxion-project"
INDENT = "  "
SEPARATOR = " · "
FACT_GUTTER = 15
MAX_PATH_COLUMN = 48
GAP = "  "
BOLD = "\x1b[1m"
GREEN = "\x1b[32m"
YELLOW = "\x1b[33m"
RESET = "\x1b[0m"
ELLIPSIS = "…"

OUTCOMES: Mapping[int, str] = {
    EXIT_OK: "ok",
    EXIT_ACTIONABLE: "actionable",
    EXIT_USAGE: "usage",
    EXIT_REFUSED: "refused",
    EXIT_ENVIRONMENT: "environment",
}


def outcome_of(exit_status: int) -> str:
    """The JSON `outcome` word for an exit status; the two are one fact in two spellings."""
    return OUTCOMES[exit_status]


# --- Values: what a caller hands in ---------------------------------------------------------


class ProjectKind(enum.Enum):
    MANAGED = "managed"
    PLUGIN_SOURCE = "plugin-source"
    UNMANAGED = "unmanaged"


class Location(enum.Enum):
    """Where the command was started, relative to the project's main checkout."""

    ROOT = "root"
    SUBDIRECTORY = "subdirectory"
    LINKED_WORKTREE = "linked-worktree"


class Committed(enum.Enum):
    """How much of Praxion's committed setup the repository holds."""

    NONE = "none"
    PARTIAL = "partial"
    FULL = "full"
    HACKATHON = "hackathon"
    PLUGIN_SOURCE = "plugin-source"


class LocalState(enum.Enum):
    """How much of Praxion's machinery this clone holds."""

    ABSENT = "absent"
    PARTIAL = "partial"
    CURRENT = "current"
    NOT_CHECKED = "not-checked"


class RecordState(enum.Enum):
    """`.ai-state/`: in the tree, gone from it with git history still holding one, or never there."""

    PRESENT = "present"
    ABSENT = "absent"
    ARCHIVED = "archived"


class HooksTarget(enum.Enum):
    """Where this clone's finalize hooks run Praxion from."""

    PLUGIN = "plugin"
    DEVELOPMENT_CHECKOUT = "development-checkout"
    MISSING = "missing"


class AnswersSource(enum.Enum):
    STAMP = "stamp"
    STAMP_INFERRED = "stamp-inferred"
    DEFAULTS = "defaults"
    NONE = "none"


@dataclass(frozen=True)
class Detected:
    """What the repository shows about itself, independent of the answers."""

    location: Location = Location.ROOT
    committed: Committed = Committed.NONE
    local: LocalState = LocalState.NOT_CHECKED
    placement: Placement | None = None
    foreign: tuple[str, ...] = ()


@dataclass(frozen=True)
class RecordInfo:
    state: RecordState = RecordState.ABSENT
    restore_from: str | None = None


@dataclass(frozen=True)
class HooksInfo:
    """`target` is where a finalize hook that is a link leads, `None` when there is none to name."""

    target: str | None = None
    kind: HooksTarget = HooksTarget.MISSING


@dataclass(frozen=True)
class Style:
    """How a view is dressed: color on the group labels and the verdict word, detail text cut at
    `columns`, and `verbose` to list what a view otherwise counts."""

    color: bool = False
    columns: int | None = None
    verbose: bool = False


def use_color(is_terminal: bool, environ: Mapping[str, str]) -> bool:
    """Color only on a terminal that wants it: `NO_COLOR` set or `TERM=dumb` turn it off."""
    return is_terminal and "NO_COLOR" not in environ and environ.get("TERM") != "dumb"


def terminal_columns(environ: Mapping[str, str]) -> int | None:
    """The `COLUMNS` width, `None` when unset or not a positive whole number."""
    value = environ.get("COLUMNS", "")
    return int(value) if value.isdigit() and int(value) > 0 else None


@dataclass(frozen=True)
class ToolInfo:
    """The running tool: `source` is `plugin` (the installed plugin) or `checkout`."""

    version: str
    contract: str
    path: str
    source: str


@dataclass(frozen=True)
class ProjectInfo:
    root: str
    checkout: str
    name: str
    kind: ProjectKind
    origin: str | None = None
    registered: bool = False
    detected: Detected = Detected()
    record: RecordInfo = RecordInfo()
    hooks: HooksInfo = HooksInfo()
    answers_source: AnswersSource = AnswersSource.NONE

    @property
    def linked_worktree(self) -> bool:
        return self.detected.location is Location.LINKED_WORKTREE


@dataclass(frozen=True)
class SurfaceRow:
    """The part of a surface both views print: where it is and what it belongs to. `label`
    qualifies a shared file (`"Praxion Process" block`)."""

    id: str
    path: str
    label: str
    capability: Capability
    scope: Scope
    klass: Klass

    @property
    def shown(self) -> str:
        return f"{self.path} {self.label}" if self.label else self.path


@dataclass(frozen=True)
class StatusRow:
    surface: SurfaceRow
    state: SurfaceState
    changed_in: str


@dataclass(frozen=True)
class ExternalRow:
    """A surface another installer owns, listed under the capability that selects it: the
    command that sets it up, the one that checks it and the one that takes it out (each `None`
    when its owner has none), run from the plugin root. Praxion runs only the last, and only in
    a confirmed `remove`; the onboarding skill runs the first."""

    id: str
    capability: Capability
    installer: str
    check: str | None = None
    uninstaller: str | None = None


EXTERNAL_LABEL = "Yours to do — outside this repo"


def external_lines(rows: Sequence[ExternalRow]) -> list[str]:
    """One line per external surface, under the label the plan view groups them by."""
    if not rows:
        return []
    width = max(len(row.capability.value) for row in rows)
    lines = [f"{EXTERNAL_LABEL} ({len(rows)})"]
    for row in rows:
        check = f"{SEPARATOR}check: {row.check}" if row.check else ""
        lines.append(f"{INDENT}{row.capability.value:<{width}}{GAP}run: {row.installer}{check}")
    return lines


def external_json(rows: Sequence[ExternalRow]) -> list[dict[str, Any]]:
    return [
        {
            "id": row.id,
            "capability": row.capability.value,
            "installer": row.installer,
            "check": row.check,
        }
        for row in rows
    ]


UNINSTALL_LABEL = "Uninstalled by their own installers"


def uninstall_lines(rows: Sequence[ExternalRow]) -> list[str]:
    """One line per external surface a removal takes out by running its uninstaller."""
    if not rows:
        return []
    width = max(len(row.capability.value) for row in rows)
    lines = [f"{UNINSTALL_LABEL} ({len(rows)})"]
    lines.extend(
        f"{INDENT}{row.capability.value:<{width}}{GAP}run: {row.uninstaller}" for row in rows
    )
    return lines


def uninstall_json(rows: Sequence[ExternalRow]) -> list[dict[str, Any]]:
    return [
        {"id": row.id, "capability": row.capability.value, "uninstaller": row.uninstaller}
        for row in rows
    ]


@dataclass(frozen=True)
class Leftover:
    """Something a removal leaves for the person to decide: what it is, and the commands that
    delete it. Praxion prints them and never runs them."""

    what: str
    commands: tuple[str, ...]


LEFTOVER_LABEL = "Left for you to decide"


def leftover_lines(rows: Sequence[Leftover]) -> list[str]:
    if not rows:
        return []
    lines = [f"{LEFTOVER_LABEL} ({len(rows)})"]
    for row in rows:
        lines.append(f"{INDENT}{row.what}")
        lines.extend(f"{INDENT}{INDENT}{command}" for command in row.commands)
    return lines


def leftover_json(rows: Sequence[Leftover]) -> list[dict[str, Any]]:
    return [{"what": row.what, "commands": list(row.commands)} for row in rows]


class PieceStatus(enum.Enum):
    OK = "ok"
    MISSING = "missing"
    PARTIAL = "partial"


@dataclass(frozen=True)
class ClonePiece:
    """One user-facing piece of this clone's local machinery (`commit gate`, `merge driver`)."""

    name: str
    status: PieceStatus


class Verdict(enum.Enum):
    # Declaration order is the precedence: the first that holds is the verdict.
    NOT_SET_UP = "not-set-up"
    AHEAD = "ahead"
    BEHIND = "behind"
    INCOMPLETE = "incomplete"
    LOCAL_MISSING = "local-missing"
    DECISION_PENDING = "decision-pending"
    UNCHECKED = "unchecked"
    CURRENT = "current"


@dataclass(frozen=True)
class StatusReport:
    """What `status` found. `answers` is `None` when Praxion is not set up here; `recorded` is
    the contract in the project's stamp, `None` when it has none; `clone` is `None` when this
    clone's machinery was not checked (`--committed-only`)."""

    project: ProjectInfo
    answers: Answers | None
    recorded: str | None
    current: str
    rows: tuple[StatusRow, ...]
    clone: tuple[ClonePiece, ...] | None = None
    home: str = ""
    tool: str = DEFAULT_TOOL
    external: tuple[ExternalRow, ...] = ()

    @property
    def problems(self) -> tuple[Verdict, ...]:
        return tuple(verdict for verdict, holds in _HOLDS.items() if holds(self))

    @property
    def verdict(self) -> Verdict:
        return self.problems[0] if self.problems else Verdict.CURRENT

    @property
    def exit_status(self) -> int:
        return EXIT_OK if self.verdict is Verdict.CURRENT else EXIT_ACTIONABLE

    def with_state(self, *kinds: type, scope: Scope | None = None) -> tuple[StatusRow, ...]:
        return tuple(
            row
            for row in self.rows
            if isinstance(row.state, kinds) and (scope is None or row.surface.scope is scope)
        )

    @property
    def pending(self) -> tuple[StatusRow, ...]:
        """The edits and the held places that wait on the person's keep or take."""
        return tuple(row for row in self.rows if awaits_decision(row.state))

    @property
    def kept(self) -> tuple[StatusRow, ...]:
        return tuple(row for row in self.with_state(Modified) if row not in self.pending)

    @property
    def recorded_is_older(self) -> bool:
        return self.recorded is None or _version_key(self.recorded) < _version_key(self.current)

    @property
    def recorded_is_newer(self) -> bool:
        return self.recorded is not None and _version_key(self.recorded) > _version_key(
            self.current
        )


# What makes each verdict hold. They are independent facts, listed together as `problems`; the
# verdict is the first of them in `Verdict` order.
_HOLDS: Mapping[Verdict, Any] = {
    Verdict.NOT_SET_UP: lambda r: r.answers is None and r.recorded is None,
    Verdict.AHEAD: lambda r: r.recorded_is_newer,
    Verdict.BEHIND: lambda r: (
        r.answers is not None
        and r.recorded_is_older
        and bool(r.with_state(Absent, Stale) or r.pending)
    ),
    Verdict.INCOMPLETE: lambda r: (
        r.recorded == r.current and bool(r.with_state(Absent, Stale, scope=Scope.COMMITTED))
    ),
    Verdict.LOCAL_MISSING: lambda r: bool(r.with_state(Absent, Stale, scope=Scope.LOCAL)),
    Verdict.DECISION_PENDING: lambda r: bool(r.pending),
    Verdict.UNCHECKED: lambda r: bool(r.with_state(Unchecked)),
}


# --- Status text ----------------------------------------------------------------------------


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
        decide = awaits_decision(state)
        return "yours, where Praxion's goes — decide" if decide else "yours, left as is"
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
    terms = (
        (missing, "missing"),
        (stale, "out of date"),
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


# --- The first-steps card -------------------------------------------------------------------


def first_steps(directory: str, tool: str = DEFAULT_TOOL) -> str:
    """The last block of a successful `init`: no model session starts and no demo runs."""
    lines = (
        "Next",
        f"{INDENT}cd {directory} && claude",
        f"{INDENT}Ask for the first thing to build; Praxion sizes the process and picks the agents.",
        f"{INDENT}Commit the setup when you are ready: /praxion:co",
        f"{INDENT}Check it any time: {tool} status",
    )
    return "\n".join(lines) + "\n"


# --- Shared pieces --------------------------------------------------------------------------


def envelope(
    tool: ToolInfo, verb: str, exit_status: int, next_commands: list[str]
) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "tool": asdict(tool),
        "verb": verb,
        "outcome": outcome_of(exit_status),
        "next": next_commands,
    }


def project_block(
    project: ProjectInfo,
    answers: Answers | None,
    recorded: str | None,
    current: str,
    tool: ToolInfo,
) -> dict[str, Any]:
    detected = project.detected
    block: dict[str, Any] = {
        "project": {
            "root": project.root,
            "checkout": project.checkout,
            "name": project.name,
            "kind": project.kind.value,
            "origin": project.origin,
            "registered": project.registered,
        },
        "detected": {
            "location": detected.location.value,
            "committed": detected.committed.value,
            "local": detected.local.value,
            "placement": detected.placement.value if detected.placement else "none",
            "foreign": list(detected.foreign),
        },
        "answers_source": project.answers_source.value,
        "contract": {"recorded": recorded, "current": current},
        "plugin": {
            "version": tool.version,
            "root": posixpath.dirname(posixpath.dirname(tool.path)),
            "source": plugin_source(tool),
        },
        "local": {
            "hooks_target": project.hooks.target,
            "hooks_target_kind": project.hooks.kind.value,
        },
        "record": {
            "state": project.record.state.value,
            "restore_from": project.record.restore_from,
        },
    }
    if answers is not None:
        block["answers"] = {
            "mode": answers.mode.value,
            "capabilities": capability_values(answers.capabilities),
            "placement": answers.placement.value,
        }
    return block


def plugin_source(tool: ToolInfo) -> str:
    """Where the running plugin came from: the marketplace, or a checkout of its source."""
    return "marketplace" if tool.source == "plugin" else "checkout"


# --- Dressing ---------------------------------------------------------------------------------


def paint(text: str, code: str, style: Style) -> str:
    return f"{code}{text}{RESET}" if style.color and text else text


def label_cell(label: str, width: int, style: Style) -> str:
    """A group label padded to `width`; the padding stays uncolored, so removing the escapes
    gives back the plain view."""
    return paint(label, BOLD, style) + " " * max(width - len(label), 0)


def fit_detail(lead: int, detail: str, style: Style) -> str:
    """`detail` cut to fit `style.columns` after `lead` printed characters. A path is never cut,
    so a row too wide for the terminal keeps its path and a one-character detail."""
    if style.columns is None:
        return detail
    room = max(style.columns - lead, 1)
    return detail if len(detail) <= room else detail[: room - 1] + ELLIPSIS


def join_blocks(blocks: Sequence[Sequence[str]]) -> str:
    return "\n\n".join("\n".join(block) for block in blocks if block) + "\n"


def path_column(shown: Iterable[str]) -> int:
    return min(MAX_PATH_COLUMN, max((len(text) for text in shown), default=0))


def capability_values(capabilities: Iterable[Capability]) -> list[str]:
    chosen = set(capabilities)
    return [c.value for c in Capability if c in chosen]


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def absolute(root: str, path: str) -> str:
    return path if posixpath.isabs(path) else posixpath.join(root, path)


def _tilde(path: str, home: str) -> str:
    if home and (path == home or path.startswith(home + "/")):
        return "~" + path[len(home) :]
    return path
