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

Not here yet, each for the step that gathers or acts on what it needs: color, the 12-row
collapse, `$COLUMNS` cutting, the `Done:` trailers and the JSON's `detected`, `plugin`, `local`
and `record` blocks.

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
from _project_plan import PLUGIN_UPDATE, ActionVerb, PlanRefused
from _project_surface import (
    Absent,
    Capability,
    Decision,
    Foreign,
    Klass,
    Modified,
    Ok,
    Scope,
    Stale,
    SurfaceState,
    Unchecked,
    _version_key,
    state_to_wire,
)

SCHEMA = 1
DEFAULT_TOOL = "praxion-project"
INDENT = "  "
SEPARATOR = " · "
FACT_GUTTER = 15
MAX_PATH_COLUMN = 48
MAX_PATHS_SHOWN = 10
NOTHING_CHANGED = "Nothing was changed."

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
    linked_worktree: bool = False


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
        return tuple(
            row
            for row in self.with_state(Modified)
            if isinstance(row.state, Modified) and row.state.decision is Decision.PENDING
        )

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
    Verdict.NOT_SET_UP: lambda r: r.answers is None,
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


def render_status(report: StatusReport, tool: ToolInfo) -> str:
    """The `status` view: header, facts, one group per kind of work, the verdict and its fix."""
    verdict = report.verdict
    blocks: list[list[str]] = [[_status_header(report)]]
    if verdict is not Verdict.NOT_SET_UP:
        blocks.append(_facts(report, tool))
        blocks.append(_state_groups(report))
    blocks.append([_verdict_line(report), *_fix_lines(report)])
    return _join_blocks(blocks)


def _status_header(report: StatusReport) -> str:
    name = report.project.name
    if report.answers is None:
        return f"{name} — not set up"
    return f"{name} — {report.answers.mode.value} · {report.answers.placement.value}"


def _facts(report: StatusReport, tool: ToolInfo) -> list[str]:
    project = report.project
    assert report.answers is not None  # set-up reports only: not-set-up prints no facts
    origin = f"  (origin {project.origin})" if project.origin else ""
    checkout_kind = "linked worktree" if project.linked_worktree else "main checkout"
    facts = (
        ("Project", f"{_tilde(project.root, report.home)}{origin}"),
        ("Checkout", f"{_tilde(project.checkout, report.home)}  ({checkout_kind})"),
        ("Capabilities", ", ".join(_capability_values(report.answers.capabilities))),
        ("Contract", _contract_fact(report, tool)),
        ("This clone", _clone_fact(report.clone)),
    )
    return [f"{INDENT}{label:<{FACT_GUTTER}}{value}" for label, value in facts]


def _contract_fact(report: StatusReport, tool: ToolInfo) -> str:
    if report.recorded is None:
        contract = f"none recorded{SEPARATOR}{report.current} current"
    elif report.recorded == report.current:
        contract = report.current
    else:
        contract = f"{report.recorded} here{SEPARATOR}{report.current} current"
    source = "marketplace" if tool.source == "plugin" else tool.source
    return f"{contract}  (plugin {tool.version}, {source})"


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


def _state_groups(report: StatusReport) -> list[str]:
    width = _path_column(row.surface.shown for row in report.rows if not isinstance(row.state, Ok))
    lines: list[str] = []
    for kind, label in _STATE_GROUPS:
        group = report.with_state(kind)
        for position, row in enumerate(group):
            gutter = label if position == 0 else ""
            lines.append(
                f"{INDENT}{gutter:<{FACT_GUTTER}}{row.surface.shown:<{width}}  "
                f"{_state_detail(row)}".rstrip()
            )
    current = len(report.with_state(Ok))
    if current:
        lines.append(f"{INDENT}{'Current':<{FACT_GUTTER}}{_plural(current, 'surface')}")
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
        return "yours, left as is"
    if isinstance(state, Unchecked):
        return state.reason
    return ""


# --- Verdict and fix lines ------------------------------------------------------------------


def _verdict_line(report: StatusReport) -> str:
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
        count = _plural(len(report.pending), "surface")
        return f"Decision pending: you changed {count} that Praxion has also changed."
    if verdict is Verdict.UNCHECKED:
        unchecked = report.with_state(Unchecked)
        reason = unchecked[0].state.reason  # type: ignore[union-attr]
        count = _plural(len(unchecked), "surface")
        return f"Not checked: {count} could not be inspected ({reason})."
    kept = len(report.kept)
    if not kept:
        return "Current."
    verb = "is" if kept == 1 else "are"
    return f"Current. ({_plural(kept, 'surface')} you changed {verb} kept.)"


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
    document = _envelope(tool, "status", report.exit_status, [command] if command else [])
    document.update(_project_block(report.project, report.answers, report.recorded, report.current))
    document["verdict"] = report.verdict.value
    document["problems"] = [problem.value for problem in report.problems]
    document["counts"] = _state_counts(report.rows)
    document["surfaces"] = [_surface_json(row, report.project.root) for row in report.rows]
    return document


