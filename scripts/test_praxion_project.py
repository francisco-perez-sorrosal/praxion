"""The `praxion-project` command line: arguments, exit statuses and the `status`, `plan` and
`apply` verbs, run in-process over throwaway repositories built under `tmp_path`.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest
from _contract_blocks import row_id
from _project_answers import CapabilityPreset
from _project_args import PROFILES
from _project_classify import PresenceOnly, Render
from _project_cli import main
from _project_contract import load_contract
from _project_renders import build_renders
from _project_snapshot import bytes_digest
from _project_surface import (
    Capability,
    CreateIfAbsent,
    GitConfig,
    HookSlot,
    ManagedBlock,
    ManagedHeader,
)

SCRIPTS = Path(__file__).resolve().parent
TOOL = SCRIPTS / "praxion-project"
PLUGIN_ROOT = SCRIPTS.parent


def run(cwd: Path, *argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(argv, tool_path=TOOL, cwd=cwd, environ={"HOME": str(cwd)}, stdout=out, stderr=err)
    return status, out.getvalue(), err.getvalue()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "my-app"
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


@pytest.fixture
def recorded_project(repo: Path) -> Path:
    """A project with a record directory and no stamp: set up before stamps carried answers."""
    (repo / ".ai-state").mkdir()
    return repo


# --- status ---------------------------------------------------------------------------------


def test_status_in_an_unmanaged_repository_exits_one_naming_both_onboarding_entries(repo):
    status, out, _ = run(repo, "status")

    assert status == 1
    assert "my-app — not set up" in out
    assert "praxion-project apply" in out
    assert "/praxion:onboard-project" in out


def test_status_json_of_an_unmanaged_repository_is_one_actionable_object(repo):
    status, out, _ = run(repo, "status", "--json")
    document = json.loads(out)

    assert (status, document["outcome"], document["verdict"]) == (1, "actionable", "not-set-up")
    assert document["project"]["kind"] == "unmanaged"
    assert "answers" not in document
    assert document["answers_source"] == "none"


def test_status_of_a_project_with_a_record_and_no_stamp_lists_what_is_missing(recorded_project):
    status, out, _ = run(recorded_project, "status")

    assert status == 1
    assert "not recorded · " in out
    assert "Missing" in out
    assert ".ai-state/principles.yaml" in out


def test_status_json_names_where_the_command_started_and_where_the_plugin_lives(recorded_project):
    nested = recorded_project / "src" / "deep"
    nested.mkdir(parents=True)

    document = json.loads(run(nested, "status", "--json")[1])

    assert document["detected"]["location"] == "subdirectory"
    assert document["plugin"]["root"] == str(PLUGIN_ROOT)
    assert document["record"] == {"state": "present", "restore_from": None}
    assert document["answers_source"] == "defaults"


def test_status_committed_only_does_not_check_this_clone(recorded_project):
    _, out, _ = run(recorded_project, "status", "--committed-only")

    assert "not checked (--committed-only)" in out


# --- plan -----------------------------------------------------------------------------------


def test_plan_of_an_unmanaged_repository_is_a_new_setup_that_names_the_command_to_run(repo):
    status, out, _ = run(repo, "plan")

    assert status == 1
    assert out.startswith("my-app — new setup: full · in-repo · contract ")
    assert "Add (" in out
    assert "Run: praxion-project apply\n" in out


def test_plan_is_the_same_on_every_run_and_its_json_carries_the_digest(repo):
    first = run(repo, "plan", "--json")[1]
    second = run(repo, "plan", "--json")[1]

    assert first == second
    assert json.loads(first)["digest"]


def test_plan_carries_its_answers_into_the_apply_it_names(repo):
    _, out, _ = run(repo, "plan", "--with", "aac", "--without", "obsidian")

    assert "Run: praxion-project apply --with aac --without obsidian\n" in out


def test_a_printed_command_carries_the_directory_the_run_was_addressed_to(repo, tmp_path):
    _, out, _ = run(tmp_path, "plan", "-C", str(repo))

    assert f"Run: praxion-project -C {repo} apply\n" in out


def test_plan_refuses_a_surface_it_does_not_know_before_reading_anything_else(repo):
    status, _, err = run(repo, "plan", "--take", "no-such-surface")

    assert status == 2
    assert "Usage error: no surface named 'no-such-surface'." in err
    assert err.endswith("Nothing was changed.\n")


# --- apply ----------------------------------------------------------------------------------


def staged(repo: Path) -> str:
    return subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def recorded_capabilities(repo: Path) -> set[str]:
    return set(json.loads(run(repo, "status", "--json")[1])["answers"]["capabilities"])


def test_a_first_apply_names_the_default_answers_records_them_and_stages_nothing(repo):
    status, out, _ = run(repo, "apply")

    assert status == 0
    assert out.startswith("No answers were recorded here, so this repository's defaults are used")
    assert "full · in-repo · capabilities core, observability" in out
    assert "\nDone: " in out
    assert out.endswith("Nothing was committed or staged. Review: git status\n")
    assert staged(repo) == ""
    assert json.loads(run(repo, "status", "--json")[1])["answers_source"] == "stamp"


def test_a_second_apply_says_the_project_is_up_to_date_and_exits_zero(repo):
    run(repo, "apply")

    status, out, _ = run(repo, "apply")

    assert status == 0
    assert "\nUp to date: nothing to change (contract " in out


def test_apply_dry_run_prints_the_bytes_of_plan_and_writes_nothing(repo):
    planned = run(repo, "plan", "--with", "aac")

    previewed = run(repo, "apply", "--dry-run", "--with", "aac")

    assert previewed == planned
    assert not (repo / ".ai-state").exists()


def test_a_dry_run_json_names_the_verb_it_previews_and_its_digest_is_the_plans(repo):
    planned = json.loads(run(repo, "plan", "--json")[1])
    previewed = json.loads(run(repo, "apply", "--dry-run", "--json")[1])

    assert (previewed["verb"], previewed["dry_run"]) == ("apply", True)
    assert previewed["digest"] == planned["digest"]


def test_a_real_run_json_lists_the_actions_it_performed_and_exits_ok(repo):
    digest = json.loads(run(repo, "plan", "--json")[1])["digest"]

    status, out, _ = run(repo, "apply", "--json", "--expect", digest)
    document = json.loads(out)

    assert (status, document["outcome"], document["dry_run"]) == (0, "ok", False)
    assert document["digest"] == digest
    assert {action["action"] for action in document["actions"]} == {"add"}
    assert any(action["surface"] == "stamp" for action in document["actions"])


def test_apply_refuses_a_plan_that_is_not_the_one_approved_and_writes_nothing(repo):
    status, _, err = run(repo, "apply", "--expect", "sha256:" + "0" * 64)

    assert status == 3
    assert "Refusing to apply: the plan is no longer the one that was approved." in err
    assert not (repo / ".ai-state").exists()


@pytest.mark.parametrize(
    ("profile", "expected"),
    [
        ("minimal", {"core"}),
        ("all", {capability.value for capability in Capability}),
    ],
)
def test_a_profile_chooses_the_capabilities_a_first_apply_records(repo, profile, expected):
    run(repo, "apply", "--profile", profile)

    assert recorded_capabilities(repo) == expected


def test_the_standard_profile_is_the_default_so_both_plan_the_same_setup(repo):
    default = json.loads(run(repo, "plan", "--json")[1])
    standard = json.loads(run(repo, "plan", "--profile", "standard", "--json")[1])

    assert standard["digest"] == default["digest"]


def test_with_and_without_adjust_the_profile_beside_them(repo):
    run(repo, "apply", "--profile", "minimal", "--with", "aac,ml")

    assert recorded_capabilities(repo) == {"core", "aac", "ml"}


def test_every_profile_the_parser_accepts_is_a_preset_and_the_other_way_round():
    assert set(PROFILES) == {preset.value for preset in CapabilityPreset}


def test_apply_refuses_to_write_into_a_file_with_uncommitted_changes_until_told_to(repo):
    (repo / ".gitignore").write_text("build/\n")
    subprocess.run(["git", "add", ".gitignore"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "ignore"],
        cwd=repo,
        check=True,
    )
    (repo / ".gitignore").write_text("build/\ndist/\n")

    refused = run(repo, "apply")
    allowed = run(repo, "apply", "--allow-dirty")

    assert refused[0] == 3
    assert "Refusing to apply: 1 file(s) it would change have uncommitted changes." in refused[2]
    assert allowed[0] == 0
    assert "dist/" in (repo / ".gitignore").read_text()


@pytest.mark.parametrize(
    ("verb", "option"),
    [
        ("plan", "--brief"),
        ("apply", "--brief"),
        ("plan", "--restore-record"),
    ],
)
def test_an_option_this_build_does_not_carry_out_is_refused_by_name(repo, verb, option):
    argument = () if option == "--restore-record" else ("x",)

    status, out, err = run(repo, verb, option, *argument)

    assert (status, out) == (4, "")
    assert f"{option} of praxion-project {verb} is not available in this build yet." in err


def test_a_write_that_fails_part_way_says_how_many_changes_were_made_and_how_to_finish(repo):
    (repo / ".claude").write_text("a file where the settings directory has to go\n")

    status, out, err = run(repo, "apply", "--json")
    error = json.loads(out)["error"]

    assert status == 4
    assert "Cannot apply: writing .claude/settings.json failed" in err
    assert "change(s) were made before the failure." in err
    assert "Fix: resolve the cause, then: praxion-project apply" in err
    assert error["code"] == "write-failed"
    assert error["changes_made"] > 0


def test_local_only_apply_of_a_set_up_project_changes_no_committed_file(repo):
    run(repo, "apply")
    (repo / ".git" / "hooks" / "post-merge").unlink()

    status, out, _ = run(repo, "apply", "--local-only")

    assert status == 0
    assert "Done: 1 added. No committed file changed." in out
    assert (repo / ".git" / "hooks" / "post-merge").exists()


# --- arguments and the exit contract --------------------------------------------------------


def test_an_unknown_option_is_a_usage_error_that_prints_the_short_usage(repo):
    status, out, err = run(repo, "status", "--no-such-option")

    assert (status, out) == (2, "")
    assert err.startswith("Usage error: unrecognized arguments: --no-such-option.")
    assert "Run 'praxion-project --help'" in err


def test_a_usage_error_with_json_still_prints_one_object_and_the_human_message(repo):
    status, out, err = run(repo, "--json", "status", "--no-such-option")
    error = json.loads(out)["error"]

    assert status == 2
    assert json.loads(out)["outcome"] == "usage"
    assert error["code"] == "usage"
    assert "Usage error:" in err


def test_a_directory_outside_any_repository_is_an_environment_error_naming_the_fix(tmp_path):
    outside = tmp_path / "plain"
    outside.mkdir()

    status, _, err = run(outside, "status")

    assert status == 4
    assert err.startswith(f"Cannot status here: {outside}")
    assert f"Fix: praxion-project init {outside}" in err
    assert "Nothing was changed" not in err


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (("plan", "--local-only", "--mode", "full"), "--local-only cannot be used with --mode."),
        (("apply", "--local-only", "--with", "aac"), "--local-only cannot be used with --with."),
        (("remove", "--local-only", "--purge"), "--local-only cannot be used with --purge."),
        (("upgrade", "--all", "-C", "x"), "--all cannot be used with -C."),
        (("upgrade", "--all", "--take", "s"), "--all cannot be used with --take."),
        (("list", "-C", "x"), "-C cannot be used with list."),
        (("plan", "--diff", "s", "--with", "aac"), "--diff cannot be used with --with."),
        (("list", "--depth", "3"), "--depth needs --scan."),
        (
            ("list", "--scan", ".", "--depth", "9"),
            "--depth must be a whole number from 1 to 8 (got 9).",
        ),
    ],
)
def test_an_illegal_combination_of_options_is_refused_by_name(repo, argv, message):
    status, _, err = run(repo, *argv)

    assert status == 2
    assert f"Usage error: {message}" in err


def test_upgrade_refuses_an_answer_it_would_have_to_change_and_names_apply(repo):
    status, _, err = run(repo, "upgrade", "--without", "ci")

    assert status == 2
    assert "Usage error: upgrade keeps this project's answers; --without belongs to apply." in err
    assert "Fix: praxion-project apply --without …" in err


def test_a_preview_this_build_does_not_carry_out_says_so_instead_of_pretending(repo):
    status, out, err = run(repo, "init", str(repo / "new-app"), "--dry-run")

    assert (status, out) == (4, "")
    assert (
        "Cannot init: --dry-run of praxion-project init is not available in this build yet." in err
    )


def test_version_and_help_exit_zero_wherever_they_appear(repo):
    version = run(repo, "status", "--version")
    helped = run(repo, "-h")

    assert version[0] == helped[0] == 0
    assert version[1].startswith("praxion-project ")
    assert "contract" in version[1]
    assert helped[1].startswith("praxion-project — set up, upgrade and remove Praxion")


def test_a_project_inside_the_plugin_cache_is_refused(tmp_path):
    cached = tmp_path / "plugins" / "cache" / "praxion"
    cached.mkdir(parents=True)

    status, _, err = run(cached, "status")

    assert status == 3
    assert "is inside the installed plugin cache" in err


# --- renders --------------------------------------------------------------------------------


def test_every_row_judged_against_bytes_has_a_render():
    contract = load_contract(PLUGIN_ROOT)

    renders = build_renders(contract, PLUGIN_ROOT, Path("/clone/.git/hooks"))

    judged = (CreateIfAbsent, ManagedBlock, ManagedHeader, HookSlot, GitConfig)
    missing = [
        s.id for s in contract.surfaces if isinstance(s.policy, judged) and s.id not in renders
    ]
    assert missing == []


def test_a_block_with_per_project_text_is_judged_by_presence_alone():
    renders = build_renders(load_contract(PLUGIN_ROOT), PLUGIN_ROOT, Path("/h"))

    assert isinstance(renders[row_id("testing")], PresenceOnly)
    assert isinstance(renders[row_id("praxion-process")], Render)


def test_the_merge_driver_is_judged_against_this_clones_own_shim_path():
    renders = build_renders(load_contract(PLUGIN_ROOT), PLUGIN_ROOT, Path("/clone/.git/hooks"))

    assert renders["merge-driver"].current.startswith('"/clone/.git/hooks/praxion-run" ')


def test_the_shim_is_judged_against_the_template_bytes_it_ships():
    renders = build_renders(load_contract(PLUGIN_ROOT), PLUGIN_ROOT, Path("/h"))
    template = PLUGIN_ROOT / "claude/project-contract/templates/hooks/praxion-run.sh"

    assert renders["hook-shim"].current == bytes_digest(template.read_bytes())
