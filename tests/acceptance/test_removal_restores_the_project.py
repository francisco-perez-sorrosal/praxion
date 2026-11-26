"""`praxion-project remove` takes away every surface Praxion added, restores a hook it replaced,
keeps what is the user's, archives a committed record to git history (refusing an uncommitted
one), stays a reviewable unstaged change, and returns every entry state to where it started."""

from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc

USERS_SETTINGS = {"env": {"TEAM_FLAG": "1"}}
USERS_FILES = {
    "README.md": "# Billing service\n",
    ".gitignore": "node_modules/\n",
    "CLAUDE.md": "# Team notes\n\nKeep the API stable.\n",
    ".claude/settings.json": json.dumps(USERS_SETTINGS) + "\n",
}


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


def _managed(
    sb: lc.Sandbox, path: Path, *, hook_manager: str = "plain"
) -> tuple[Path, lc.RepoState]:
    """A repository with the user's own files and hook, its state, then set up and committed."""
    repo = lc.new_repository(sb, path, USERS_FILES)
    lc.with_hook_manager(sb, repo, hook_manager)
    before = lc.repo_state(sb, repo)
    lc.apply(sb, repo)
    lc.commit_all(sb, repo, "chore: set up Praxion")
    return repo, before


@pytest.fixture
def managed(sb, tmp_path):
    return _managed(sb, tmp_path / "proj-a")


def test_removal_leaves_the_project_with_no_praxion_surface(sb, managed):
    repo, _ = managed

    result = lc.remove(sb, repo)

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert lc.status(sb, repo).report.get("verdict") == "not-set-up"


def test_removal_restores_a_replaced_hook_byte_identical(sb, managed):
    repo, before = managed

    lc.remove(sb, repo)

    assert lc.repo_state(sb, repo).hooks == before.hooks


def test_removal_keeps_the_users_settings_gitignore_lines_and_instruction_text(sb, managed):
    repo, _ = managed

    lc.remove(sb, repo)

    assert json.loads((repo / ".claude" / "settings.json").read_text())["env"] == {"TEAM_FLAG": "1"}
    assert "node_modules/" in (repo / ".gitignore").read_text().splitlines()
    assert "Keep the API stable." in (repo / "CLAUDE.md").read_text()


def test_removal_keeps_a_praxion_file_the_user_edited_and_reports_it(sb, managed):
    repo, _ = managed
    edited = lc.edit_inside_a_praxion_block(repo, "Ours now.")
    lc.commit_all(sb, repo, "chore: customize")

    result = lc.remove(sb, repo)

    assert "Ours now." in edited.read_text().splitlines()
    assert edited.name in result.stdout + result.stderr, str(result)


def test_removal_archives_a_committed_record_and_prints_a_command_that_restores_it(sb, managed):
    repo, _ = managed
    record_before = lc.repo_state(sb, repo).files

    result = lc.remove(sb, repo)
    assert not (repo / ".ai-state").exists(), "the record's working copy was kept"
    restore = _restore_command(result)
    subprocess.run(restore, shell=True, cwd=repo, env=sb.env, check=True, capture_output=True)

    restored = {
        k: v for k, v in lc.repo_state(sb, repo).files.items() if k.startswith(".ai-state/")
    }
    assert restored == {k: v for k, v in record_before.items() if k.startswith(".ai-state/")}


def _restore_command(result: lc.Result) -> str:
    lines = [
        line for line in (result.stdout + result.stderr).splitlines() if "-- .ai-state" in line
    ]
    assert lines, f"removal printed no command that restores the record:\n{result}"
    command = lines[-1].split(":", 1)[-1].strip()
    assert shlex.split(command)[0] == "git", command
    return command


def test_removal_refuses_an_uncommitted_record_names_it_and_changes_nothing(sb, managed):
    repo, _ = managed
    lc.write(repo, ".ai-state/notes.md", "an uncommitted thought\n")
    before = lc.repo_state(sb, repo)
    registry = lc.registered_roots(sb)

    result = lc.remove(sb, repo)

    assert result.exit_code == lc.EXIT_REFUSED, str(result)
    assert "notes.md" in result.stderr, str(result)
    assert lc.differences(before, lc.repo_state(sb, repo)) == {}
    assert lc.registered_roots(sb) == registry


def test_a_purge_deletes_an_uncommitted_record_and_names_what_it_deleted(sb, managed):
    repo, _ = managed
    lc.write(repo, ".ai-state/notes.md", "an uncommitted thought\n")

    result = lc.remove(sb, repo, "--purge")

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert not (repo / ".ai-state").exists()
    assert "notes.md" in result.stdout + result.stderr, str(result)


