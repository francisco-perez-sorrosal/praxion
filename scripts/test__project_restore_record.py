"""`praxion-project apply --restore-record` brings back the record `remove` archived to git history:
the commit it comes from is the last one that held it (or the one the person names), a record
still in the tree is never overwritten, and nothing is staged. `plan` reports a record found in
history. Each run is driven in-process over a throwaway repository with a home of its own under
`tmp_path`: nothing here touches a real checkout, a real record or the real home.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _exit_contract import EXIT_OK, EXIT_REFUSED
from _project_apply import restore_record, restore_source
from _project_plan import PlanRefused
from _project_render import RecordInfo, RecordState

# The helpers of the removal tests, which build the same repositories.
from test__project_remove import STATE, commit_everything, git, run, set_up, tree_of


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def the_record(repo: Path) -> dict[str, bytes]:
    return {path: data for path, data in tree_of(repo).items() if path.startswith(f"{STATE}/")}


def a_project_whose_record_was_removed(home: Path) -> tuple[Path, dict[str, bytes]]:
    """A set-up project, its record as it stood, then Praxion removed and that committed."""
    repo = set_up(home)
    record = the_record(repo)
    status, _, err = run(home, repo, "remove", "--yes")
    assert status == EXIT_OK, err
    commit_everything(repo)
    return repo, record


# --- Which commit the record comes back from ------------------------------------------------------


def test_a_record_in_history_comes_back_from_the_commit_that_held_it_last():
    archived = RecordInfo(RecordState.ARCHIVED, "abc123")

    assert restore_source(archived, "") == "abc123"


def test_a_commit_the_person_names_is_used_whatever_history_shows():
    archived = RecordInfo(RecordState.ARCHIVED, "abc123")

    assert restore_source(archived, "def456") == "def456"
    assert restore_source(RecordInfo(RecordState.ABSENT), "def456") == "def456"


def test_a_record_still_in_the_tree_is_refused_so_no_file_of_it_is_overwritten():
    with pytest.raises(PlanRefused) as refusal:
        restore_source(RecordInfo(RecordState.PRESENT), "abc123")

    assert refusal.value.code == "record-present"


def test_a_project_whose_history_never_held_a_record_has_nothing_to_bring_back():
    with pytest.raises(PlanRefused) as refusal:
        restore_source(RecordInfo(RecordState.ABSENT), "")

    assert refusal.value.code == "record-not-in-history"


# --- Bringing it back -----------------------------------------------------------------------------


def test_the_record_is_written_into_the_tree_and_staged_nowhere(tmp_path):
    repo = tmp_path / "plain"
    (repo / STATE).mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / STATE / "ledger.md").write_text("| a |\n")
    commit_everything(repo)
    held = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "rm", "-rq", STATE)
    commit_everything(repo)

    restore_record(repo, held)

    assert (repo / STATE / "ledger.md").read_text() == "| a |\n"
    assert git(repo, "diff", "--cached", "--name-only") == ""


def test_a_commit_that_holds_no_record_is_refused_and_writes_nothing(tmp_path):
    repo = tmp_path / "plain"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("# App\n")
    commit_everything(repo)

    with pytest.raises(PlanRefused) as refusal:
        restore_record(repo, "HEAD")

    assert refusal.value.code == "record-not-in-history"
    assert not (repo / STATE).exists()


# --- The verb -------------------------------------------------------------------------------------


def test_a_later_apply_brings_the_removed_record_back_as_it_was(home):
    repo, record = a_project_whose_record_was_removed(home)
    assert not (repo / STATE).exists()

    status, _, err = run(home, repo, "apply", "--restore-record")

    assert status == EXIT_OK, err
    assert the_record(repo) == record


def test_a_later_apply_names_the_commit_the_person_gave(home):
    repo, record = a_project_whose_record_was_removed(home)
    held = git(repo, "rev-parse", "HEAD~1").strip()

    status, _, err = run(home, repo, "apply", f"--restore-record={held}")

    assert status == EXIT_OK, err
    assert the_record(repo) == record


def test_plan_reports_the_record_found_in_history_so_the_skill_can_ask(home):
    repo, _ = a_project_whose_record_was_removed(home)
    removal = git(repo, "rev-parse", "HEAD").strip()

    _, out, err = run(home, repo, "plan", "--json")

    assert err == ""
    assert json.loads(out)["record"] == {"state": "archived", "restore_from": f"{removal}^"}


def test_apply_refuses_to_restore_over_a_record_in_the_tree_and_changes_nothing(home):
    repo = set_up(home)
    before = tree_of(repo)

    status, _, err = run(home, repo, "apply", "--restore-record")

    assert status == EXIT_REFUSED
    assert "record-present" in err or STATE in err
    assert tree_of(repo) == before


def test_a_dry_run_does_not_bring_the_record_back(home):
    repo, _ = a_project_whose_record_was_removed(home)
    before = tree_of(repo)

    run(home, repo, "apply", "--restore-record", "--dry-run")

    assert tree_of(repo) == before
