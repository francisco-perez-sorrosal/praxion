"""`praxion-project remove` under sidecar placement refuses, before it changes anything, while a
file Praxion seeded in the state mount holds uncommitted edits, and names the sidecar's own
command that commits them. Each run is driven in-process over a throwaway repository with a home
of its own under `tmp_path`, and the sidecar tool runs with that home: nothing here touches a real
checkout, a real sidecar or the real home directory.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from _exit_contract import EXIT_OK, EXIT_REFUSED
from _project_sidecar import MOUNT_DIRECTORY, edited_seeds_in_mount

# The helpers of the committed-surfaces tests, which build the same repositories.
from test__project_remove import SCRIPTS, STATE, git, run, set_up, tree_of

SEEDED = f"{STATE}/principles.yaml"  # a record seed: it reads as created until someone edits it
SIDECAR_TOOL = SCRIPTS / "praxion-sidecar"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    (path / ".gitconfig").write_text("[user]\n\tname = t\n\temail = t@example.com\n")
    return path


def a_sidecar_project_with_an_edited_seed(home: Path) -> Path:
    repo = set_up(home, "--placement", "sidecar")
    with (repo / SEEDED).open("a") as seed:
        seed.write("# my own rule, written after setup\n")
    return repo


def the_sidecars_history(home: Path) -> str:
    sidecar = next((home / ".praxion" / "sidecars").iterdir())
    return git(sidecar, "log", "--all", "--oneline")


@pytest.mark.parametrize("flags", [("--yes",), ("--dry-run",)], ids=["run", "dry-run"])
def test_an_edited_seed_in_the_mount_refuses_the_removal_names_it_and_changes_nothing(home, flags):
    repo = a_sidecar_project_with_an_edited_seed(home)
    tree, history = tree_of(repo), the_sidecars_history(home)

    status, _, err = run(home, repo, "remove", *flags)

    assert status == EXIT_REFUSED
    assert f"{MOUNT_DIRECTORY}/{SEEDED}" in err
    assert "Nothing was changed." in err
    assert tree_of(repo) == tree
    assert the_sidecars_history(home) == history


def test_the_refusal_gives_the_sidecars_own_commit_command_before_the_retry(home):
    repo = a_sidecar_project_with_an_edited_seed(home)

    _, _, err = run(home, repo, "remove", "--yes")

    assert f"Fix: praxion-sidecar commit   (run from {repo}), then: praxion-project remove" in err


def test_once_the_sidecar_commits_the_edit_the_removal_goes_through_and_the_edit_is_kept(home):
    repo = a_sidecar_project_with_an_edited_seed(home)
    environment = {**os.environ, "HOME": str(home)}
    committed = subprocess.run(
        [str(SIDECAR_TOOL), "commit", "--quiet"],
        cwd=repo,
        env=environment,
        capture_output=True,
        text=True,
    )
    assert committed.returncode == 0, committed.stderr

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK, err
    sidecar = next((home / ".praxion" / "sidecars").iterdir())
    assert "my own rule" in git(sidecar, "log", "--all", "-p", "--", SEEDED)


def test_a_kept_baseline_with_any_change_is_an_edit_and_one_reading_as_written_is_not(tmp_path):
    mount = tmp_path / "mount"
    mount.mkdir()
    git(mount, "init", "-q", "-b", "main")
    (mount / "kept.md").write_text("one\n")
    (mount / "seeded.md").write_text("as written\n")
    (mount / "mine.md").write_text("not Praxion's\n")
    own = {"kept.md": None, "seeded.md": b"as written\n"}

    assert edited_seeds_in_mount(mount, own) == ("kept.md",)


def test_a_mount_git_cannot_read_has_no_seed_to_refuse_over(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()

    assert edited_seeds_in_mount(plain, {"kept.md": None}) == ()
