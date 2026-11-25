"""Unit tests for `_contract_ci.py`: the `ci` capability's rows and the hub revision they pin.

The templates are read from this checkout, so the callers are rendered from the very bytes
Praxion ships. The end-to-end test runs `praxion-project apply` on a scratch repository.
"""

from __future__ import annotations

import io
import re
import subprocess
from pathlib import Path

import _contract_ci as ci_rows
import _project_surface as surface
import pytest
from _project_answers import Answers
from _project_cli import main
from _project_contract import Contract
from _project_stamp import Profile
from _template_doc import installed_text

PLUGIN_ROOT = next(
    parent for parent in Path(__file__).resolve().parents if (parent / ci_rows.CI_AUTOFIX).is_dir()
)
FORTY_HEX = re.compile(r"[0-9a-f]{40}")
OTHER_SHA = "0123456789abcdef0123456789abcdef01234567"
CALLERS = {
    "ci-autofix-caller": "reusable-ci-autofix.yml",
    "ci-cross-model-review-caller": "reusable-cross-model-review.yml",
    "ci-labels-reconcile-caller": "reusable-labels-reconcile.yml",
}
EVERY_FILE = {
    "ci-autofix-caller": ".github/workflows/ci-autofix.yml",
    "ci-autofix-policy": ".github/autofix-policy.yml",
    "ci-cross-model-review-caller": ".github/workflows/cross-model-review.yml",
    "ci-labels-manifest": ".github/labels.yml",
    "ci-labels-reconcile-caller": ".github/workflows/labels-reconcile.yml",
}


def with_ci(placement: surface.Placement = surface.Placement.IN_REPO) -> Answers:
    return Answers(
        surface.Mode.FULL, placement, frozenset({surface.Capability.CORE, surface.Capability.CI})
    )


def rendered(surface_id: str, hub_sha: str = ci_rows.HUB_SHA) -> str:
    template = {row[0]: row[2] for row in ci_rows.SEEDED_FILES}[surface_id]
    text = installed_text((PLUGIN_ROOT / template).read_text(encoding="utf-8"))
    return ci_rows.ci_template_fills(hub_sha)[surface_id](text)


# --- the pinned hub ------------------------------------------------------------------------


def test_the_hub_sha_is_a_full_forty_hex_commit():
    assert FORTY_HEX.fullmatch(ci_rows.HUB_SHA)


def hub_commit_is_here() -> bool:
    found = subprocess.run(
        ["git", "-C", str(PLUGIN_ROOT), "cat-file", "-e", f"{ci_rows.HUB_SHA}^{{commit}}"],
        capture_output=True,
    )
    return found.returncode == 0


@pytest.mark.skipif(
    not hub_commit_is_here(), reason="this clone does not hold the pinned hub commit"
)
@pytest.mark.parametrize("workflow", ci_rows.HUB_WORKFLOWS)
def test_each_hub_workflow_a_caller_names_exists_at_the_pinned_commit(workflow):
    found = subprocess.run(
        ["git", "-C", str(PLUGIN_ROOT), "cat-file", "-e", f"{ci_rows.HUB_SHA}:{workflow}"],
        capture_output=True,
    )

    assert found.returncode == 0, f"{workflow} is not in the hub at {ci_rows.HUB_SHA}"


def test_every_workflow_a_caller_names_is_a_pinned_hub_workflow():
    named = {f".github/workflows/{workflow}" for workflow in CALLERS.values()}

    assert named == set(ci_rows.HUB_WORKFLOWS)


# --- the rows ------------------------------------------------------------------------------


def test_every_file_the_capability_writes_is_an_in_repo_seed():
    files = {
        spec.id: spec for spec in ci_rows.ci_surfaces() if isinstance(spec.policy, surface.Seed)
    }

    assert {surface_id: spec.policy.path for surface_id, spec in files.items()} == EVERY_FILE
    assert {spec.placements for spec in files.values()} == {frozenset({surface.Placement.IN_REPO})}


def test_the_labels_on_github_are_a_remote_row_never_planned():
    contract = Contract(ci_rows.RELEASE, ci_rows.ci_surfaces(), (), "unpinned")
    remote = [spec for spec in contract.surfaces if isinstance(spec.policy, surface.Remote)]

    assert [spec.id for spec in remote] == ["ci-github-labels"]
    assert surface.legal_states(remote[0].policy) == frozenset()


def test_the_contract_selects_the_rows_only_in_repo_for_a_project_that_chose_ci():
    contract = Contract(ci_rows.RELEASE, ci_rows.ci_surfaces(), (), "unpinned")
    sidecar = contract.select(with_ci(surface.Placement.SIDECAR), Profile.MANAGED)

    assert {spec.id for spec in contract.select(with_ci(), Profile.MANAGED)} == {
        *EVERY_FILE,
        "ci-github-labels",
    }
    assert sidecar == ()


# --- the renders ---------------------------------------------------------------------------


@pytest.mark.parametrize(("surface_id", "workflow"), CALLERS.items())
def test_each_caller_runs_its_hub_workflow_at_the_pinned_sha(surface_id, workflow):
    uses = f"uses: {ci_rows.PRAXION_HUB}/.github/workflows/{workflow}@{ci_rows.HUB_SHA}"

    assert uses in rendered(surface_id)


def test_a_given_hub_sha_is_the_one_every_caller_pins():
    texts = [rendered(surface_id, OTHER_SHA) for surface_id in CALLERS]

    assert all(f"@{OTHER_SHA}" in text and ci_rows.HUB_SHA not in text for text in texts)


def test_the_autofix_caller_watches_the_test_workflow():
    assert 'workflows: ["Test"]' in rendered("ci-autofix-caller")


@pytest.mark.parametrize("surface_id", list(EVERY_FILE))
def test_no_render_keeps_a_placeholder_or_the_maintainer_header(surface_id):
    text = rendered(surface_id)

    assert not re.search(r"(?<!\$)\{\{", text)
    assert "Delete this comment" not in text


def test_a_placeholder_left_unfilled_is_refused():
    with pytest.raises(ValueError, match=r"\{\{HUB_SHA\}\}"):
        ci_rows.fill("uses: hub@{{HUB_SHA}}\nrun: ${{ github.token }}\n", {})


def test_a_github_expression_is_not_a_placeholder():
    text = "token: ${{ secrets.TOKEN }}\n"

    assert ci_rows.fill(text, {}) == text


# --- end to end ----------------------------------------------------------------------------


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    return tmp_path


def test_apply_with_ci_writes_every_caller_pinned_to_the_contracts_sha(project):
    main(
        ["apply", "--with", "ci"],
        tool_path=PLUGIN_ROOT / "scripts" / "praxion-project",
        cwd=project,
        environ={"HOME": str(project)},
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )

    assert {path for path in EVERY_FILE.values() if (project / path).is_file()} == set(
        EVERY_FILE.values()
    )
    assert f"@{ci_rows.HUB_SHA}" in (project / EVERY_FILE["ci-autofix-caller"]).read_text()
