"""The label taxonomy of a project that chose `ci`, carried through `praxion-project upgrade`.

The manifest (`.github/labels.yml`) and the caller that runs the hub's reconciler are `Seed` rows
of the project contract: written once, then the project's own, so an upgrade adds them when they
are missing and otherwise leaves them as the team has them. These tests run `apply` and `upgrade`
in-process over scratch repositories under `tmp_path`, with the home directory and git
configuration stood in for under `tmp_path` too, and read the plan and the tree back.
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
from _contract_ci import ci_template_fills  # noqa: E402
from _project_cli import main  # noqa: E402
from _template_doc import installed_text  # noqa: E402

TOOL = c.REPO_ROOT / "scripts" / "praxion-project"
MANIFEST = "ci-labels-manifest"
RECONCILER_CALLER = "ci-labels-reconcile-caller"
THE_TEAMS_OWN_LABELS = "additional:\n  - {name: team-owned, color: ededed}\n"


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
    """A project set up with the `ci` capability, as a person chooses it."""
    path = c.bare_repo(tmp_path / "project")
    status, _ = run(path, "apply", "--with", "ci")
    assert status == 0
    return path


def run(project: Path, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    status = main(
        argv,
        tool_path=TOOL,
        cwd=project,
        environ={"HOME": os.environ["HOME"]},
        stdout=out,
        stderr=io.StringIO(),
    )
    return status, out.getvalue()


def path_of(surface_id: str) -> str:
    return c.path_of(c.row(surface_id))


def rendered(surface_id: str) -> str:
    template = c.REPO_ROOT / c.row(surface_id).policy.template
    return ci_template_fills()[surface_id](installed_text(template.read_text(encoding="utf-8")))


def planned_surfaces(project: Path) -> list[str]:
    _, out = run(project, "upgrade", "--dry-run", "--json")
    return [action["surface"] for action in json.loads(out)["actions"]]


def test_an_upgrade_of_a_project_with_its_labels_in_place_has_nothing_to_do(project):
    assert planned_surfaces(project) == []


def test_an_upgrade_leaves_the_labels_the_team_added_to_the_manifest(project):
    manifest = project / path_of(MANIFEST)
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + THE_TEAMS_OWN_LABELS, encoding="utf-8"
    )
    before = manifest.read_bytes()

    status, _ = run(project, "upgrade")

    assert status == 0
    assert manifest.read_bytes() == before


def test_an_upgrade_names_a_missing_manifest_in_its_plan_before_adding_it(project):
    (project / path_of(MANIFEST)).unlink()

    assert planned_surfaces(project) == [MANIFEST]
    assert not (project / path_of(MANIFEST)).exists()


def test_an_upgrade_adds_back_the_manifest_the_project_removed(project):
    (project / path_of(MANIFEST)).unlink()

    status, _ = run(project, "upgrade")

    assert status == 0
    assert (project / path_of(MANIFEST)).read_text(encoding="utf-8") == rendered(MANIFEST)


def test_an_upgrade_adds_back_the_reconciler_caller_the_project_removed(project):
    (project / path_of(RECONCILER_CALLER)).unlink()

    status, _ = run(project, "upgrade")

    assert status == 0
    assert (project / path_of(RECONCILER_CALLER)).read_text(encoding="utf-8") == rendered(
        RECONCILER_CALLER
    )
