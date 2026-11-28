"""`praxion-project` in a fresh clone of a managed repository: the committed surfaces arrive with
the clone, the local machinery (hooks, merge-driver settings) does not, and `apply` supplies it
without a question and without touching a tracked file. Run in-process over a real `git clone`.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest
from _project_cli import main

SCRIPTS = Path(__file__).resolve().parent
TOOL = SCRIPTS / "praxion-project"
GIT_IDENTITY = ("-c", "user.name=Test", "-c", "user.email=test@example.com")


def run(cwd: Path, *argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    home = cwd.parent / "home"  # beside the repository, so the machine's registry never lands in it
    status = main(
        argv, tool_path=TOOL, cwd=cwd, environ={"HOME": str(home)}, stdout=out, stderr=err
    )
    return status, out.getvalue(), err.getvalue()


def git(cwd: Path, *argv: str) -> str:
    done = subprocess.run(
        ["git", *GIT_IDENTITY, *argv], cwd=cwd, check=True, capture_output=True, text=True
    )
    return done.stdout


def states_by_scope(document: dict) -> dict[str, set[str]]:
    by_scope: dict[str, set[str]] = {}
    for surface in document["surfaces"]:
        by_scope.setdefault(surface["scope"], set()).add(surface["state"])
    return by_scope


@pytest.fixture
def fresh_clone(tmp_path: Path) -> Path:
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    run(origin, "apply")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "--no-verify", "-m", "chore: set up Praxion")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    return clone


def test_status_of_a_fresh_clone_finds_the_committed_surfaces_current_and_the_local_ones_absent(
    fresh_clone,
):
    status, out, _ = run(fresh_clone, "status", "--json")

    by_scope = states_by_scope(json.loads(out))
    assert status == 1
    assert by_scope["committed"] == {"ok"}
    assert by_scope["local"] == {"absent"}


def test_status_committed_only_of_a_fresh_clone_reports_the_committed_half_alone(fresh_clone):
    status, out, _ = run(fresh_clone, "status", "--committed-only", "--json")

    assert status == 0
    assert set(states_by_scope(json.loads(out))) == {"committed"}


@pytest.mark.parametrize("argv", [("apply",), ("apply", "--local-only")])
def test_apply_in_a_fresh_clone_installs_the_local_machinery_and_changes_no_tracked_file(
    fresh_clone, argv
):
    status, _, _ = run(fresh_clone, *argv)

    assert status == 0
    assert git(fresh_clone, "status", "--porcelain", "--untracked-files=all") == ""
    assert (fresh_clone / ".git" / "hooks" / "post-merge").exists()
    assert "merge.observations-jsonl.driver" in git(fresh_clone, "config", "--local", "--list")
    after, _, _ = run(fresh_clone, "status")
    assert after == 0
