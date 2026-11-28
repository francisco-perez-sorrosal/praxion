"""Shared builders for the unit tests of the `praxion-project` renderers.

Surface rows, status rows and reports built from values, so no rendering test reads the world.
Not a test module: the status, plan, refusal, dressing and external-surface tests import it.
"""

from __future__ import annotations

from _project_answers import Answers
from _project_render import (
    ClonePiece,
    PieceStatus,
    ProjectInfo,
    ProjectKind,
    StatusReport,
    StatusRow,
    SurfaceRow,
    ToolInfo,
)
from _project_render_plan import (
    PlanReport,
    PlanRow,
)
from _project_surface import (
    Capability,
    Klass,
    Mode,
    Ok,
    Placement,
    Scope,
)

TOOL = ToolInfo("0.72.0", "0.70.0", "/plug/scripts/praxion-project", "plugin")
PROJECT = ProjectInfo(
    root="/home/me/my-app",
    checkout="/home/me/my-app",
    name="my-app",
    kind=ProjectKind.MANAGED,
    origin="github.com/acme/my-app",
    registered=True,
)
ANSWERS = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE, Capability.ARCH}))


def surface(
    surface_id: str,
    path: str,
    *,
    label: str = "",
    capability: Capability = Capability.CORE,
    scope: Scope = Scope.COMMITTED,
) -> SurfaceRow:
    return SurfaceRow(surface_id, path, label, capability, scope, Klass.MACHINERY)


def status_row(row: SurfaceRow, state, changed_in: str = "0.68.0") -> StatusRow:
    return StatusRow(row, state, changed_in)


PRINCIPLES = surface("principles", ".ai-state/principles.yaml")
COMMIT_GATE = surface("hook:pre-commit", ".git/hooks/pre-commit", scope=Scope.LOCAL)
PROCESS_BLOCK = surface("claude-md:process", "CLAUDE.md", label='"Praxion Process" block')
CI_FILE = surface("ci-autofix", ".github/workflows/ci-autofix.yml", capability=Capability.CI)
EDITORCONFIG = surface("editorconfig", ".editorconfig", capability=Capability.QUALITY)
ALL_CLONE_PIECES_OK = (ClonePiece("commit gate", PieceStatus.OK),)


def report(*rows: StatusRow, recorded: str | None = "0.70.0", **overrides) -> StatusReport:
    fields = {
        "project": PROJECT,
        "answers": ANSWERS,
        "recorded": recorded,
        "current": "0.70.0",
        "rows": rows,
        "clone": ALL_CLONE_PIECES_OK,
        "home": "/home/me",
    }
    return StatusReport(**{**fields, **overrides})


def a_current_report(count: int = 3) -> StatusReport:
    rows = tuple(status_row(surface(f"s{n}", f"file{n}.md"), Ok()) for n in range(count))
    return report(*rows)


def plan_report(*rows: PlanRow, **overrides) -> PlanReport:
    fields = {
        "project": PROJECT,
        "answers": ANSWERS,
        "recorded": "0.66.0",
        "current": "0.70.0",
        "rows": rows,
        "ok_count": 21,
        "digest": "sha256:" + "ab" * 32,
    }
    return PlanReport(**{**fields, **overrides})
