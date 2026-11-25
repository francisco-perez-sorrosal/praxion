"""Unit tests for `_contract_tests.py`: the `tests` capability's rows.

The templates are read from this checkout, so the rows are judged against the very bytes Praxion
ships. The classification tests read a scratch repository through the real snapshot reader and
classifier, with a contract built from these rows alone.
"""

from __future__ import annotations

import io
import re
import subprocess
from pathlib import Path

import _contract_tests as tests_rows
import _project_cli
import _project_surface as surface
import pytest
from _contract_quality import Stack
from _project_answers import Answers
from _project_classify import Render, classify
from _project_contract import Contract
from _project_renders import build_renders
from _project_snapshot import bytes_digest, gather
from _project_stamp import Profile
from _template_doc import installed_text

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
WORKFLOWS = {
    "tests-workflow": ".github/workflows/test.yml",
    "tests-scheduled-workflow": ".github/workflows/test-scheduled.yml",
}


@pytest.fixture(scope="module")
def rows() -> dict[str, surface.SurfaceSpec]:
    return {spec.id: spec for spec in tests_rows.tests_surfaces()}


@pytest.fixture(scope="module")
def contract() -> Contract:
    return Contract(
        tests_rows.RELEASE,
        tests_rows.tests_surfaces(),
        (),
        "unpinned",
        stack_conditions=tests_rows.stack_conditions(),
    )


# --- the rows ------------------------------------------------------------------------------


def test_every_file_the_capability_writes_is_a_row(rows):
    assert {spec_id: spec.policy.path for spec_id, spec in rows.items()} == {
        **EVERY_FILE,
        **WORKFLOWS,
    }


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


# --- the workflows are kept for the stacks of their blocks -----------------------------------


@pytest.mark.parametrize(
    ("stacks", "expected"),
    [
        ({Stack.PYTHON}, set(WORKFLOWS)),
        ({Stack.JS_TS_FRAMEWORK}, set(WORKFLOWS)),
        ({Stack.RUST}, {"tests-workflow"}),
        ({Stack.GO}, set()),
    ],
)
def test_a_workflow_is_selected_only_for_a_stack_it_holds_a_block_of(contract, stacks, expected):
    selected = {spec.id for spec in contract.for_stacks(stacks).select(WITH_TESTS, Profile.MANAGED)}

    assert selected - set(EVERY_FILE) == expected


def test_a_sidecar_project_gets_no_workflow(contract):
    bound = contract.for_stacks({Stack.PYTHON})

    assert {spec.id for spec in bound.select(SIDECAR_WITH_TESTS, Profile.MANAGED)} == set(
        EVERY_FILE
    )


def facts(*stacks: Stack, floor: int = 80) -> tests_rows.SuiteFacts:
    return tests_rows.SuiteFacts(frozenset(stacks), tests_rows.Layout.MIRRORED, "trunk", floor)


def workflow_template(name: str) -> str:
    return installed_text((PLUGIN_ROOT / tests_rows.BASELINE / name).read_text(encoding="utf-8"))


def test_a_python_projects_workflow_keeps_the_python_block_with_its_runner_and_floor():
    text = tests_rows.render_workflow(
        workflow_template("test.yml.tmpl"), facts(Stack.PYTHON, floor=73)
    )

    assert "test-python:" in text
    assert "uv run pytest" in text
    assert "--cov-fail-under=73" in text
    assert "test-js:" not in text
    assert "test-rust:" not in text


def test_a_two_stack_workflow_runs_each_stacks_own_suite():
    text = tests_rows.render_workflow(
        workflow_template("test.yml.tmpl"), facts(Stack.JS_TS, Stack.RUST)
    )

    assert "npx vitest run" in text
    assert "cargo test --workspace" in text
    assert "test-python:" not in text


def test_the_scheduled_workflow_fetches_the_audit_from_the_pinned_hub():
    text = tests_rows.render_workflow(
        workflow_template("test-scheduled.yml.tmpl"), facts(Stack.PYTHON)
    )

    assert f'ref: "{tests_rows.HUB_SHA}"' in text
    assert not re.search(r"(?<!\$)\{\{", text)


@pytest.mark.parametrize(("template", "blocks"), [(row[2], row[3]) for row in tests_rows.WORKFLOWS])
def test_the_blocks_a_workflow_declares_are_the_ones_its_template_marks(template, blocks):
    _, marked_blocks = tests_rows._split_blocks(workflow_template(template))

    assert [name for name, _ in marked_blocks] == list(blocks)


