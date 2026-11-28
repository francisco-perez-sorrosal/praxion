"""`praxion-project remove` for this clone's own machinery: the hooks, the commit gate, the shim
and the merge driver. A hook Praxion replaced comes back byte for byte, one chained under another
manager is unchained, and `--local-only` takes only these, never a committed file or the stamp.
Each run is driven in-process over a throwaway repository with a home of its own under
`tmp_path`; nothing here touches a real checkout, its hooks or its git configuration.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from _exit_contract import EXIT_ACTIONABLE, EXIT_OK, EXIT_USAGE

# The helpers of the committed-surfaces tests, which build the same repositories.
from test__project_remove import git, run, set_up, tree_of

MERGE_DRIVER_KEY = "merge.observations-jsonl.driver"
PRAXION_HOOKS = {"pre-commit", "post-merge", "post-commit", "post-checkout", "post-rewrite"}
THE_TEAMS_HOOK = b"#!/bin/sh\r\n# the team's own hook\r\nexit 0\r\n"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def hooks_dir(repo: Path) -> Path:
    return repo / ".git" / "hooks"


def hook_files(repo: Path) -> set[str]:
    """The names in the hooks directory, git's own `.sample` files aside."""
    return {path.name for path in hooks_dir(repo).iterdir() if not path.name.endswith(".sample")}


def config_value(repo: Path, key: str) -> str:
    """The repository's own setting, read without the `-c` overrides the `git` helper adds."""
    done = subprocess.run(
        ["git", "-C", str(repo), "config", "--local", "--default", "", "--get", key],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def a_repository(home: Path, *, hooks_path: str | None = None) -> Path:
    """A committed repository with nothing of Praxion's, optionally with `core.hooksPath` set."""
    repo = home / "dev" / "app"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    if hooks_path is not None:
        (repo / hooks_path).mkdir()
        git(repo, "config", "core.hooksPath", hooks_path)
    return repo


def commit_start(repo: Path) -> None:
    (repo / "README.md").write_text("# app\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "start")


def test_a_set_up_clone_holds_the_hooks_and_the_merge_driver_a_removal_takes(home):
    repo = set_up(home)

    assert PRAXION_HOOKS <= hook_files(repo)
    assert config_value(repo, MERGE_DRIVER_KEY) != ""


def test_a_clone_only_removal_takes_the_hooks_and_the_merge_driver_and_no_committed_file(home):
    repo = set_up(home)
    committed = tree_of(repo)

    status, out, err = run(home, repo, "remove", "--local-only", "--yes")

    assert status == EXIT_OK, err
    assert hook_files(repo) == set()
    assert config_value(repo, MERGE_DRIVER_KEY) == ""
    assert tree_of(repo) == committed
    assert git(repo, "status", "--porcelain") == ""
    assert "hooks are removed" in out


def test_a_clone_only_removal_keeps_the_stamp_so_the_clone_can_be_set_up_again(home):
    repo = set_up(home)
    run(home, repo, "remove", "--local-only", "--yes")

    status, _, err = run(home, repo, "apply", "--local-only")

    assert status == EXIT_OK, err
    assert PRAXION_HOOKS <= hook_files(repo)


def test_a_clone_only_dry_run_names_the_hooks_and_changes_nothing(home):
    repo = set_up(home)
    before = hook_files(repo)

    status, out, err = run(home, repo, "remove", "--local-only", "--dry-run")

    assert status == EXIT_ACTIONABLE, err
    assert "pre-commit" in out
    assert hook_files(repo) == before
    assert config_value(repo, MERGE_DRIVER_KEY) != ""


def test_a_clone_only_removal_of_a_clone_already_taken_has_nothing_to_remove(home):
    repo = set_up(home)
    run(home, repo, "remove", "--local-only", "--yes")

    status, out, _ = run(home, repo, "remove", "--local-only", "--yes")

    assert status == EXIT_OK
    assert "Nothing to remove" in out


def test_the_whole_removal_takes_the_hooks_with_the_files(home):
    repo = set_up(home)

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK, err
    assert hook_files(repo) == set()
    assert config_value(repo, MERGE_DRIVER_KEY) == ""
    assert not (repo / ".ai-state").exists()


def test_a_hook_the_user_had_comes_back_byte_for_byte_with_its_mode(home):
    repo = a_repository(home)
    team_hook = hooks_dir(repo) / "pre-commit"
    team_hook.write_bytes(THE_TEAMS_HOOK)
    team_hook.chmod(0o750)
    commit_start(repo)
    status, _, err = run(home, repo, "apply")
    assert status == EXIT_OK, err
    assert (hooks_dir(repo) / "pre-commit.pre-praxion").read_bytes() == THE_TEAMS_HOOK

    status, _, err = run(home, repo, "remove", "--local-only", "--yes")

    assert status == EXIT_OK, err
    assert team_hook.read_bytes() == THE_TEAMS_HOOK
    assert team_hook.stat().st_mode & 0o777 == 0o750
    assert not (hooks_dir(repo) / "pre-commit.pre-praxion").exists()


def test_a_hook_chained_under_a_hooks_path_manager_is_unchained(home):
    repo = a_repository(home, hooks_path=".husky")
    husky_hook = repo / ".husky" / "pre-commit"
    husky_hook.write_text("#!/bin/sh\n# husky\nexit 0\n")
    husky_hook.chmod(0o755)
    commit_start(repo)
    status, _, err = run(home, repo, "apply")
    assert status == EXIT_OK, err
    assert config_value(repo, "core.hooksPath") != ".husky"

    status, _, err = run(home, repo, "remove", "--local-only", "--yes")

    assert status == EXIT_OK, err
    assert config_value(repo, "core.hooksPath") == ".husky"
    assert not (repo / ".git" / "praxion-hooks").exists()
    assert husky_hook.read_text() == "#!/bin/sh\n# husky\nexit 0\n"


def test_a_slot_the_user_filled_after_the_setup_is_left_alone(home):
    repo = set_up(home)
    hook = hooks_dir(repo) / "post-merge"
    hook.unlink()
    hook.write_text("#!/bin/sh\necho mine\n")
    hook.chmod(0o755)

    status, _, err = run(home, repo, "remove", "--local-only", "--yes")

    assert status == EXIT_OK, err
    assert hook.read_text() == "#!/bin/sh\necho mine\n"
    assert not (hooks_dir(repo) / "pre-commit").exists()


def test_a_clone_only_removal_that_is_not_confirmed_changes_nothing(home):
    repo = set_up(home)
    before = hook_files(repo)

    status, _, err = run(home, repo, "remove", "--local-only", typed="no")

    assert status != EXIT_OK
    assert "not confirmed" in err
    assert hook_files(repo) == before


def test_praxions_own_checkout_is_not_refused_a_clone_only_removal(home):
    repo = home / "dev" / "praxion"
    (repo / ".claude-plugin").mkdir(parents=True)
    (repo / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "praxion"}))
    git(repo, "init", "-q", "-b", "main")

    status, out, err = run(home, repo, "remove", "--local-only", "--yes")

    assert status == EXIT_OK, err
    assert "not set up" in out


def test_a_clone_only_removal_refuses_the_option_that_reaches_committed_files(home):
    repo = set_up(home)

    status, _, err = run(home, repo, "remove", "--local-only", "--purge", "--yes")

    assert status == EXIT_USAGE
    assert "--local-only cannot be used with --purge" in err
