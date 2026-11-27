"""The self-healing CI a project that chose the `ci` capability is given.

The callers are thin workflows that run a reusable workflow of the Praxion hub at a pinned commit;
the policy is the project's own to tune. They are `Seed` rows of the project contract, so these
tests select them from the contract, fill their templates with the contract's own fills and run
`praxion-project apply --with ci` in-process over a scratch repository under `tmp_path`, with the
home directory and git configuration stood in for under `tmp_path` too.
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

CALLER_WORKFLOWS = {
    "ci-autofix-caller": "reusable-ci-autofix.yml",
    "ci-cross-model-review-caller": "reusable-cross-model-review.yml",
}
INSTALLED_PATHS = {
    "ci-autofix-caller": ".github/workflows/ci-autofix.yml",
    "ci-autofix-policy": ".github/autofix-policy.yml",
    "ci-cross-model-review-caller": ".github/workflows/cross-model-review.yml",
}
COMMIT_SHA = re.compile(r"[0-9a-f]{40}")
UNFILLED_PLACEHOLDER = re.compile(r"(?<!\$)\{\{")
POLICY_SURFACES_READ_BY_THE_HUB = ("pr_checks", "dependabot", "fork_prs")
THE_TEAMS_OWN = "# the team's own, tuned\n"


def chose_ci() -> c.Answers:
    return c.Answers(
        c.Mode.FULL, c.Placement.IN_REPO, frozenset({c.Capability.CORE, c.Capability.CI})
    )


def rows(*surface_ids: str) -> tuple[c.SurfaceSpec, ...]:
    return tuple(c.row(surface_id) for surface_id in surface_ids)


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


def test_a_project_that_chose_ci_is_given_the_callers_and_the_policy_under_dot_github():
    selected = {c.path_of(spec) for spec in c.committed_rows(chose_ci())}

    assert set(INSTALLED_PATHS.values()) <= selected


def test_a_project_that_did_not_choose_ci_is_given_none_of_them():
    selected = {c.path_of(spec) for spec in c.committed_rows(c.CORE_ANSWERS)}

    assert selected.isdisjoint(INSTALLED_PATHS.values())


def test_every_template_the_ci_rows_install_from_ships_in_the_plugin():
    ci_templates = tuple(c.row(surface_id).policy.template for surface_id in INSTALLED_PATHS)

    assert c.missing_assets(ci_templates, c.REPO_ROOT) == ()


def test_choosing_ci_writes_the_callers_and_the_policy_to_those_paths(project):
    apply_with_ci(project)

    assert c.missing_skeleton_files(tuple(INSTALLED_PATHS.values()), project) == ()


@pytest.mark.parametrize("surface_id", INSTALLED_PATHS)
def test_a_file_the_project_already_holds_is_never_overwritten(project, surface_id):
    path = project / INSTALLED_PATHS[surface_id]
    path.parent.mkdir(parents=True)
    path.write_text(THE_TEAMS_OWN, encoding="utf-8")

    apply_with_ci(project)

    assert path.read_text(encoding="utf-8") == THE_TEAMS_OWN


def test_the_installed_caller_is_pinned_to_the_contracts_commit(project):
    apply_with_ci(project)

    installed = (project / INSTALLED_PATHS["ci-autofix-caller"]).read_text(encoding="utf-8")
    assert installed == rendered("ci-autofix-caller")


@pytest.mark.parametrize(("surface_id", "workflow"), CALLER_WORKFLOWS.items())
def test_a_caller_runs_its_hub_workflow_at_a_real_commit(surface_id, workflow):
    """A mutable tag or branch, or a placeholder left unfilled, must never survive in a caller."""
    uses = re.search(
        rf"uses: {re.escape(PRAXION_HUB)}/.github/workflows/{workflow}@(\S+)", rendered(surface_id)
    )

    assert uses is not None
    assert COMMIT_SHA.fullmatch(uses.group(1))


@pytest.mark.parametrize("surface_id", INSTALLED_PATHS)
def test_no_rendered_file_keeps_a_placeholder_or_the_maintainer_header(surface_id):
    text = rendered(surface_id)

    assert not UNFILLED_PLACEHOLDER.search(text)
    assert "Delete this comment" not in text


def test_the_policy_names_the_workflow_the_autofix_caller_watches():
    assert 'workflows: ["Test"]' in rendered("ci-autofix-caller")
    assert "watched_workflows: [Test]" in rendered("ci-autofix-policy")


@pytest.mark.parametrize("surface", POLICY_SURFACES_READ_BY_THE_HUB)
def test_the_policy_describes_each_surface_the_hub_reads_as_live(surface):
    line = re.search(rf"^\s*{surface}:.*$", rendered("ci-autofix-policy"), re.MULTILINE)

    assert line is not None
    assert re.search("live", line.group(0), re.IGNORECASE)


def test_the_policy_no_longer_calls_a_live_surface_reserved():
    assert "reserved, not yet read by the hub" not in rendered("ci-autofix-policy")