def test_removal_refuses_when_a_file_it_would_change_holds_uncommitted_edits(sb, managed):
    repo, _ = managed
    claude_md = repo / "CLAUDE.md"
    claude_md.write_text(claude_md.read_text() + "\nA thought in progress.\n")
    before = lc.repo_state(sb, repo)

    result = lc.remove(sb, repo)

    assert result.exit_code == lc.EXIT_REFUSED, str(result)
    assert "CLAUDE.md" in result.stderr, str(result)
    assert lc.differences(before, lc.repo_state(sb, repo)) == {}


def test_removal_deletes_the_working_directory_when_no_pipeline_is_unfinished(sb, managed):
    repo, _ = managed
    lc.write(repo, ".ai-work/done/notes.md", "scratch\n")

    lc.remove(sb, repo)

    assert not (repo / ".ai-work").exists()


def test_removal_refuses_to_delete_an_unfinished_pipeline_without_a_purge(sb, managed):
    repo, _ = managed
    lc.write(
        repo,
        ".ai-work/feature/WIP.md",
        "# WIP\n\n## Progress\n\n- [x] Step 1\n- [ ] Step 2\n",  # id-citation-discipline:ignore
    )

    refused = lc.remove(sb, repo)
    purged = lc.remove(sb, repo, "--purge")

    assert refused.exit_code == lc.EXIT_REFUSED, str(refused)
    assert purged.exit_code == lc.EXIT_OK, str(purged)
    assert not (repo / ".ai-work").exists()


def test_removal_deletes_a_pipeline_whose_progress_list_is_all_checked(sb, managed):
    repo, _ = managed
    lc.write(
        repo,
        ".ai-work/feature/WIP.md",
        "# WIP\n\n## Progress\n\n- [x] Step 1\n- [x] Step 2\n",  # id-citation-discipline:ignore
    )

    result = lc.remove(sb, repo)

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert not (repo / ".ai-work").exists()


def test_removal_drops_the_project_from_the_registry(sb, managed):
    repo, _ = managed
    assert str(repo.resolve()) in lc.registered_roots(sb), "the setup did not register the project"

    lc.remove(sb, repo)

    assert str(repo.resolve()) not in lc.registered_roots(sb)


def test_removal_keeps_the_project_documents_and_baselines(sb, managed):
    repo, _ = managed
    assets = {k: v for k, v in lc.repo_state(sb, repo).files.items() if lc.is_asset(k)}

    lc.remove(sb, repo)

    after = lc.repo_state(sb, repo).files
    assert {k: after.get(k) for k in assets} == assets


@pytest.mark.parametrize("hook_manager", lc.HOOK_MANAGERS)
def test_a_purged_round_trip_returns_every_file_hook_and_git_setting(sb, tmp_path, hook_manager):
    repo, before = _managed(sb, tmp_path / "proj-rt", hook_manager=hook_manager)

    lc.remove(sb, repo, "--purge")

    after = lc.repo_state(sb, repo)
    assert lc.differences(before, after).keys() <= {"head"}, lc.differences(before, after)


@pytest.mark.parametrize("hook_manager", lc.HOOK_MANAGERS)
def test_a_plain_round_trip_returns_everything_but_the_project_documents(
    sb, tmp_path, hook_manager
):
    repo, before = _managed(sb, tmp_path / "proj-rt", hook_manager=hook_manager)
    kept = (*lc.ASSET_PREFIXES, *lc.asset_surface_paths(lc.status(sb, repo).report, repo))

    lc.remove(sb, repo)

    diff = lc.differences(before, lc.repo_state(sb, repo))
    assert [path for path in diff.get("files", []) if not path.startswith(kept)] == []
    assert diff.keys() <= {"head", "files"}, diff


def test_a_round_trip_from_an_empty_repository_returns_it_empty(sb, tmp_path):
    repo = tmp_path / "proj-empty"
    repo.mkdir()
    lc.git(sb, repo, "init", "-q", "-b", "main")
    before = lc.repo_state(sb, repo)
    lc.apply(sb, repo)
    lc.commit_all(sb, repo, "chore: set up Praxion")

    lc.remove(sb, repo, "--purge")

    assert lc.differences(before, lc.repo_state(sb, repo)).keys() <= {"head"}


def test_a_later_setup_can_bring_back_the_removed_record_from_history(sb, managed):
    repo, _ = managed
    record = {k: v for k, v in lc.repo_state(sb, repo).files.items() if k.startswith(".ai-state/")}
    lc.remove(sb, repo)
    lc.commit_all(sb, repo, "chore: remove Praxion")

    lc.apply(sb, repo, "--restore-record")

    restored = {
        k: v for k, v in lc.repo_state(sb, repo).files.items() if k.startswith(".ai-state/")
    }
    assert restored == record
