"""Unit tests for the status view in `_project_render_status.py`: golden text and JSON from values built in
memory.
"""

from __future__ import annotations

import json

import pytest
from _exit_contract import (
    EXIT_ACTIONABLE,
    EXIT_ENVIRONMENT,
    EXIT_OK,
    EXIT_REFUSED,
    EXIT_USAGE,
)
from _project_plan import PLUGIN_UPDATE
from _project_render import (
    ClonePiece,
    PieceStatus,
    Verdict,
    outcome_of,
)
from _project_render_status import render_status, status_json
from _project_render_testkit import (
    CI_FILE,
    COMMIT_GATE,
    EDITORCONFIG,
    PRINCIPLES,
    PROCESS_BLOCK,
    TOOL,
    a_current_report,
    report,
    status_row,
    surface,
)
from _project_surface import (
    Absent,
    Decision,
    Foreign,
    Modified,
    Ok,
    Stale,
    Unchecked,
)

# --- status text ---------------------------------------------------------------------------


def test_status_names_every_kind_of_work_in_its_group_and_ends_with_verdict_and_fix():
    behind = report(
        status_row(PRINCIPLES, Absent()),
        status_row(COMMIT_GATE, Absent()),
        status_row(PROCESS_BLOCK, Stale(), "0.68.0"),
        status_row(CI_FILE, Modified(Decision.PENDING)),
        status_row(EDITORCONFIG, Foreign("not Praxion's")),
        status_row(surface("ok", "x.md"), Ok()),
        recorded="0.66.0",
    )

    assert render_status(behind, TOOL) == (
        "my-app — full · in-repo\n"
        "\n"
        "  Project        ~/my-app  (origin github.com/acme/my-app)\n"
        "  Checkout       ~/my-app  (main checkout)\n"
        "  Capabilities   core, arch\n"
        "  Contract       0.66.0 here · 0.70.0 current  (plugin 0.72.0, marketplace)\n"
        "  This clone     commit gate ok\n"
        "\n"
        "  Missing        .ai-state/principles.yaml          core\n"
        "                 .git/hooks/pre-commit              core · local\n"
        '  Out of date    CLAUDE.md "Praxion Process" block  core · changed in 0.68.0\n'
        "  Changed by you .github/workflows/ci-autofix.yml   "
        "ci · Praxion's changed too — decide\n"
        "  Not Praxion's  .editorconfig                      "
        "quality · yours, in Praxion's way — move it aside, then apply\n"
        "  Current        1 surface\n"
        "\n"
        "Behind: 2 missing, 1 out of date, 1 held by your own file, 1 decision pending.\n"
        "Fix: praxion-project upgrade   (in a session: /praxion:upgrade-project)\n"
    )


def test_a_report_with_every_surface_current_says_current_and_prints_no_fix():
    text = render_status(a_current_report(), TOOL)

    assert text.endswith("  Current        3 surfaces\n\nCurrent.\n")


def test_kept_surfaces_count_toward_current_and_are_named_in_the_verdict():
    kept = report(
        status_row(CI_FILE, Modified(Decision.KEPT)),
        status_row(surface("ok", "x.md"), Ok()),
    )

    assert report_verdict_line(render_status(kept, TOOL)) == (
        "Current. (1 surface you changed is kept.)"
    )
    assert kept.exit_status == EXIT_OK


def report_verdict_line(text: str) -> str:
    return text.rstrip("\n").splitlines()[-1]


def test_a_project_praxion_has_not_set_up_says_so_and_names_both_onboarding_entries():
    unmanaged = report(answers=None, recorded=None, clone=None)

    assert render_status(unmanaged, TOOL) == (
        "my-app — not set up\n"
        "\n"
        "Not set up: Praxion has not been applied here.\n"
        "Fix: praxion-project apply   (in a session: /praxion:onboard-project)\n"
    )
    assert unmanaged.exit_status == EXIT_ACTIONABLE


@pytest.mark.parametrize(
    "state",
    [Absent(), Stale(), Modified(Decision.PENDING), Unchecked("could not read: permission denied")],
)
def test_no_surface_that_needs_a_person_ever_reads_current_or_up_to_date(state):
    needing_attention = report(status_row(PRINCIPLES, state), status_row(CI_FILE, Ok()))
    text = render_status(needing_attention, TOOL).lower()

    assert needing_attention.verdict is not Verdict.CURRENT
    assert needing_attention.exit_status == EXIT_ACTIONABLE
    assert "up to date" not in text
    assert "fully onboarded" not in text
    assert not text.rstrip("\n").endswith("current.")


def test_an_unchecked_surface_is_listed_with_its_reason_and_blocks_current():
    unchecked = report(
        status_row(COMMIT_GATE, Unchecked("could not read: permission denied")),
        status_row(surface("ok", "x.md"), Ok()),
    )

    text = render_status(unchecked, TOOL)

    assert (
        "  Not checked    .git/hooks/pre-commit  core · local · could not read: permission denied"
        in text
    )
    assert (
        "Not checked: 1 surface could not be inspected (could not read: permission denied).\n"
        in text
    )
    assert text.endswith("Fix: resolve the reason above, then: praxion-project status\n")