def _surface_json(row: StatusRow, root: str) -> dict[str, Any]:
    surface = row.surface
    return {
        "id": surface.id,
        "path": _absolute(root, surface.path),
        "label": surface.label,
        "capability": surface.capability.value,
        "scope": surface.scope.value,
        "class": surface.klass.value,
        **state_to_wire(row.state),
        "changed_in": row.changed_in,
    }


def _state_counts(rows: Iterable[StatusRow]) -> dict[str, int]:
    return dict(Counter(state_to_wire(row.state)["state"] for row in rows))


# --- Plan -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class PlanRow:
    surface: SurfaceRow
    verb: ActionVerb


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

    def rows_of(self, verb: ActionVerb) -> tuple[PlanRow, ...]:
        return tuple(row for row in self.rows if row.verb is verb)

    @property
    def acting(self) -> tuple[PlanRow, ...]:
        return tuple(row for row in self.rows if row.verb not in _NOT_A_CHANGE)

    @property
    def decisions(self) -> tuple[PlanRow, ...]:
        return self.rows_of(ActionVerb.KEEP)

    @property
    def exit_status(self) -> int:
        return EXIT_ACTIONABLE if self.acting else EXIT_OK


# Rows a plan lists without writing for them: the user's choices and what is left alone.
_NOT_A_CHANGE = frozenset({ActionVerb.KEEP, ActionVerb.UNTOUCHED, ActionVerb.EXTERNAL})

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
    (ActionVerb.KEEP, "You changed it — kept", None),
    (ActionVerb.UNTOUCHED, "Not Praxion's — untouched", None),
    (ActionVerb.EXTERNAL, "Yours to do — outside this repo", None),
)


def render_plan(report: PlanReport) -> str:
    """The `plan` view, which `--dry-run` prints byte for byte."""
    blocks: list[list[str]] = [[_plan_header(report)], _plan_groups(report)]
    blocks.append(_plan_trailer(report))
    return _join_blocks(blocks)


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


def _plan_groups(report: PlanReport) -> list[str]:
    width = _path_column(row.surface.shown for row in report.rows)
    lines: list[str] = []
    for verb, label, _ in _PLAN_GROUPS:
        group = report.rows_of(verb)
        if not group:
            continue
        lines.append(f"{label} ({len(group)})")
        lines.extend(
            f"{INDENT}{row.surface.shown:<{width}}  {_plan_detail(row, report)}".rstrip()
            for row in group
        )
    if report.ok_count:
        lines.append(f"Up to date: {_plural(report.ok_count, 'surface')}.")
    return lines


_PLAN_DETAILS: Mapping[ActionVerb, str] = {
    ActionVerb.ADD: "not there yet",
    ActionVerb.UPDATE: "replaced with the {current} text",
    ActionVerb.CHAIN: "your hook keeps running first; restored by remove",
    ActionVerb.TAKE: "yours is replaced with the {current} text",
    ActionVerb.KEEP: "Praxion's changed too — see: {tool} plan --diff {path}",
    ActionVerb.UNTOUCHED: "yours; Praxion's baseline is not installed over it",
}


def _plan_detail(row: PlanRow, report: PlanReport) -> str:
    template = _PLAN_DETAILS.get(row.verb, "")
    detail = template.format(current=report.current, tool=report.tool, path=row.surface.path)
    if row.surface.scope is Scope.LOCAL:
        return f"{detail}{SEPARATOR}local" if detail else "local"
    return detail


def _plan_trailer(report: PlanReport) -> list[str]:
    run = f"{report.tool} {report.run_next}"
    if report.acting:
        counts = SEPARATOR.join(
            f"{len(report.rows_of(verb))} {phrase}"
            for verb, _, phrase in _PLAN_GROUPS
            if phrase and report.rows_of(verb)
        )
        return [f"{counts}{SEPARATOR}nothing is committed or staged.", f"Run: {run}"]
    if report.decisions:
        count = _plural(len(report.decisions), "decision")
        first = report.decisions[0].surface.path
        return [
            f"Nothing to change; {count} pending: "
            f"{report.tool} plan --diff {first}, then --take or --keep"
        ]
    return [f"Up to date: nothing to change (contract {report.current})."]


def plan_json(report: PlanReport, tool: ToolInfo) -> dict[str, Any]:
    """The single JSON object of `plan --json` (and of a `--dry-run`)."""
    run = f"{report.tool} {report.run_next}"
    document = _envelope(tool, report.verb, report.exit_status, [run] if report.acting else [])
    document.update(_project_block(report.project, report.answers, report.recorded, report.current))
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
    return document


