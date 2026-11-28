"""Everything `praxion-project` prints: the status and plan views, the refusal, the first-steps
card and the single JSON object of a `--json` run.

The rule that shapes the module: **nothing in here reads the world**. Every function takes
already-computed values (a `StatusReport`, a `PlanReport`, a `Problem`) and returns text or a
JSON-ready dict, so a rendering can never become a second, quietly-disagreeing source of truth
about the project (the discipline `_sidecar_render` applies to `praxion-sidecar`).

A report derives its own verdict and exit status from its rows, and nothing else supplies them,
so no caller can print `Current.` over a surface that is missing, behind, held by someone's
file with no keep recorded, or unchecked: the word is only reachable from a report whose rows allow it. A plan with nothing to write says
`Up to date` only when no decision is waiting on the user either.

How a view is dressed (color, `$COLUMNS` cut, `--verbose`) is a `Style` the caller reads from
the terminal and hands in; the status view is in `_project_render_status` and the plan view in
`_project_render_plan`.

Not here yet, for the step that acts on what it needs: the `Done:` trailers of a real run, the
`remove` row notes and the JSON's `new_capabilities`.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import posixpath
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
from _project_surface import (
    Capability,
    Klass,
    Modified,
    Placement,
    Scope,
    SurfaceState,
    Unchecked,
    _version_key,
    awaits_decision,
    is_unmet,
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

    def unmet(self, scope: Scope | None = None) -> tuple[StatusRow, ...]:
        """The rows with work left for Praxion or the person: not there, behind, or a place held
        by someone's file with no keep recorded."""
        return tuple(
            row
            for row in self.rows
            if is_unmet(row.state) and (scope is None or row.surface.scope is scope)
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
        r.answers is not None and r.recorded_is_older and bool(r.unmet() or r.pending)
    ),
    Verdict.INCOMPLETE: lambda r: r.recorded == r.current and bool(r.unmet(Scope.COMMITTED)),
    Verdict.LOCAL_MISSING: lambda r: bool(r.unmet(Scope.LOCAL)),
    Verdict.DECISION_PENDING: lambda r: bool(r.pending),
    Verdict.UNCHECKED: lambda r: bool(r.with_state(Unchecked)),
}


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