def test_missing_local_machinery_alone_is_local_missing_and_says_which_pieces():
    local = report(
        status_row(COMMIT_GATE, Absent()),
        clone=(
            ClonePiece("commit gate", PieceStatus.MISSING),
            ClonePiece("merge driver", PieceStatus.OK),
        ),
    )

    text = render_status(local, TOOL)

    assert local.verdict is Verdict.LOCAL_MISSING
    assert "This clone is missing Praxion's commit gate.\n" in text
    assert text.endswith("(changes no committed file; in a session: /praxion:onboard-project)\n")


def test_a_project_set_up_by_a_newer_plugin_is_ahead_and_names_the_plugin_update():
    ahead = report(status_row(PRINCIPLES, Absent()), recorded="0.71.0")

    text = render_status(ahead, TOOL)

    assert ahead.problems[0] is Verdict.AHEAD
    assert f"Fix: {PLUGIN_UPDATE}\n" in text
    assert "Ahead: this project's setup is contract 0.71.0; the installed plugin is older" in text


def test_committed_only_status_says_the_clone_was_not_checked():
    text = render_status(report(status_row(PRINCIPLES, Ok()), clone=None), TOOL)

    assert "  This clone     not checked (--committed-only)\n" in text


def test_a_project_with_no_recorded_contract_is_behind_and_says_not_recorded():
    legacy = report(status_row(PRINCIPLES, Absent()), recorded=None)

    text = render_status(legacy, TOOL)

    assert legacy.verdict is Verdict.BEHIND
    assert "not recorded · 0.70.0 current" in text


# --- status JSON ---------------------------------------------------------------------------


def test_status_json_is_one_object_whose_outcome_follows_the_exit_status():
    needing = report(
        status_row(PRINCIPLES, Absent()), status_row(CI_FILE, Modified(Decision.PENDING))
    )

    document = status_json(needing, TOOL)

    assert json.loads(json.dumps(document)) == document
    assert document["outcome"] == "actionable"
    assert document["verdict"] == "incomplete"
    assert document["problems"] == ["incomplete", "decision-pending"]
    assert document["tool"]["version"] == "0.72.0"
    assert document["answers"] == {
        "mode": "full",
        "capabilities": ["core", "arch"],
        "placement": "in-repo",
    }
    assert document["counts"] == {"absent": 1, "modified": 1}
    assert document["surfaces"][0] == {
        "id": "principles",
        "path": "/home/me/my-app/.ai-state/principles.yaml",
        "label": "",
        "capability": "core",
        "scope": "committed",
        "class": "machinery",
        "state": "absent",
        "changed_in": "0.68.0",
    }
    assert document["surfaces"][1]["decision"] == "pending"
    assert document["next"] == ["praxion-project apply"]


def test_status_json_of_a_current_project_is_ok_and_has_nothing_next():
    document = status_json(a_current_report(), TOOL)

    assert (document["outcome"], document["verdict"], document["next"]) == ("ok", "current", [])


HELD = Foreign("Praxion has no record of writing it", Decision.PENDING)


def test_a_place_held_by_the_persons_own_file_is_never_current_until_a_keep_is_recorded():
    held = report(status_row(EDITORCONFIG, HELD))

    text = render_status(held, TOOL)

    assert (held.verdict, held.exit_status) == (Verdict.DECISION_PENDING, EXIT_ACTIONABLE)
    assert ".editorconfig" in text
    assert "Decision pending: you have your own file at 1 place Praxion writes to." in text
    assert "praxion-project plan --diff editorconfig" in text


def test_a_place_held_by_a_file_praxion_cannot_move_is_never_current_and_names_the_step():
    held = report(status_row(EDITORCONFIG, Foreign("a directory")))

    text = render_status(held, TOOL)

    assert (held.verdict, held.exit_status) == (Verdict.INCOMPLETE, EXIT_ACTIONABLE)
    assert "quality · yours, in Praxion's way — move it aside, then apply" in text
    assert "Incomplete: 1 held by your own file." in text


def test_a_place_held_by_a_hook_apply_chains_names_apply_as_the_step():
    chained = Foreign("a hook Praxion did not install", chainable=True)
    held = report(status_row(COMMIT_GATE, chained))

    text = render_status(held, TOOL)

    assert (held.verdict, held.exit_status) == (Verdict.LOCAL_MISSING, EXIT_ACTIONABLE)
    assert "core · local · yours; apply chains it behind Praxion's" in text
    assert "Fix: praxion-project apply --local-only" in text


def test_a_held_place_with_a_recorded_keep_leaves_the_project_current():
    kept = Foreign("Praxion has no record of writing it", Decision.KEPT)

    assert report(status_row(EDITORCONFIG, kept)).verdict is Verdict.CURRENT


def test_a_held_place_counts_toward_behind_when_the_recorded_contract_is_older():
    behind = report(status_row(EDITORCONFIG, Foreign("a directory")), recorded="0.66.0")

    assert behind.verdict is Verdict.BEHIND


def test_status_json_omits_answers_for_a_project_that_is_not_set_up():
    document = status_json(report(answers=None, recorded=None), TOOL)

    assert "answers" not in document
    assert document["verdict"] == "not-set-up"


def test_outcome_words_mirror_the_five_exit_statuses():
    statuses = (EXIT_OK, EXIT_ACTIONABLE, EXIT_USAGE, EXIT_REFUSED, EXIT_ENVIRONMENT)

    assert [outcome_of(status) for status in statuses] == [
        "ok",
        "actionable",
        "usage",
        "refused",
        "environment",
    ]
