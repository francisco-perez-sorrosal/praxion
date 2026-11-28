"""Unit tests for the plan view in `_project_render_plan.py`: golden text and JSON from values built in
memory.
"""

from __future__ import annotations

from _exit_contract import (
    EXIT_ACTIONABLE,
    EXIT_OK,
)
from _project_plan import ActionVerb
from _project_render import (
    Style,
)
from _project_render_plan import (
    NewCapability,
    PlanRow,
    plan_json,
    plan_listing,
    render_plan,
)
from _project_render_status import render_status
from _project_render_testkit import (
    CI_FILE,
    COMMIT_GATE,
    EDITORCONFIG,
    PRINCIPLES,
    PROCESS_BLOCK,
    TOOL,
    plan_report,
    report,
    status_row,
    surface,
)
from _project_surface import (
    Absent,
    Capability,
)

# --- plan text and JSON --------------------------------------------------------------------


def test_plan_lists_each_group_with_its_count_and_ends_with_the_command_to_run():
    plan = plan_report(
        PlanRow(PRINCIPLES, ActionVerb.ADD),
        PlanRow(COMMIT_GATE, ActionVerb.ADD),
        PlanRow(PROCESS_BLOCK, ActionVerb.UPDATE),
        PlanRow(CI_FILE, ActionVerb.KEEP),
        PlanRow(EDITORCONFIG, ActionVerb.UNTOUCHED),
        run_next="upgrade",
    )

    assert render_plan(plan) == (
        "my-app — full · in-repo · contract 0.66.0 → 0.70.0\n"
        "\n"
        "Add (2)\n"
        "  .ai-state/principles.yaml          not there yet\n"
        "  .git/hooks/pre-commit              not there yet · local\n"
        "Update (1)\n"
        '  CLAUDE.md "Praxion Process" block  replaced with the 0.70.0 text\n'
        "You changed it — kept (1)\n"
        "  .github/workflows/ci-autofix.yml   yours; Praxion's differs — see: "
        "praxion-project plan --diff .github/workflows/ci-autofix.yml\n"
        "Not Praxion's — untouched (1)\n"
        "  .editorconfig                      yours; Praxion's baseline is not installed "
        "over it\n"
        "Up to date: 21 surfaces.\n"
        "\n"
        "2 to add · 1 to update · nothing is committed or staged.\n"
        "Run: praxion-project upgrade\n"
    )
    assert plan.exit_status == EXIT_ACTIONABLE


def test_a_record_no_commit_holds_is_listed_as_deleted_under_its_own_heading_not_as_archived():
    record = surface("record", ".ai-state")
    plan = plan_report(PlanRow(record, ActionVerb.ARCHIVE, in_git=False), run_next="remove")

    listing = render_plan(plan)

    assert "Delete — not in git history (1)\n" in listing
    assert "Archive to git history" not in listing
    assert "no commit holds it, so nothing brings it back" in listing
    assert "1 to delete" in listing


def test_an_empty_plan_says_up_to_date_with_the_contract_and_exits_zero():
    plan = plan_report(ok_count=0, recorded="0.70.0")

    assert render_plan(plan) == (
        "my-app — full · in-repo · contract 0.70.0\n"
        "\n"
        "Up to date: nothing to change (contract 0.70.0).\n"
    )
    assert plan.exit_status == EXIT_OK


def test_a_plan_with_only_a_pending_decision_never_claims_nothing_is_left():
    plan = plan_report(PlanRow(CI_FILE, ActionVerb.KEEP), ok_count=0)

    text = render_plan(plan)

    assert "Up to date: nothing to change" not in text
    assert text.endswith(
        "Nothing to change; 1 decision pending: "
        "praxion-project plan --diff .github/workflows/ci-autofix.yml, then --take or --keep\n"
    )


def test_a_plan_whose_only_row_is_a_held_place_names_it_and_never_claims_up_to_date():
    plan = plan_report(PlanRow(EDITORCONFIG, ActionVerb.UNTOUCHED), ok_count=0, recorded="0.70.0")

    text = render_plan(plan)

    assert "Up to date" not in text
    assert text.endswith(
        "Nothing to change; 1 place held by your own file: .editorconfig — "
        "move it aside, then: praxion-project apply\n"
    )
    assert plan.exit_status == EXIT_OK


