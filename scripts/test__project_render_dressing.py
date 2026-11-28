"""Unit tests for how a view is dressed: color, terminal width, verbose and the collapse of a long
group, from values built in memory.
"""

from __future__ import annotations

import re

import pytest
from _exit_contract import (
    EXIT_ACTIONABLE,
)
from _project_plan import ActionVerb
from _project_render import (
    AnswersSource,
    Committed,
    Detected,
    HooksInfo,
    HooksTarget,
    Location,
    ProjectInfo,
    ProjectKind,
    RecordInfo,
    RecordState,
    StatusReport,
    Style,
    Verdict,
    terminal_columns,
    use_color,
)
from _project_render_plan import (
    PlanRow,
    render_plan,
)
from _project_render_status import render_status, status_json
from _project_render_testkit import (
    EDITORCONFIG,
    PRINCIPLES,
    TOOL,
    a_current_report,
    plan_report,
    report,
    status_row,
    surface,
)
from _project_surface import (
    Absent,
    Capability,
    Foreign,
    Ok,
    Scope,
)

# --- dressing: color, width, verbose, collapse ---------------------------------------------

ESCAPE = re.compile(r"\x1b\[[0-9;]*m")


def mixed_report() -> StatusReport:
    return report(
        status_row(PRINCIPLES, Absent()),
        status_row(EDITORCONFIG, Foreign("Praxion has no record of writing it")),
        status_row(surface("ok", "x.md"), Ok()),
    )


def test_color_dresses_only_the_group_labels_and_the_verdict_word():
    colored = render_status(mixed_report(), TOOL, Style(color=True))

    assert "\x1b[1mMissing\x1b[0m" in colored
    assert "\x1b[33mIncomplete\x1b[0m: 1 missing, 1 held by your own file." in colored
    assert ESCAPE.sub("", colored) == render_status(mixed_report(), TOOL)


def test_a_current_project_is_green():
    colored = render_status(a_current_report(), TOOL, Style(color=True))

    assert "\x1b[32mCurrent\x1b[0m." in colored


def test_a_narrow_terminal_cuts_the_detail_and_never_the_path():
    narrow = render_status(mixed_report(), TOOL, Style(columns=40))

    row = next(line for line in narrow.splitlines() if ".ai-state/principles.yaml" in line)
    assert row.endswith(".ai-state/principles.yaml  …")


def test_verbose_lists_current_surfaces_and_the_evidence_for_a_foreign_one():
    verbose = render_status(mixed_report(), TOOL, Style(verbose=True))

    assert "  Current        x.md  " in verbose
    assert "Evidence: Praxion has no record of writing it" in verbose


def test_a_project_a_newer_plugin_set_up_is_reported_ahead_and_not_as_unset():
    ahead = report(answers=None, recorded="999.0.0", clone=None)

    text = render_status(ahead, TOOL)

    assert ahead.verdict is Verdict.AHEAD
    assert ahead.exit_status == EXIT_ACTIONABLE
    assert text.startswith("my-app — set up by a newer Praxion\n")
    assert "Ahead: this project's setup is contract 999.0.0" in text


def many_rows(count: int) -> tuple[PlanRow, ...]:
    return tuple(
        PlanRow(surface(f"f{n}", f".ai-state/f{n}.md"), ActionVerb.ADD) for n in range(count)
    )


def test_a_group_of_thirteen_rows_collapses_to_one_line_per_capability():
    rows = (
        *many_rows(12),
        PlanRow(surface("lone", "docs/a.md", capability=Capability.ARCH), ActionVerb.ADD),
    )

    text = render_plan(plan_report(*rows))

    assert "Add (13)\n  core  12 files under .ai-state/\n  arch  docs/a.md\n" in text


def test_a_group_of_twelve_rows_and_a_verbose_run_list_every_row():
    twelve = render_plan(plan_report(*many_rows(12)))
    expanded = render_plan(plan_report(*many_rows(13)), Style(verbose=True))

    assert twelve.count(".ai-state/f") == 12
    assert expanded.count(".ai-state/f") == 13


def test_a_collapsed_group_counts_this_clones_pieces_together():
    pieces = tuple(
        PlanRow(surface(f"h{n}", f".git/hooks/h{n}", scope=Scope.LOCAL), ActionVerb.ADD)
        for n in range(13)
    )

    assert "  core  13 local pieces\n" in render_plan(plan_report(*pieces))


def test_status_json_carries_what_the_repository_shows_and_where_the_plugin_lives():
    detected = Detected(Location.LINKED_WORKTREE, Committed.PARTIAL, foreign=("husky",))
    project = ProjectInfo(
        "/home/me/my-app",
        "/home/me/wt",
        "my-app",
        ProjectKind.MANAGED,
        detected=detected,
        record=RecordInfo(RecordState.ARCHIVED, "abc123"),
        hooks=HooksInfo(
            "/dev/praxion/scripts/git-finalize-hook.sh", HooksTarget.DEVELOPMENT_CHECKOUT
        ),
        answers_source=AnswersSource.STAMP,
    )

    document = status_json(report(project=project), TOOL)

    assert document["detected"] == {
        "location": "linked-worktree",
        "committed": "partial",
        "local": "not-checked",
        "placement": "none",
        "foreign": ["husky"],
    }
    assert document["plugin"] == {"version": "0.72.0", "root": "/plug", "source": "marketplace"}
    assert document["local"]["hooks_target_kind"] == "development-checkout"
    assert document["record"] == {"state": "archived", "restore_from": "abc123"}
    assert document["answers_source"] == "stamp"


@pytest.mark.parametrize(
    ("terminal", "environ", "expected"),
    [
        (True, {}, True),
        (False, {}, False),
        (True, {"NO_COLOR": "1"}, False),
        (True, {"TERM": "dumb"}, False),
    ],
)
def test_color_needs_a_terminal_that_wants_it(terminal, environ, expected):
    assert use_color(terminal, environ) is expected


@pytest.mark.parametrize(
    ("environ", "expected"),
    [({"COLUMNS": "80"}, 80), ({}, None), ({"COLUMNS": "wide"}, None), ({"COLUMNS": "0"}, None)],
)
def test_the_terminal_width_is_the_columns_variable_when_it_is_a_positive_number(environ, expected):
    assert terminal_columns(environ) == expected
