"""The beautiful-code principles a project is seeded with.

`.ai-state/principles.yaml` is a `Seed` row of the project contract, copied from the canonical
template and then the project's own: its statements, scopes and severities are edited, never
refreshed. The gap this guards is invisible from inside Praxion, whose own file exists: the
planner threads matching principles into step criteria and the verifier gates them, so a project
without the seed has gating machinery that never fires. These tests select the row from the
contract and run `praxion-project apply` in-process over a scratch repository under `tmp_path`,
with the home directory and git configuration stood in for under `tmp_path` too.
"""

from __future__ import annotations

import io
import os
import re
import sys
from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

sys.path.insert(0, str(c.REPO_ROOT / "scripts"))
from _project_cli import main  # noqa: E402
from _template_doc import installed_text  # noqa: E402
from principles_loader import load_principles  # noqa: E402

TOOL = c.REPO_ROOT / "scripts" / "praxion-project"
SURFACE_ID = "principles"
THE_TEAMS_OWN = "version: 1\nprinciples: []\n"
EXPECTED_DIMENSION_IDS = {
    "beauty-storytelling",
    "beauty-simplicity",
    "beauty-clarity-of-intent",
    "beauty-expressiveness",
    "beauty-purity",
    "beauty-sustainability",
    "beauty-durability",
    "beauty-creativity",
}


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


def seed_path() -> str:
    return c.path_of(c.row(SURFACE_ID))


def template_file() -> Path:
    return c.REPO_ROOT / c.row(SURFACE_ID).policy.template


def test_a_project_with_only_the_core_is_given_the_seed():
    selected = {c.path_of(spec) for spec in c.committed_rows(c.CORE_ANSWERS)}

    assert seed_path() in selected


def test_the_seed_is_copied_from_a_template_that_ships_in_the_plugin():
    """A copy source absent from the plugin leaves onboarding unable to install the seed."""
    assert c.missing_assets((c.row(SURFACE_ID).policy.template,), c.REPO_ROOT) == ()


def test_applying_writes_the_template_the_plugin_holds(project):
    apply(project)

    seeded = (project / seed_path()).read_text(encoding="utf-8")
    assert seeded == installed_text(template_file().read_text(encoding="utf-8"))


def test_a_file_the_project_already_holds_is_never_overwritten(project):
    """An existing file holds the project's own edited statements, scopes and severities."""
    path = project / seed_path()
    path.parent.mkdir(parents=True)
    path.write_text(THE_TEAMS_OWN, encoding="utf-8")

    apply(project)

    assert path.read_text(encoding="utf-8") == THE_TEAMS_OWN


def test_the_template_carries_the_eight_dimensions_through_the_loader_its_consumers_use():
    principles = load_principles(template_file())

    assert {principle["id"] for principle in principles} == EXPECTED_DIMENSION_IDS


def test_every_seeded_principle_is_advisory():
    """Promotion to blocking is the project's decision, not the seed's."""
    principles = load_principles(template_file())

    assert {principle["severity"] for principle in principles} == {"advisory"}


def test_the_template_cites_no_praxion_local_decision_record():
    """It ships into managed projects, where a concrete decision id dangles."""
    text = template_file().read_text(encoding="utf-8")

    assert re.search(r"dec-\d{3}", text) is None
