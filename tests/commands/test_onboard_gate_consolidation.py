"""A setup is decided once, up front, and asks nothing while it is planned.

Onboarding once paused at every phase and then at three gates (mode, build intent, profile). The
decisions now are the three `answers` a plan prints: mode, placement and capabilities. They come
from flags, what the project already recorded, or what detection finds, and `plan` writes nothing
and asks nothing. These tests run `praxion-project` in-process over scratch repositories under
`tmp_path`, with the home directory and git configuration stood in for under `tmp_path` too.
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

sys.path.insert(0, str(c.REPO_ROOT / "scripts"))
from _project_cli import main  # noqa: E402

TOOL = c.REPO_ROOT / "scripts" / "praxion-project"
EXIT_ACTIONABLE = 1
EXIT_USAGE = 2
THE_THREE_ANSWERS = {"mode", "placement", "capabilities"}
HACKATHON_CAPABILITIES = ["core", "observability"]


@pytest.fixture(autouse=True)
def isolated_machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No home directory, git configuration or Obsidian install of the machine is read."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return c.bare_repo(tmp_path / "project")


def run(repo: Path, *argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(
        argv, tool_path=TOOL, cwd=repo, environ={"HOME": os.environ["HOME"]}, stdout=out, stderr=err
    )
    return status, out.getvalue(), err.getvalue()


def planned_answers(repo: Path, *flags: str) -> dict:
    return json.loads(run(repo, "plan", "--json", *flags)[1])["answers"]


def test_a_plan_names_the_three_answers_a_setup_turns_on(repo):
    assert set(planned_answers(repo)) == THE_THREE_ANSWERS


def test_planning_asks_nothing_and_writes_nothing(repo):
    status, out, _ = run(repo, "plan")

    assert status == EXIT_ACTIONABLE
    assert out.endswith("Run: praxion-project apply\n")
    assert [entry.name for entry in repo.iterdir()] == [".git"]


def test_a_mode_given_as_a_flag_settles_the_capabilities_with_no_question(repo):
    answers = planned_answers(repo, "--mode", "hackathon")

    assert (answers["mode"], answers["capabilities"]) == ("hackathon", HACKATHON_CAPABILITIES)


def test_a_recorded_hackathon_project_stays_one_until_told_to_promote(repo):
    run(repo, "apply", "--mode", "hackathon")

    assert planned_answers(repo)["mode"] == "hackathon"
    assert planned_answers(repo, "--mode", "full")["mode"] == "full"


def test_hackathon_mode_with_sidecar_placement_is_refused_before_anything_is_written(repo):
    status, _, err = run(repo, "plan", "--mode", "hackathon", "--placement", "sidecar")

    assert status == EXIT_USAGE
    assert "--mode hackathon cannot be used with --placement sidecar" in err
    assert [entry.name for entry in repo.iterdir()] == [".git"]