def test_a_workflow_with_no_block_of_the_projects_stacks_is_refused():
    with pytest.raises(ValueError, match="no block"):
        tests_rows.render_workflow(workflow_template("test-scheduled.yml.tmpl"), facts(Stack.RUST))


def test_the_testing_block_is_filled_from_the_projects_facts():
    block = (PLUGIN_ROOT / "claude" / "canonical-blocks" / "testing.md").read_text(encoding="utf-8")

    text = tests_rows.render_testing_block(block, facts(Stack.PYTHON, Stack.GO))

    assert "`mirrored`: `src/core.py` is tested by `tests/test_core.py`" in text
    assert "--changed-from trunk" in text
    assert "`uv run pytest; go test ./...`" in text
    assert not re.search(r"<(layout|source file|test file|base branch|full run)>", text)


# --- what the fills read from a project ----------------------------------------------------


def tracked(root: Path, *paths: str) -> Path:
    for path in paths:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text("x\n")
    subprocess.run(["git", "-C", str(root), "add", "."], check=True, capture_output=True)
    return root


def read(root: Path, *, new_project: bool = False) -> tests_rows.SuiteFacts:
    return tests_rows.read_test_facts(root, frozenset({Stack.PYTHON}), new_project=new_project)


def test_a_new_project_starts_at_the_ratchet_floor(project):
    assert read(project, new_project=True).coverage_floor == 80


@pytest.mark.parametrize(
    ("rate", "floor"), [("0.8739", 87), ("0.29", 29), ("0.58", 58), ("1", 100)]
)
def test_an_existing_projects_floor_is_its_measured_line_rate_rounded_down(project, rate, floor):
    (project / "coverage.xml").write_text(f'<coverage line-rate="{rate}"></coverage>\n')

    assert read(project).coverage_floor == floor


def test_an_existing_project_with_no_coverage_report_has_no_floor(project):
    assert read(project).coverage_floor == 0


@pytest.mark.parametrize(
    "report",
    [
        "<coverage",
        "<coverage></coverage>",
        *(f'<coverage line-rate="{rate}"/>' for rate in ("x", "inf", "nan", "1.5", "-0.2")),
        *(
            f'<?xml version="1.0" encoding="{name}"?><coverage line-rate="0.5"/>'
            for name in ("euc-jp", "bogus")
        ),
    ],
)
def test_an_existing_project_whose_report_measured_nothing_readable_has_no_floor(project, report):
    (project / "coverage.xml").write_text(report)

    assert read(project).coverage_floor == 0


@pytest.mark.parametrize(
    ("paths", "layout"),
    [
        ((), tests_rows.Layout.MIRRORED),
        (("src/core.py", "tests/test_core.py"), tests_rows.Layout.MIRRORED),
        (("app/core.py", "app/test_core.py"), tests_rows.Layout.CO_LOCATED),
    ],
)
def test_the_layout_is_read_from_where_the_tests_live(project, paths, layout):
    assert read(tracked(project, *paths)).layout is layout


def test_a_repository_whose_remote_names_no_default_branch_uses_main(project):
    assert read(project).base_branch == "main"


# --- end to end ----------------------------------------------------------------------------


def run_apply_with_tests(root: Path) -> int:
    (root / "pyproject.toml").write_text("[project]\nname = 'app'\n")
    return _project_cli.main(
        ["apply", "--with", "tests"],
        tool_path=PLUGIN_ROOT / "scripts" / "praxion-project",
        cwd=root,
        environ={"HOME": str(root)},
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )


def test_apply_with_tests_writes_the_workflows_and_the_block_filled_from_the_project(project):
    assert run_apply_with_tests(project) == 0

    for path in WORKFLOWS.values():
        assert not re.search(r"(?<!\$)\{\{", (project / path).read_text())
    assert "uv run pytest" in (project / WORKFLOWS["tests-workflow"]).read_text()
    instructions = (project / "CLAUDE.md").read_text()
    assert "`mirrored`: `src/core.py` is tested by `tests/test_core.py`" in instructions
    assert not re.search(r"<(layout|source file|test file|base branch|full run)>", instructions)


def test_apply_with_a_render_that_leaves_a_placeholder_writes_no_workflow(project, monkeypatch):
    monkeypatch.setattr(tests_rows, "FULL_TEST_COMMAND", "{{NO_SUCH_PLACEHOLDER}}")

    assert run_apply_with_tests(project) != 0

    assert not any((project / path).exists() for path in WORKFLOWS.values())
