"""Unit tests for `_contract_tests.py`: the `tests` capability's rows.

The templates are read from this checkout, so the rows are judged against the very bytes Praxion
ships. The classification tests read a scratch repository through the real snapshot reader and
classifier, with a contract built from these rows alone.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import _contract_tests as tests_rows
import _project_surface as surface
import pytest
from _project_answers import Answers
from _project_classify import Render, classify
from _project_contract import Contract
from _project_renders import build_renders
from _project_snapshot import bytes_digest, gather
from _project_stamp import Profile

PLUGIN_ROOT = next(
    parent for parent in Path(__file__).resolve().parents if (parent / tests_rows.BASELINE).is_dir()
)
WITH_TESTS = Answers(
    surface.Mode.FULL,
    surface.Placement.IN_REPO,
    frozenset({surface.Capability.CORE, surface.Capability.TESTS}),
)
WITHOUT_TESTS = Answers(
    surface.Mode.FULL, surface.Placement.IN_REPO, frozenset({surface.Capability.CORE})
)
SIDECAR_WITH_TESTS = Answers(
    surface.Mode.FULL,
    surface.Placement.SIDECAR,
    frozenset({surface.Capability.CORE, surface.Capability.TESTS}),
)
EVERY_FILE = {
    "tests-acceptance-readme": "tests/acceptance/README.md",
    "tests-e2e-readme": "tests/e2e/README.md",
    "tests-declared-deps": "tests/declared-deps.toml",
}


@pytest.fixture(scope="module")
def rows() -> dict[str, surface.SurfaceSpec]:
    return {spec.id: spec for spec in tests_rows.tests_surfaces()}


@pytest.fixture(scope="module")
def contract() -> Contract:
    return Contract(tests_rows.RELEASE, tests_rows.tests_surfaces(), (), "unpinned")


# --- the rows ------------------------------------------------------------------------------


def test_every_file_the_capability_writes_is_a_row(rows):
    assert {spec_id: spec.policy.path for spec_id, spec in rows.items()} == EVERY_FILE


def test_each_row_is_a_committed_asset_seeded_from_a_baseline_that_exists(rows):
    for spec in rows.values():
        assert (spec.scope, spec.klass, spec.capability) == (
            surface.Scope.COMMITTED,
            surface.Klass.ASSET,
            surface.Capability.TESTS,
        )
        assert isinstance(spec.policy, surface.Seed)
        assert spec.policy.template.startswith(f"{tests_rows.BASELINE}/")
        assert (PLUGIN_ROOT / spec.policy.template).is_file(), spec.policy.template


def test_a_seed_is_judged_by_presence_so_a_project_may_edit_what_it_holds(rows):
    assert {surface.legal_states(spec.policy) for spec in rows.values()} == {
        frozenset({surface.Absent, surface.Ok})
    }


def test_the_contract_selects_the_rows_only_for_a_project_that_chose_the_capability(contract):
    chosen = {spec.id for spec in contract.select(WITH_TESTS, Profile.MANAGED)}
    unchosen = {spec.id for spec in contract.select(WITHOUT_TESTS, Profile.MANAGED)}
    sidecar = {spec.id for spec in contract.select(SIDECAR_WITH_TESTS, Profile.MANAGED)}

    assert chosen == set(EVERY_FILE)
    assert unchosen == set()
    assert sidecar == set(EVERY_FILE)


def test_no_row_names_a_release_the_contract_has_not_reached(contract):
    assert {spec.since for spec in contract.surfaces} == {tests_rows.RELEASE}


# --- classified on a scratch repository ------------------------------------------------------


def classified(root: Path, contract: Contract) -> dict[str, str]:
    snapshot = gather(root, contract, plugin_registry=root / "none.json", search_path="")
    renders = build_renders(contract, PLUGIN_ROOT, root / ".git" / "hooks")
    states = classify(snapshot, WITH_TESTS, contract, renders)
    return {surface_id: type(state).__name__ for surface_id, state in states.items()}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    return tmp_path


def write_baselines(root: Path, rows: dict[str, surface.SurfaceSpec]) -> None:
    for spec in rows.values():
        target = root / spec.policy.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((PLUGIN_ROOT / spec.policy.template).read_bytes())


def test_a_project_holding_none_of_the_files_reads_every_row_absent(project, contract):
    assert classified(project, contract) == dict.fromkeys(EVERY_FILE, "Absent")


def test_a_project_holding_every_baseline_reads_every_row_ok(project, contract, rows):
    write_baselines(project, rows)

    assert classified(project, contract) == dict.fromkeys(EVERY_FILE, "Ok")


def test_a_file_the_project_edited_still_reads_ok(project, contract, rows):
    write_baselines(project, rows)
    (project / "tests" / "declared-deps.toml").write_text('schema = 1\n[[dep]]\npath = "x"\n')

    assert classified(project, contract) == dict.fromkeys(EVERY_FILE, "Ok")


def test_an_untouched_copy_of_an_earlier_releases_readme_reads_stale(project, contract, rows):
    write_baselines(project, rows)
    earlier = b"# the README an earlier release seeded\n"
    (project / "tests" / "e2e" / "README.md").write_bytes(earlier)
    renders = dict(build_renders(contract, PLUGIN_ROOT, project / ".git" / "hooks"))
    current = renders["tests-e2e-readme"]
    assert isinstance(current, Render)
    renders["tests-e2e-readme"] = Render(current.current, frozenset({bytes_digest(earlier)}))
    snapshot = gather(project, contract, plugin_registry=project / "none.json", search_path="")

    states = classify(snapshot, WITH_TESTS, contract, renders)

    assert isinstance(states["tests-e2e-readme"], surface.Stale)
    assert isinstance(states["tests-acceptance-readme"], surface.Ok)
