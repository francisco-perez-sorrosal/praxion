"""Unit tests for `_project_render.py`: golden text and JSON from values built in memory. The
renderer reads no file and runs no git, so nothing here touches the world.
"""

from __future__ import annotations

import json
import re

import pytest
from _exit_contract import (
    EXIT_ACTIONABLE,
    EXIT_ENVIRONMENT,
    EXIT_OK,
    EXIT_REFUSED,
    EXIT_USAGE,
)
from _project_answers import Answers
from _project_messages import Problem, error_json, render_refusal
from _project_plan import PLUGIN_UPDATE, ActionVerb, PlanRefused
from _project_render import (
    AnswersSource,
    ClonePiece,
    Committed,
    Detected,
    ExternalRow,
    HooksInfo,
    HooksTarget,
    Location,
    PieceStatus,
    ProjectInfo,
    ProjectKind,
    RecordInfo,
    RecordState,
    StatusReport,
    StatusRow,
    Style,
    SurfaceRow,
    ToolInfo,
    Verdict,
    first_steps,
    outcome_of,
    render_status,
    status_json,
    terminal_columns,
    use_color,
)
from _project_render_plan import (
    NewCapability,
    NotInstalledRow,
    PlanReport,
    PlanRow,
    plan_json,
    plan_listing,
    render_plan,
)
from _project_surface import (
    Absent,
    Capability,
    Decision,
    Foreign,
    Klass,
    Mode,
    Modified,
    Ok,
    Placement,
    Scope,
    Stale,
    Unchecked,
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
        "  Not Praxion's  .editorconfig                      quality · yours, left as is\n"
        "  Current        1 surface\n"
        "\n"
        "Behind: 2 missing, 1 out of date, 1 decision pending.\n"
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


def test_a_foreign_place_with_nothing_to_decide_leaves_the_project_current():
    assert report(status_row(EDITORCONFIG, Foreign("a directory"))).verdict is Verdict.CURRENT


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


# --- plan text and JSON --------------------------------------------------------------------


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
    assert "\x1b[33mIncomplete\x1b[0m: 1 missing." in colored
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


# --- Surfaces other installers own ---------------------------------------------------------------

CODEX = ExternalRow(
    "codex", Capability.CODEX, "install.sh codex /work/proj", "install.sh codex /work/proj --check"
)
CLI_PROBE = ExternalRow("obsidian-claude-cli", Capability.OBSIDIAN, "claude")


def test_status_lists_each_external_surface_under_its_capability_with_its_commands():
    text = render_status(report(external=(CODEX, CLI_PROBE)), TOOL)

    assert f"codex     run: {CODEX.installer} · check: {CODEX.check}" in text
    assert "obsidian  run: claude" in text


def test_external_surfaces_never_change_the_status_verdict():
    assert report(external=(CODEX,)).exit_status == report().exit_status


def test_status_and_plan_json_carry_each_external_surface_and_its_check():
    status_document = status_json(report(external=(CLI_PROBE,)), TOOL)
    plan_document = plan_json(plan_report(external=(CODEX,)), TOOL)

    assert status_document["external"] == [
        {"id": CLI_PROBE.id, "capability": "obsidian", "installer": "claude", "check": None}
    ]
    assert plan_document["external"][0]["check"] == CODEX.check


def test_the_plan_lists_external_surfaces_as_yours_to_do():
    text = render_plan(plan_report(external=(CODEX,)))

    assert "Yours to do — outside this repo (1)" in text


CODEX_REMOVAL = ExternalRow(
    "codex",
    Capability.CODEX,
    "install.sh codex /work/proj",
    uninstaller="install.sh codex /work/proj --uninstall",
)


def test_a_removal_plan_lists_each_uninstaller_with_its_command():
    text = render_plan(plan_report(uninstalls=(CODEX_REMOVAL,)))

    assert "Uninstalled by their own installers (1)" in text
    assert f"run: {CODEX_REMOVAL.uninstaller}" in text
    assert "1 to uninstall" in text


def test_a_plan_with_only_an_uninstaller_to_run_is_actionable():
    assert plan_report(uninstalls=(CODEX_REMOVAL,)).exit_status == EXIT_ACTIONABLE
    assert plan_report().exit_status == EXIT_OK


def test_the_plan_document_carries_each_uninstaller_and_leaves_the_external_list_alone():
    document = plan_json(plan_report(uninstalls=(CODEX_REMOVAL,)), TOOL)

    assert document["uninstall"] == [
        {"id": "codex", "capability": "codex", "uninstaller": CODEX_REMOVAL.uninstaller}
    ]
    assert "external" not in document


WITHHELD = NotInstalledRow("quality-editorconfig", Capability.QUALITY, ".editorconfig")


def test_the_plan_names_each_file_left_unshared_and_the_option_that_writes_it():
    text = render_plan(plan_report(not_installed=(WITHHELD,)))

    assert "Not installed — tracked in the project, not shared (1)" in text
    assert "to write it: --share .editorconfig" in text


def test_the_plan_document_lists_the_files_left_unshared():
    document = plan_json(plan_report(not_installed=(WITHHELD,)), TOOL)

    assert document["not_installed"] == [
        {"id": "quality-editorconfig", "capability": "quality", "path": ".editorconfig"}
    ]
