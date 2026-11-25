"""`praxion-project status` lists every surface with its state and never gives a false all-clear;
every verb's exit status tells ok, actionable, usage, refused and environment apart."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc

ALL_CLEAR_PHRASES = ("fully onboarded", "up to date")


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


@pytest.fixture
def current_project(sb: lc.Sandbox, tmp_path: Path) -> Path:
    repo = lc.new_repository(sb, tmp_path / "proj-current")
    lc.apply(sb, repo)
    lc.commit_all(sb, repo, "chore: set up Praxion")
    return repo


def test_status_in_an_unmanaged_repository_says_so_and_names_both_onboarding_entries(sb, tmp_path):
    repo = lc.new_repository(sb, tmp_path / "proj-plain")

    result = lc.praxion_project(sb, repo, "status")

    assert result.exit_code == lc.EXIT_ACTIONABLE, str(result)
    assert result.says("onboard-project", "praxion-project apply"), str(result)


def test_status_after_a_setup_reports_every_surface_current_and_exits_zero(sb, current_project):
    result = lc.status(sb, current_project)

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert lc.surfaces(result.report), "status listed no surface at all"
    assert lc.surfaces_not_current(result.report) == []


def test_status_separates_committed_surfaces_from_this_clones_local_machinery(sb, current_project):
    scopes = {s.get("scope") for s in lc.surfaces(lc.status(sb, current_project).report)}

    assert {"committed", "local"} <= scopes, f"surface scopes reported: {scopes}"


def test_a_stamp_claiming_a_commit_hook_that_does_not_exist_is_never_reported_up_to_date(
    sb, current_project
):
    hooks_dir = Path(lc.git(sb, current_project, "rev-parse", "--git-path", "hooks").strip())
    commit_hook = (
        hooks_dir if hooks_dir.is_absolute() else current_project / hooks_dir
    ) / "pre-commit"
    assert commit_hook.exists(), "the setup installed no commit hook to take away"
    commit_hook.unlink()

    result = lc.praxion_project(sb, current_project, "status")

    assert result.exit_code == lc.EXIT_ACTIONABLE, str(result)
    assert "pre-commit" in result.stdout, str(result)
    assert not any(phrase in result.stdout.lower() for phrase in ALL_CLEAR_PHRASES), str(result)


def test_a_deleted_committed_surface_is_named_missing(sb, current_project):
    surface = lc.whole_file_surface(lc.status(sb, current_project).report, current_project)
    surface.unlink()

    result = lc.status(sb, current_project)

    assert result.exit_code == lc.EXIT_ACTIONABLE, str(result)
    named = [
        s for s in lc.surfaces(result.report) if Path(s["path"]).resolve() == surface.resolve()
    ]
    assert [s["state"] for s in named] == ["absent"], f"rows for {surface}: {named}"


def test_text_the_user_writes_into_the_instruction_file_is_never_reported_missing_or_behind(
    sb, current_project
):
    claude_md = current_project / "CLAUDE.md"
    claude_md.write_text(
        "# What this project is for\n\nA service our own words describe.\n\n"
        + claude_md.read_text()
    )
    lc.commit_all(sb, current_project, "docs: describe the project")

    result = lc.status(sb, current_project)

    assert result.exit_code == lc.EXIT_OK, str(result)


def test_an_unknown_option_is_a_usage_error(sb, current_project):
    result = lc.praxion_project(sb, current_project, "status", "--no-such-option")

    assert result.exit_code == lc.EXIT_USAGE, str(result)


def test_a_directory_outside_any_git_repository_is_an_environment_error(sb, tmp_path):
    outside = tmp_path / "not-a-repo"
    (outside / "src").mkdir(parents=True)

    result = lc.praxion_project(sb, outside, "status")

    assert result.exit_code == lc.EXIT_ENVIRONMENT, str(result)


def test_a_safety_refusal_exits_three_and_prints_what_why_and_a_command(sb, tmp_path):
    occupied = tmp_path / "occupied"
    lc.write(occupied, "notes.txt", "already here\n")

    result = lc.praxion_project(sb, tmp_path, "init", str(occupied))

    assert result.exit_code == lc.EXIT_REFUSED, str(result)
    assert "praxion-project" in result.stderr, str(result)
    assert occupied.name in result.stderr, str(result)


@pytest.mark.parametrize(
    "args",
    [("status",), ("status", "--no-such-option"), ("upgrade",)],
    ids=["actionable", "usage", "refused"],
)
def test_every_json_run_prints_one_object_whose_outcome_matches_its_exit(sb, tmp_path, args):
    repo = lc.new_repository(sb, tmp_path / "proj-json")
    outcomes = {0: "ok", 1: "actionable", 2: "usage", 3: "refused", 4: "environment"}

    result = lc.praxion_project(sb, repo, *args, "--json")

    assert result.report.get("outcome") == outcomes.get(result.exit_code), str(result)


def test_status_reports_a_project_ahead_of_the_installed_plugin(sb, current_project):
    ahead = _bring_ahead(sb, current_project)

    result = lc.praxion_project(sb, current_project, "status")

    assert result.exit_code != lc.EXIT_OK, str(result)
    assert result.says("older"), f"status does not say the plugin is older than {ahead}:\n{result}"


def _bring_ahead(sb: lc.Sandbox, repo: Path) -> str:
    """Record in the stamp a contract newer than any the installed plugin knows."""
    current = lc.contract_current(sb, repo)
    stamp = repo / lc.STAMP
    stamp.write_text(stamp.read_text().replace(current, "999.0.0"))
    lc.commit_all(sb, repo, "chore: a teammate's newer setup")
    return "999.0.0"


def test_the_same_project_is_resolved_from_its_root_a_subdirectory_and_a_linked_worktree(
    sb, current_project, tmp_path
):
    (current_project / "src" / "deep").mkdir(parents=True)
    worktree = tmp_path / "proj-current-wt"
    lc.git(sb, current_project, "worktree", "add", "-q", str(worktree), "-b", "side")
    places = [current_project, current_project / "src" / "deep", worktree]

    verdicts = [lc.status(sb, place).report.get("verdict") for place in places]
    roots = {
        os.path.realpath(lc.status(sb, place).report["project"]["root"]) for place in places[:2]
    }

    assert len(set(verdicts)) == 1, (
        f"verdicts by place: {dict(zip(map(str, places), verdicts, strict=False))}"
    )
    assert roots == {os.path.realpath(current_project)}