def _action_json(row: PlanRow, report: PlanReport) -> dict[str, Any]:
    surface = row.surface
    return {
        "action": row.verb.value,
        "surface": surface.id,
        "path": _absolute(report.project.root, surface.path),
        "label": surface.label,
        "scope": surface.scope.value,
        "class": surface.klass.value,
        "detail": _plan_detail(row, report),
    }


# --- Refusals and errors --------------------------------------------------------------------


@dataclass(frozen=True)
class Problem:
    """A run that stopped: `status` is its exit code (2 usage, 3 refused, 4 environment), `cause`
    the reason without the verb, `why` its consequence. The first of `fixes` is the fix, each
    later one an alternative. `changes_made` is set only by a write that failed part-way."""

    code: str
    status: int
    cause: str
    why: str = ""
    paths: tuple[str, ...] = ()
    fixes: tuple[str, ...] = ()
    changes_made: int | None = None

    def __post_init__(self) -> None:
        if self.status not in (EXIT_USAGE, EXIT_REFUSED, EXIT_ENVIRONMENT):
            raise ValueError(f"a problem exits 2, 3 or 4, got {self.status}")

    @classmethod
    def of(cls, refused: PlanRefused) -> Problem:
        return cls(
            refused.code, refused.status, refused.cause, refused.why, refused.paths, refused.fixes
        )


_HEADLINES: Mapping[int, str] = {
    EXIT_USAGE: "Usage error: {cause}",
    EXIT_REFUSED: "Refusing to {verb}: {cause}",
    EXIT_ENVIRONMENT: "Cannot {verb}: {cause}",
}


def _headline(problem: Problem, verb: str) -> str:
    return _HEADLINES[problem.status].format(verb=verb, cause=problem.cause)


def render_refusal(problem: Problem, verb: str) -> str:
    """The three-part message of a stopped run: what, why, and the command to run. `verb` is
    spliced as given, so the caller words `status here` where the grammar needs it."""
    lines = [_headline(problem, verb)]
    if problem.why:
        lines.append(problem.why)
    shown = problem.paths[:MAX_PATHS_SHOWN]
    lines.extend(f"{INDENT}{path}" for path in shown)
    if len(problem.paths) > len(shown):
        lines.append(f"{INDENT}…and {len(problem.paths) - len(shown)} more")
    if problem.fixes:
        lines.append(f"Fix: {problem.fixes[0]}")
        lines.extend(f"Or:  {alternative}" for alternative in problem.fixes[1:])
    if problem.status != EXIT_ENVIRONMENT:
        lines.append(NOTHING_CHANGED)
    return "\n".join(lines) + "\n"


def error_json(problem: Problem, verb: str, tool: ToolInfo, root: str) -> dict[str, Any]:
    """The single JSON object of a run that stopped; every path in it is absolute."""
    document = _envelope(tool, verb, problem.status, [])
    error: dict[str, Any] = {
        "code": problem.code,
        "message": _headline(problem, verb),
        "why": problem.why,
        "paths": [_absolute(root, path) for path in problem.paths],
        "fix": list(problem.fixes[:1]),
        "alternatives": list(problem.fixes[1:]),
    }
    if problem.changes_made is not None:
        error["changes_made"] = problem.changes_made
    document["error"] = error
    return document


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


def _envelope(
    tool: ToolInfo, verb: str, exit_status: int, next_commands: list[str]
) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "tool": asdict(tool),
        "verb": verb,
        "outcome": outcome_of(exit_status),
        "next": next_commands,
    }


def _project_block(
    project: ProjectInfo, answers: Answers | None, recorded: str | None, current: str
) -> dict[str, Any]:
    block: dict[str, Any] = {
        "project": {
            "root": project.root,
            "checkout": project.checkout,
            "name": project.name,
            "kind": project.kind.value,
            "origin": project.origin,
            "registered": project.registered,
        },
        "contract": {"recorded": recorded, "current": current},
    }
    if answers is not None:
        block["answers"] = {
            "mode": answers.mode.value,
            "capabilities": _capability_values(answers.capabilities),
            "placement": answers.placement.value,
        }
    return block


def _join_blocks(blocks: Sequence[Sequence[str]]) -> str:
    return "\n\n".join("\n".join(block) for block in blocks if block) + "\n"


def _path_column(shown: Iterable[str]) -> int:
    return min(MAX_PATH_COLUMN, max((len(text) for text in shown), default=0))


def _capability_values(capabilities: Iterable[Capability]) -> list[str]:
    chosen = set(capabilities)
    return [c.value for c in Capability if c in chosen]


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _absolute(root: str, path: str) -> str:
    return path if posixpath.isabs(path) else posixpath.join(root, path)


def _tilde(path: str, home: str) -> str:
    if home and (path == home or path.startswith(home + "/")):
        return "~" + path[len(home) :]
    return path
