"""The label taxonomy a project that chose the `ci` capability is given.

A manifest of the labels the project's automation uses, and a caller that runs the hub's reconciler
to create them on GitHub. The caller is a `Seed` row of the project contract, written once and then
the project's own; the manifest is a block row, Praxion's `baseline:` key over the project's. These tests select the rows from the contract, fill the caller's template with the
contract's own fills and run `praxion-project apply --with ci` in-process over a scratch repository
under `tmp_path`, with the home directory and git configuration stood in for under `tmp_path` too.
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
from _contract_ci import PRAXION_HUB, ci_template_fills  # noqa: E402
from _project_cli import main  # noqa: E402
from _template_doc import installed_text  # noqa: E402

TOOL = c.REPO_ROOT / "scripts" / "praxion-project"
MANIFEST = "ci-labels-manifest"
RECONCILER_CALLER = "ci-labels-reconcile-caller"
INSTALLED_PATHS = {
    MANIFEST: ".github/labels.yml",
    RECONCILER_CALLER: ".github/workflows/labels-reconcile.yml",
}
HUB_RECONCILER = f"{PRAXION_HUB}/.github/workflows/reusable-labels-reconcile.yml"
COMMIT_SHA = re.compile(r"[0-9a-f]{40}")
UNFILLED_PLACEHOLDER = re.compile(r"(?<!\$)\{\{")
THE_TEAMS_OWN = "# the team's own, tuned\n"


def chose_ci() -> c.Answers:
    capabilities = frozenset({c.Capability.CORE, c.Capability.CI})
    return c.Answers(c.Mode.FULL, c.Placement.IN_REPO, capabilities)


def rendered(surface_id: str) -> str:
    template = c.REPO_ROOT / c.row(surface_id).policy.template
    return ci_template_fills()[surface_id](installed_text(template.read_text(encoding="utf-8")))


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


def apply_with_ci(project: Path) -> None:
    """What a person chooses the capability with: the plan decides which files are written."""
    status = main(
        ["apply", "--with", "ci"],
        tool_path=TOOL,
        cwd=project,
        environ={"HOME": os.environ["HOME"]},
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert status == 0


def test_a_project_that_chose_ci_is_given_the_manifest_and_the_reconciler_caller():
    selected = {c.path_of(spec) for spec in c.committed_rows(chose_ci())}

    assert set(INSTALLED_PATHS.values()) <= selected


def test_a_project_that_did_not_choose_ci_is_given_neither():
    selected = {c.path_of(spec) for spec in c.committed_rows(c.CORE_ANSWERS)}

    assert selected.isdisjoint(INSTALLED_PATHS.values())


def test_both_templates_ship_in_the_plugin():
    templates = tuple(c.row(surface_id).policy.template for surface_id in INSTALLED_PATHS)

    assert c.missing_assets(templates, c.REPO_ROOT) == ()


def test_choosing_ci_writes_the_manifest_and_the_caller_to_those_paths(project):
    apply_with_ci(project)

    assert c.missing_skeleton_files(tuple(INSTALLED_PATHS.values()), project) == ()


def test_a_caller_the_project_already_holds_is_never_overwritten(project):
    path = project / INSTALLED_PATHS[RECONCILER_CALLER]
    path.parent.mkdir(parents=True)
    path.write_text(THE_TEAMS_OWN, encoding="utf-8")

    apply_with_ci(project)

    assert path.read_text(encoding="utf-8") == THE_TEAMS_OWN


def test_a_manifest_the_project_already_holds_keeps_its_text_and_gains_the_baseline(project):
    path = project / INSTALLED_PATHS[MANIFEST]
    path.parent.mkdir(parents=True)
    path.write_text(THE_TEAMS_OWN, encoding="utf-8")

    apply_with_ci(project)

    installed = path.read_text(encoding="utf-8")
    assert installed.startswith(THE_TEAMS_OWN)
    assert "baseline:" in installed


def test_the_caller_runs_the_hubs_reconciler_at_a_real_commit():
    """A mutable tag or branch, or a placeholder left unfilled, must never survive in a caller."""
    uses = re.search(rf"uses: {re.escape(HUB_RECONCILER)}@(\S+)", rendered(RECONCILER_CALLER))

    assert uses is not None
    assert COMMIT_SHA.fullmatch(uses.group(1))


@pytest.mark.parametrize("surface_id", INSTALLED_PATHS)
def test_no_rendered_file_keeps_a_placeholder_or_the_maintainer_header(surface_id):
    text = rendered(surface_id)

    assert not UNFILLED_PLACEHOLDER.search(text)
    assert "Delete this comment" not in text


def test_the_installed_caller_is_the_rendered_one(project):
    apply_with_ci(project)

    installed = (project / INSTALLED_PATHS[RECONCILER_CALLER]).read_text(encoding="utf-8")
    assert installed == rendered(RECONCILER_CALLER)