def test_a_plan_with_a_decision_and_a_held_place_says_both_on_one_line():
    plan = plan_report(
        PlanRow(CI_FILE, ActionVerb.KEEP),
        PlanRow(EDITORCONFIG, ActionVerb.UNTOUCHED),
        ok_count=0,
        recorded="0.70.0",
    )

    assert render_plan(plan).endswith(
        "Nothing to change; 1 decision pending: "
        "praxion-project plan --diff .github/workflows/ci-autofix.yml, then --take or --keep; "
        "1 place held by your own file: .editorconfig — move it aside, "
        "then: praxion-project apply\n"
    )


def test_a_kept_surface_with_nothing_new_from_praxion_is_listed_and_is_no_decision():
    plan = plan_report(PlanRow(CI_FILE, ActionVerb.KEEP, settled=True), ok_count=0)

    text = render_plan(plan)

    assert "You changed it — kept (1)\n" in text
    assert "yours; Praxion's text has not changed since" in text
    assert plan.decisions == ()
    assert text.endswith("Up to date: nothing to change (contract 0.70.0).\n")


def test_the_listing_of_a_real_run_is_the_header_and_groups_of_the_plan_without_its_trailer():
    plan = plan_report(PlanRow(PRINCIPLES, ActionVerb.ADD), run_next="upgrade")

    listing = plan_listing(plan, Style())

    assert render_plan(plan).startswith("\n\n".join("\n".join(block) for block in listing))
    assert "Run: " not in "".join("".join(block) for block in listing)


def test_plan_json_names_the_capabilities_the_project_could_add_and_omits_none():
    offered = NewCapability("aac", "0.68.0", "Architecture-as-Code: fitness tests, diagrams")

    with_new = plan_json(plan_report(new_capabilities=(offered,)), TOOL)
    without = plan_json(plan_report(), TOOL)

    assert with_new["new_capabilities"] == [
        {"id": "aac", "since": "0.68.0", "summary": "Architecture-as-Code: fitness tests, diagrams"}
    ]
    assert "new_capabilities" not in without


def test_a_new_setup_and_a_capability_change_show_in_the_plan_header():
    new = plan_report(
        PlanRow(PRINCIPLES, ActionVerb.ADD),
        recorded=None,
        new_setup=True,
        added=(Capability.AAC,),
        removed=(Capability.OBSIDIAN,),
        ok_count=0,
    )
    unrecorded = plan_report(PlanRow(PRINCIPLES, ActionVerb.ADD), recorded=None, ok_count=0)

    assert render_plan(new).splitlines()[0] == (
        "my-app — new setup: full · in-repo · contract 0.70.0 · capabilities +aac -obsidian"
    )
    assert render_plan(unrecorded).splitlines()[0] == (
        "my-app — full · in-repo · contract not recorded → 0.70.0"
    )


def test_plan_json_carries_the_digest_actions_counts_and_the_run_command():
    plan = plan_report(PlanRow(PRINCIPLES, ActionVerb.ADD), PlanRow(COMMIT_GATE, ActionVerb.ADD))

    document = plan_json(plan, TOOL)

    assert document["verb"] == "plan"
    assert document["outcome"] == "actionable"
    assert document["dry_run"] is True
    assert document["digest"] == "sha256:" + "ab" * 32
    assert document["counts"] == {"add": 2, "ok": 21}
    assert document["next"] == ["praxion-project apply"]
    assert document["actions"][1] == {
        "action": "add",
        "surface": "hook:pre-commit",
        "path": "/home/me/my-app/.git/hooks/pre-commit",
        "label": "",
        "scope": "local",
        "class": "machinery",
        "detail": "not there yet · local",
    }


def test_the_commands_a_report_prints_carry_the_tool_prefix_it_was_given():
    prefixed = "praxion-project -C /elsewhere"
    plan = plan_report(PlanRow(PRINCIPLES, ActionVerb.ADD), tool=prefixed)
    status = report(status_row(PRINCIPLES, Absent()), tool=prefixed)

    assert f"Run: {prefixed} apply\n" in render_plan(plan)
    assert f"Fix: {prefixed} apply" in render_status(status, TOOL)
