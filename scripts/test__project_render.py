"""Unit tests for `_project_render.py` and the refusals printed beside it: the refusal text, the
error JSON and the first-steps card, from values built in memory.
"""

from __future__ import annotations

import pytest
from _exit_contract import (
    EXIT_ACTIONABLE,
    EXIT_ENVIRONMENT,
    EXIT_REFUSED,
    EXIT_USAGE,
)
from _project_messages import Problem, error_json, render_refusal
from _project_plan import PlanRefused
from _project_render import (
    first_steps,
)
from _project_render_testkit import (
    TOOL,
)

# --- refusals ------------------------------------------------------------------------------


def test_a_refusal_prints_what_why_the_items_the_fix_and_that_nothing_changed():
    refusal = Problem(
        "dirty-files",
        EXIT_REFUSED,
        "2 file(s) it would change have uncommitted changes.",
        "Praxion's changes would mix with yours in the same diff.",
        paths=("CLAUDE.md", ".gitignore"),
        fixes=(
            "commit or stash them, then: praxion-project apply",
            "praxion-project apply --allow-dirty",
        ),
    )

    assert render_refusal(refusal, "apply") == (
        "Refusing to apply: 2 file(s) it would change have uncommitted changes.\n"
        "Praxion's changes would mix with yours in the same diff.\n"
        "  CLAUDE.md\n"
        "  .gitignore\n"
        "Fix: commit or stash them, then: praxion-project apply\n"
        "Or:  praxion-project apply --allow-dirty\n"
        "Nothing was changed.\n"
    )


def test_a_refusal_lists_at_most_ten_paths_and_counts_the_rest():
    many = Problem("dirty-files", EXIT_REFUSED, "c.", paths=tuple(f"f{n}" for n in range(13)))

    lines = render_refusal(many, "apply").splitlines()

    assert lines[1:11] == [f"  f{n}" for n in range(10)]
    assert lines[11] == "  …and 3 more"


def test_usage_and_environment_problems_take_their_own_first_line():
    usage = Problem("illegal-combination", EXIT_USAGE, "--local-only cannot be used with --mode.")
    environment = Problem(
        "not-a-repo", EXIT_ENVIRONMENT, "/x is not inside a git repository.", fixes=("git init",)
    )

    assert render_refusal(usage, "apply") == (
        "Usage error: --local-only cannot be used with --mode.\nNothing was changed.\n"
    )
    assert render_refusal(environment, "status here") == (
        "Cannot status here: /x is not inside a git repository.\nFix: git init\n"
    )


def test_a_plan_refusal_becomes_a_problem_whose_first_fix_is_the_fix():
    refused = PlanRefused(
        "not-set-up",
        "Praxion is not set up in /r.",
        "Nothing to bring current.",
        "praxion-project apply",
    )

    problem = Problem.of(refused)

    assert (problem.code, problem.status, problem.fixes) == (
        "not-set-up",
        EXIT_REFUSED,
        ("praxion-project apply",),
    )


def test_a_problem_that_is_not_exit_two_three_or_four_cannot_be_built():
    with pytest.raises(ValueError, match="2, 3 or 4"):
        Problem("x", EXIT_ACTIONABLE, "cause")


def test_error_json_maps_the_exit_status_and_makes_paths_absolute():
    refusal = Problem(
        "dirty-files",
        EXIT_REFUSED,
        "1 file(s) have uncommitted changes.",
        "Mixed diffs.",
        paths=("CLAUDE.md",),
        fixes=("commit them", "apply --allow-dirty"),
    )

    document = error_json(refusal, "apply", TOOL, "/home/me/my-app")

    assert document["outcome"] == "refused"
    assert document["verb"] == "apply"
    assert document["error"] == {
        "code": "dirty-files",
        "message": "Refusing to apply: 1 file(s) have uncommitted changes.",
        "why": "Mixed diffs.",
        "paths": ["/home/me/my-app/CLAUDE.md"],
        "fix": ["commit them"],
        "alternatives": ["apply --allow-dirty"],
    }


# --- the first-steps card ------------------------------------------------------------------


def test_the_first_steps_card_is_one_to_ten_lines_and_starts_a_session_by_hand():
    card = first_steps("new-app")

    assert card == (
        "Next\n"
        "  cd new-app && claude\n"
        "  Ask for the first thing to build; Praxion sizes the process and picks the agents.\n"
        "  Commit the setup when you are ready: /praxion:co\n"
        "  Check it any time: praxion-project status\n"
    )
    assert 1 <= len(card.splitlines()) <= 10
