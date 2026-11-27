"""The pending-feedback ledger a project is given.

`.ai-state/praxion_feedback/PENDING.md` is a `Seed` row of the project contract: a header-only
skeleton where `/report-praxion-issue` queues what it could not file, written once and then the
project's own. The reporter and its command ship with the plugin, so the ledger is the one thing
a project holds of the feedback loop. These tests select the row from the contract and run
`praxion-project apply` in-process over a scratch repository under `tmp_path`, with the home
directory and git configuration stood in for under `tmp_path` too.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

sys.path.insert(0, str(c.REPO_ROOT / "scripts"))
from _project_cli import main  # noqa: E402
from _template_doc import installed_text  # noqa: E402

TOOL = c.REPO_ROOT / "scripts" / "praxion-project"
SURFACE_ID = "praxion-feedback"
PENDING_PATH = c.path_of(c.row(SURFACE_ID))
THE_TEAMS_OWN = "# Our own queue\n"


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
def project(tmp_path: Path) -> Path:
    return c.bare_repo(tmp_path / "project")


def apply(project: Path) -> None:
    status = main(
        ["apply"],
        tool_path=TOOL,
        cwd=project,
        environ={"HOME": os.environ["HOME"]},
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert status == 0


def template_text() -> str:
    return (c.REPO_ROOT / c.row(SURFACE_ID).policy.template).read_text(encoding="utf-8")


def test_a_project_with_only_the_core_is_given_the_ledger_at_that_path():
    selected = {c.path_of(spec) for spec in c.committed_rows(c.CORE_ANSWERS)}

    assert PENDING_PATH in selected


def test_the_skeleton_ships_in_the_plugin():
    assert c.missing_assets((c.row(SURFACE_ID).policy.template,), c.REPO_ROOT) == ()


def test_the_skeleton_is_header_only_and_points_at_the_command_that_fills_it():
    text = template_text()

    assert "Pending Praxion Feedback" in text
    assert "/report-praxion-issue" in text


def test_applying_writes_the_skeleton_the_template_holds(project):
    apply(project)

    assert (project / PENDING_PATH).read_text(encoding="utf-8") == installed_text(template_text())


def test_a_ledger_the_project_already_holds_is_never_overwritten(project):
    path = project / PENDING_PATH
    path.parent.mkdir(parents=True)
    path.write_text(THE_TEAMS_OWN, encoding="utf-8")

    apply(project)

    assert path.read_text(encoding="utf-8") == THE_TEAMS_OWN


def test_the_ledger_is_the_only_file_of_the_feedback_loop_a_project_holds():
    """The reporter, its command and its hook ship plugin-wide: no row copies them in."""
    rows = c.contract().surfaces

    held = [c.path_of(spec) for spec in rows if "feedback" in getattr(spec.policy, "path", "")]

    assert held == [PENDING_PATH]
