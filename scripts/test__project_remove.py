"""`praxion-project remove` for the committed surfaces: what it takes back, what it keeps, and when
it refuses. Each run is driven in-process over a throwaway repository, with a home of its own
under `tmp_path`; nothing here touches a real checkout or the real home directory.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest
from _exit_contract import (
    EXIT_ACTIONABLE,
    EXIT_ENVIRONMENT,
    EXIT_OK,
    EXIT_REFUSED,
    EXIT_USAGE,
)
from _project_cli import main

SCRIPTS = Path(__file__).resolve().parent
TOOL = SCRIPTS / "praxion-project"
STATE = ".ai-state"
USERS_FILES = {
    "README.md": "# Billing service\n",
    ".gitignore": "node_modules/\n",
    "CLAUDE.md": "# Team notes\n\nKeep the API stable.\n",
    ".claude/settings.json": json.dumps({"env": {"TEAM_FLAG": "1"}}) + "\n",
}
PRAXION_PROCESS_BLOCK = "## Praxion Process"


class Keyboard(io.StringIO):
    """A stdin or stdout that is a terminal, so the run may ask."""

    def isatty(self) -> bool:
        return True


def run(home: Path, repo: Path, *argv: str, typed: str | None = None) -> tuple[int, str, str]:
    """`praxion-project` started in `repo` with `home` as its whole machine. `typed` stands in
    for a person at a terminal answering one question."""
    out, err = (Keyboard() if typed is not None else io.StringIO()), io.StringIO()
    status = main(
        argv,
        tool_path=TOOL,
        cwd=repo,
        environ={"HOME": str(home)},
        stdin=Keyboard(f"{typed}\n") if typed is not None else io.StringIO(),
        stdout=out,
        stderr=err,
    )
    return status, out.getvalue(), err.getvalue()


def git(repo: Path, *args: str) -> str:
    # No hook runs here: one that fires would write its own files into the record directory.
    identity = [
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.com",
        "-c",
        "core.hooksPath=/dev/null",
    ]
    done = subprocess.run(
        ["git", *identity, "-C", str(repo), *args], check=True, capture_output=True, text=True
    )
    return done.stdout


def commit_everything(repo: Path) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "x")


def tree_of(repo: Path) -> dict[str, bytes]:
    """Every file outside `.git`, as bytes: two equal trees mean nothing was written."""
    return {
        path.relative_to(repo).as_posix(): path.read_bytes()
        for path in sorted(repo.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(repo).parts[:1]
    }


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def set_up(home: Path, *apply_options: str, files: dict[str, str] | None = None) -> Path:
    """A repository with the user's files committed, Praxion's core set up, and that committed."""
    repo = home / "dev" / "app"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    for relative, text in (USERS_FILES if files is None else files).items():
        (repo / relative).parent.mkdir(parents=True, exist_ok=True)
        (repo / relative).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "start")
    status, _, err = run(home, repo, "apply", "--profile", "minimal", *apply_options)
    assert status == EXIT_OK, err
    commit_everything(repo)
    return repo


# --- What it takes back and what it keeps ---------------------------------------------------------


def test_removal_takes_praxions_blocks_out_and_leaves_the_users_text(home):
    repo = set_up(home)
    assert PRAXION_PROCESS_BLOCK in (repo / "CLAUDE.md").read_text()

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK, err
    assert (repo / "CLAUDE.md").read_text() == USERS_FILES["CLAUDE.md"]


def test_removal_keeps_every_settings_entry_and_ignore_line_that_is_the_users(home):
    repo = set_up(home)

    run(home, repo, "remove", "--yes")

    assert json.loads((repo / ".claude/settings.json").read_text()) == {"env": {"TEAM_FLAG": "1"}}
    assert (repo / ".gitignore").read_text().splitlines()[0] == "node_modules/"
    assert "AI assistants" not in (repo / ".gitignore").read_text()


def test_removal_keeps_a_block_the_user_edited_and_names_it(home):
    repo = set_up(home)
    claude_md = repo / "CLAUDE.md"
    lines = claude_md.read_text().splitlines(keepends=True)
    heading = next(i for i, line in enumerate(lines) if line.startswith("## "))
    lines.insert(heading + 1, "Ours now.\n")
    claude_md.write_text("".join(lines))
    commit_everything(repo)

    status, out, _ = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK
    assert "Ours now." in claude_md.read_text().splitlines()
    assert "You changed it — kept (1)" in out
    assert "CLAUDE.md" in out


def test_removal_is_a_change_to_review_that_stages_and_commits_nothing(home):
    repo = set_up(home)
    head = git(repo, "rev-parse", "HEAD")

    run(home, repo, "remove", "--yes")

    assert git(repo, "rev-parse", "HEAD") == head
    assert git(repo, "diff", "--cached", "--name-only") == ""
    assert git(repo, "status", "--porcelain") != ""


def test_removal_deletes_the_record_working_copy_when_git_holds_all_of_it(home):
    repo = set_up(home)

    run(home, repo, "remove", "--yes")

    assert not (repo / STATE).exists()
    assert git(repo, "ls-files", STATE) != "", "the record must stay in git history"


def test_removal_keeps_a_record_git_does_not_hold_and_says_so(home):
    repo = set_up(home)
    (repo / STATE / "notes.md").write_text("an uncommitted thought\n")

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK
    assert (repo / STATE / "notes.md").read_text() == "an uncommitted thought\n"
    assert "notes.md" in err


def test_a_second_removal_has_nothing_left_to_remove(home):
    repo = set_up(home)
    run(home, repo, "remove", "--yes")
    commit_everything(repo)

    status, out, _ = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK
    assert out.startswith("Nothing to remove")


# --- Assets: kept, and with --purge deleted only while Praxion's ----------------------------------


def test_removal_keeps_a_project_baseline(home):
    repo = set_up(home, "--with", "quality")
    assert (repo / ".editorconfig").is_file()

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK, err
    assert (repo / ".editorconfig").is_file()


def test_a_purge_deletes_a_baseline_still_exactly_as_praxion_created_it(home):
    repo = set_up(home, "--with", "quality")

    status, out, err = run(home, repo, "remove", "--yes", "--purge")

    assert status == EXIT_OK, err
    assert not (repo / ".editorconfig").exists()
    assert "Delete for good (1)" in out


def test_removal_passes_over_the_rows_another_installer_owns(home):
    repo = set_up(home, "--with", "aac")

    status, _, err = run(home, repo, "remove", "--yes", "--purge")

    assert status == EXIT_OK, err
    assert (repo / "CLAUDE.md").read_text() == USERS_FILES["CLAUDE.md"]


def test_a_purge_keeps_a_baseline_the_user_changed(home):
    repo = set_up(home, "--with", "quality")
    (repo / ".editorconfig").write_text("root = true\n[*]\nindent_size = 3\n")
    commit_everything(repo)

    run(home, repo, "remove", "--yes", "--purge")

    assert "indent_size = 3" in (repo / ".editorconfig").read_text()


# --- The refusals and the preview -----------------------------------------------------------------


def test_removal_refuses_when_a_file_it_would_change_holds_uncommitted_edits(home):
    repo = set_up(home)
    claude_md = repo / "CLAUDE.md"
    claude_md.write_text(claude_md.read_text() + "\nA thought in progress.\n")
    before = tree_of(repo)

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_REFUSED
    assert "CLAUDE.md" in err
    assert tree_of(repo) == before


def test_removal_without_a_yes_and_without_a_terminal_is_a_usage_error(home):
    repo = set_up(home)
    before = tree_of(repo)

    status, _, err = run(home, repo, "remove")

    assert status == EXIT_USAGE
    assert "--yes" in err
    assert tree_of(repo) == before


def test_a_terminal_answer_other_than_yes_refuses_and_changes_nothing(home):
    repo = set_up(home)
    before = tree_of(repo)

    status, out, err = run(home, repo, "remove", typed="no")

    assert status == EXIT_REFUSED
    assert "Type 'yes' to remove Praxion from app" in out
    assert "not confirmed" in err
    assert tree_of(repo) == before


def test_a_terminal_yes_removes_and_does_not_print_the_plan_twice(home):
    repo = set_up(home)

    status, out, _ = run(home, repo, "remove", typed="yes")

    assert status == EXIT_OK
    assert out.count("Remove (") == 1
    assert (repo / "CLAUDE.md").read_text() == USERS_FILES["CLAUDE.md"]


def test_a_dry_run_prints_the_plan_and_changes_nothing(home):
    repo = set_up(home)
    before = tree_of(repo)

    status, out, _ = run(home, repo, "remove", "--dry-run")

    assert status == EXIT_ACTIONABLE
    assert "to remove" in out
    assert tree_of(repo) == before


def test_a_digest_that_is_not_the_plans_refuses_before_anything_is_written(home):
    repo = set_up(home)
    before = tree_of(repo)

    status, _, err = run(home, repo, "remove", "--yes", "--expect", "sha256:" + "0" * 64)

    assert status == EXIT_REFUSED
    assert "plan" in err
    assert tree_of(repo) == before


def test_the_digest_a_dry_run_reports_approves_the_removal(home):
    repo = set_up(home)
    _, out, _ = run(home, repo, "remove", "--dry-run", "--json")
    digest = json.loads(out)["digest"]

    status, _, err = run(home, repo, "remove", "--yes", "--expect", digest)

    assert status == EXIT_OK, err
    assert (repo / "CLAUDE.md").read_text() == USERS_FILES["CLAUDE.md"]


def test_praxions_own_checkout_is_refused_before_it_is_read(home):
    repo = home / "dev" / "praxion"
    (repo / ".claude-plugin").mkdir(parents=True)
    (repo / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "praxion"}))
    git(repo, "init", "-q", "-b", "main")

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_REFUSED
    assert "Praxion's own checkout" in err


def test_a_project_praxion_never_set_up_has_nothing_to_remove(home):
    repo = home / "dev" / "plain"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")

    status, out, _ = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK
    assert "Praxion is not set up in plain" in out


def test_the_clone_only_removal_is_said_not_to_be_available_yet(home):
    repo = set_up(home)

    status, _, err = run(home, repo, "remove", "--yes", "--local-only")

    assert status == EXIT_ENVIRONMENT
    assert "--local-only" in err
