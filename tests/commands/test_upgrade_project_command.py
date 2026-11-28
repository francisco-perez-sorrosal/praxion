"""The self-healing CI callers of a project that chose `ci`, carried through `praxion-project upgrade`.

Each caller is a `Seed` row that runs a reusable workflow of the Praxion hub at one commit the
contract pins at release. The tool never asks the network which commit is current, so a plan is
the same bytes wherever it is computed, and a caller the team edited is the team's own. These
tests run `apply` and `upgrade` in-process over scratch repositories under `tmp_path`, with the
home directory and git configuration stood in for under `tmp_path` too, and read the plan and the
tree back.
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

sys.path.insert(0, str(c.REPO_ROOT / "scripts"))
from _contract_ci import HUB_SHA, PRAXION_HUB, ci_template_fills  # noqa: E402
from _project_cli import main  # noqa: E402
from _template_doc import installed_text  # noqa: E402

TOOL = c.REPO_ROOT / "scripts" / "praxion-project"
CALLERS = {
    "ci-autofix-caller": "reusable-ci-autofix.yml",
    "ci-cross-model-review-caller": "reusable-cross-model-review.yml",
    "ci-labels-reconcile-caller": "reusable-labels-reconcile.yml",
}
COMMIT_SHA = re.compile(r"[0-9a-f]{40}")
THE_TEAMS_NOTE = "# our own note, kept through an upgrade\n"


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


def hub_pin(text: str, workflow: str) -> str:
    uses = re.search(rf"uses: {re.escape(PRAXION_HUB)}/\.github/workflows/{workflow}@(\S+)", text)
    assert uses is not None, f"the caller does not run {workflow} of the hub"
    return uses.group(1)


def planned(project: Path, *argv: str) -> dict:
    _, out = run(project, "upgrade", "--dry-run", "--json", *argv)
    return json.loads(out)


# -- The commit the callers run ------------------------------------------------------------------


def test_the_contract_pins_the_hub_at_a_real_commit_never_a_tag_or_a_branch():
    assert COMMIT_SHA.fullmatch(HUB_SHA)


@pytest.mark.parametrize(("surface_id", "workflow"), CALLERS.items())
def test_every_caller_runs_its_reusable_workflow_at_the_contracts_commit(surface_id, workflow):
    assert hub_pin(rendered(surface_id), workflow) == HUB_SHA


# -- What an upgrade does with them --------------------------------------------------------------


@pytest.mark.parametrize("surface_id", CALLERS)
def test_an_upgrade_adds_back_a_caller_the_project_removed_pinned_at_the_contracts_commit(
    project, surface_id
):
    (project / path_of(surface_id)).unlink()

    status, _ = run(project, "upgrade")

    assert status == 0
    installed = (project / path_of(surface_id)).read_text(encoding="utf-8")
    assert installed == rendered(surface_id)


def test_an_upgrade_preview_names_each_missing_caller_and_writes_nothing(project):
    for surface_id in CALLERS:
        (project / path_of(surface_id)).unlink()

    document = planned(project)

    assert {action["surface"] for action in document["actions"]} == set(CALLERS)
    assert not any((project / path_of(surface_id)).exists() for surface_id in CALLERS)


@pytest.mark.parametrize("surface_id", CALLERS)
def test_an_upgrade_leaves_a_caller_the_team_edited_as_it_is(project, surface_id):
    caller = project / path_of(surface_id)
    caller.write_text(caller.read_text(encoding="utf-8") + THE_TEAMS_NOTE, encoding="utf-8")
    before = caller.read_bytes()

    status, _ = run(project, "upgrade")

    assert status == 0
    assert caller.read_bytes() == before


def test_an_upgrade_never_asks_the_network_which_commit_is_current(project, tmp_path, monkeypatch):
    """The commit comes from the contract, so no `gh` is run to resolve one."""
    calls = tmp_path / "gh-calls"
    stub = tmp_path / "bin" / "gh"
    stub.parent.mkdir()
    stub.write_text(f"#!/bin/sh\necho called >> {calls}\nexit 1\n", encoding="utf-8")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", f"{stub.parent}{os.pathsep}{os.environ['PATH']}")
    for surface_id in CALLERS:
        (project / path_of(surface_id)).unlink()

    status, _ = run(project, "upgrade")

    assert status == 0
    assert not calls.exists()
