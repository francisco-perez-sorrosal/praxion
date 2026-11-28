"""Promoting a hackathon project to full mode takes the hackathon artifacts out, and only those.

A project set up in hackathon mode holds six things a full project does not: the mode switch in the
settings, the `## Hackathon Mode` block of `CLAUDE.md`, the rules preset, the launcher and its
directive and session settings. These tests run `praxion-project` in-process over scratch
repositories under `tmp_path` (the home directory and git configuration stood in for under
`tmp_path` too), and read the tree back, so they hold whichever surface drives the contract.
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
from _contract_hackathon import (  # noqa: E402
    DIRECTIVE_PATH,
    HACKATHON_FILES,
    MODE_SWITCH,
    SESSION_SETTINGS_PATH,
)
from _project_cli import main  # noqa: E402

TOOL = c.REPO_ROOT / "scripts" / "praxion-project"
HACKATHON_BLOCK_ID = "claude-md-hackathon-mode"
INSTRUCTION_FILE = "CLAUDE.md"
STAMP_PATH = ".ai-state/.praxion-onboard.json"
HACKATHON_FILE_PATHS = tuple(path for _, path, _ in HACKATHON_FILES)


@pytest.fixture(autouse=True)
def isolated_machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No home directory or git configuration of the machine is read."""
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


def planned(repo: Path, *flags: str) -> dict:
    return json.loads(run(repo, "plan", "--json", *flags)[1])


def holds_mode_switch(repo: Path) -> bool:
    env = c.settings_of(repo).get("env", {})
    return env.get(MODE_SWITCH.pointer.rsplit("/", 1)[1]) == MODE_SWITCH.value


def holds_hackathon_block(repo: Path) -> bool:
    return c.carries_heading(c.row(HACKATHON_BLOCK_ID), repo)


def holds_every_artifact(repo: Path) -> bool:
    files = all((repo / path).is_file() for path in HACKATHON_FILE_PATHS)
    return files and holds_mode_switch(repo) and holds_hackathon_block(repo)


def holds_no_artifact(repo: Path) -> bool:
    files = not any((repo / path).exists() for path in HACKATHON_FILE_PATHS)
    return files and not holds_mode_switch(repo) and not holds_hackathon_block(repo)


@pytest.fixture
def hackathon_project(repo: Path) -> Path:
    run(repo, "apply", "--mode", "hackathon")
    assert holds_every_artifact(repo)
    return repo


def test_a_full_setup_installs_none_of_them(repo):
    run(repo, "apply", "--mode", "full")

    assert holds_no_artifact(repo)


def test_the_promotion_takes_every_hackathon_artifact_out(hackathon_project):
    status, _, _ = run(hackathon_project, "apply", "--mode", "full")

    assert status == 0
    assert holds_no_artifact(hackathon_project)


def test_the_promotion_leaves_the_settings_the_project_otherwise_holds(hackathon_project):
    run(hackathon_project, "apply", "--mode", "full")

    assert c.settings_of(hackathon_project)["permissions"]["allow"] == ["Edit(.ai-work/**)"]


def test_a_later_run_without_the_flag_keeps_the_artifacts(hackathon_project):
    run(hackathon_project, "apply")

    assert holds_every_artifact(hackathon_project)


def test_the_promotion_plan_names_each_artifact_it_removes_and_writes_nothing(hackathon_project):
    removed = {
        action["surface"]
        for action in planned(hackathon_project, "--mode", "full")["actions"]
        if action["action"] == "remove"
    }

    assert removed == {
        "hackathon-mode-switch",
        HACKATHON_BLOCK_ID,
        *(surface_id for surface_id, _, _ in HACKATHON_FILES),
    }
    assert holds_every_artifact(hackathon_project)


def test_an_artifact_the_user_edited_is_kept_and_the_rest_still_go(hackathon_project):
    directive = hackathon_project / DIRECTIVE_PATH
    directive.write_text("the team's own directive\n", encoding="utf-8")

    run(hackathon_project, "apply", "--mode", "full")

    assert directive.read_text(encoding="utf-8") == "the team's own directive\n"
    assert not (hackathon_project / SESSION_SETTINGS_PATH).exists()
    assert not holds_mode_switch(hackathon_project)
    assert not holds_hackathon_block(hackathon_project)


def test_an_edited_artifact_is_reported_as_kept_in_the_plan(hackathon_project):
    (hackathon_project / DIRECTIVE_PATH).write_text("the team's own directive\n", encoding="utf-8")

    actions = planned(hackathon_project, "--mode", "full")["actions"]

    kept = [action for action in actions if action["surface"] == "hackathon-directive"]
    assert [action["action"] for action in kept] == ["keep"]


def test_a_file_of_the_team_beside_the_artifacts_stays(hackathon_project):
    notes = hackathon_project / ".claude" / "team-notes.md"
    notes.write_text("ours\n", encoding="utf-8")

    run(hackathon_project, "apply", "--mode", "full")

    assert notes.read_text(encoding="utf-8") == "ours\n"


def test_the_stamp_records_the_mode_a_project_was_set_up_in(hackathon_project):
    stamp = json.loads((hackathon_project / STAMP_PATH).read_text(encoding="utf-8"))

    assert stamp["answers"]["mode"] == "hackathon"


def test_the_stamp_reads_full_after_the_promotion(hackathon_project):
    run(hackathon_project, "apply", "--mode", "full")

    stamp = json.loads((hackathon_project / STAMP_PATH).read_text(encoding="utf-8"))
    assert stamp["answers"]["mode"] == "full"
