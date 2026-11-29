"""Unit tests for `_contract_quality.py`: the `quality` capability's rows.

The templates are read from this checkout, so the rows are judged against the very bytes Praxion
ships. The classification tests read a scratch repository through the real snapshot reader,
classifier and planner, with a contract built from these rows alone.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import _contract_quality as quality_rows
import _project_surface as surface
import pytest
from _contract_quality import Stack
from _contract_version import CONTRACT_VERSION
from _project_answers import Answers
from _project_apply import apply_committed, template_reader
from _project_classify import classify
from _project_cli import main
from _project_contract import Contract, load_contract
from _project_plan import ActionVerb, Command, build
from _project_renders import build_renders
from _project_snapshot import gather
from _project_stamp import Profile
from _template_doc import installed_text

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / quality_rows.PROJECT_BASELINE).is_dir()
)
WITH_QUALITY = Answers(
    surface.Mode.FULL,
    surface.Placement.IN_REPO,
    frozenset({surface.Capability.CORE, surface.Capability.QUALITY}),
)
WITHOUT_QUALITY = Answers(
    surface.Mode.FULL, surface.Placement.IN_REPO, frozenset({surface.Capability.CORE})
)
UNIVERSAL = {"quality-editorconfig": ".editorconfig"}
FILES_BY_STACK = {
    Stack.PYTHON: {},
    Stack.GO: {},
    Stack.RUST: {
        "quality-rustfmt": "rustfmt.toml",
        "quality-rust-toolchain": "rust-toolchain.toml",
    },
    Stack.JS_TS: {"quality-biome": "biome.json", "quality-tsconfig": "tsconfig.json"},
    Stack.JS_TS_FRAMEWORK: {
        "quality-eslint": "eslint.config.mjs",
        "quality-prettier": ".prettierrc.json",
        "quality-tsconfig": "tsconfig.json",
    },
}


def paths_by_id(specs: tuple[surface.SurfaceSpec, ...]) -> dict[str, str]:
    return {spec.id: spec.policy.path for spec in specs}


def contract_of(stack: Stack | None) -> Contract:
    stacks = () if stack is None else (stack,)
    return Contract(CONTRACT_VERSION, quality_rows.quality_surfaces(stacks), (), "unpinned")


# --- the rows ------------------------------------------------------------------------------


def test_a_project_with_no_stack_gets_the_universal_files_only():
    assert paths_by_id(quality_rows.quality_surfaces()) == UNIVERSAL


@pytest.mark.parametrize("stack", list(Stack))
def test_a_stack_adds_the_files_of_its_own_to_the_universal_ones(stack):
    assert paths_by_id(quality_rows.quality_surfaces([stack])) == {
        **UNIVERSAL,
        **FILES_BY_STACK[stack],
    }


def test_two_stacks_that_share_a_file_hold_it_as_one_row():
    specs = quality_rows.quality_surfaces([Stack.JS_TS, Stack.JS_TS_FRAMEWORK])

    assert [spec.id for spec in specs].count("quality-tsconfig") == 1


@pytest.mark.parametrize("stack", list(Stack))
def test_each_row_is_a_committed_asset_copied_whole_from_a_baseline_that_exists(stack):
    for spec in quality_rows.quality_surfaces([stack]):
        assert (spec.scope, spec.klass, spec.capability) == (
            surface.Scope.COMMITTED,
            surface.Klass.ASSET,
            surface.Capability.QUALITY,
        )
        assert isinstance(spec.policy, surface.CreateIfAbsent)
        assert (PLUGIN_ROOT / spec.policy.template).is_file(), spec.policy.template


def test_the_contract_selects_the_rows_only_for_a_project_that_chose_the_capability():
    contract = contract_of(Stack.RUST)
    chosen = {spec.id for spec in contract.select(WITH_QUALITY, Profile.MANAGED)}
    unchosen = {spec.id for spec in contract.select(WITHOUT_QUALITY, Profile.MANAGED)}

    assert chosen == set(UNIVERSAL) | set(FILES_BY_STACK[Stack.RUST])
    assert unchosen == set()


def test_no_row_names_a_release_the_contract_has_not_reached():
    specs = quality_rows.quality_surfaces(list(Stack))

    assert {spec.since for spec in specs} == {quality_rows.RELEASE}


# --- classified on a scratch repository ------------------------------------------------------


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    return tmp_path


def snapshot_of(root: Path, contract: Contract):
    return gather(root, contract, plugin_registry=root / "none.json", search_path="")


def classified(root: Path, contract: Contract) -> dict[str, str]:
    renders = build_renders(contract, PLUGIN_ROOT, root / ".git" / "hooks")
    states = classify(snapshot_of(root, contract), WITH_QUALITY, contract, renders)
    return {surface_id: type(state).__name__ for surface_id, state in states.items()}


def write_baselines(root: Path, contract: Contract) -> None:
    for spec in contract.surfaces:
        target = root / spec.policy.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            installed_text((PLUGIN_ROOT / spec.policy.template).read_text(encoding="utf-8"))
        )


@pytest.mark.parametrize("stack", list(Stack))
def test_a_project_of_a_stack_holding_none_of_its_files_reads_every_row_absent(project, stack):
    contract = contract_of(stack)

    assert classified(project, contract) == dict.fromkeys(
        {**UNIVERSAL, **FILES_BY_STACK[stack]}, "Absent"
    )


@pytest.mark.parametrize("stack", list(Stack))
def test_a_project_of_a_stack_holding_every_baseline_reads_every_row_ok(project, stack):
    contract = contract_of(stack)
    write_baselines(project, contract)

    assert classified(project, contract) == dict.fromkeys(
        {**UNIVERSAL, **FILES_BY_STACK[stack]}, "Ok"
    )


def test_a_first_setup_keeps_a_project_config_in_the_place_and_records_the_keep(project):
    contract = contract_of(Stack.JS_TS)
    own = project / "biome.json"
    own.write_text('{"linter": {"enabled": false}}\n')
    before = own.read_bytes()
    renders = build_renders(contract, PLUGIN_ROOT, project / ".git" / "hooks")

    plan = build(Command.APPLY, snapshot_of(project, contract), WITH_QUALITY, contract, renders)
    apply_committed(plan, contract, project, template_reader(PLUGIN_ROOT))

    assert classified(project, contract)["quality-biome"] == "Modified"
    assert {action.surface_id: action.verb for action in plan.actions}["quality-biome"] is (
        ActionVerb.KEEP
    )
    assert own.read_bytes() == before
    assert (project / ".editorconfig").is_file()
    assert (project / "tsconfig.json").is_file()


# --- the project's stacks select the stack rows ------------------------------------------------

# A manifest that shows each stack.
MANIFESTS = {
    Stack.PYTHON: {"pyproject.toml": "[project]\nname = 'app'\n"},
    Stack.JS_TS: {"package.json": json.dumps({"dependencies": {"lodash": "4"}})},
    Stack.JS_TS_FRAMEWORK: {"package.json": json.dumps({"devDependencies": {"react": "19"}})},
    Stack.RUST: {"Cargo.toml": "[package]\nname = 'app'\n"},
    Stack.GO: {"go.mod": "module app\n"},
}
EVERY_STACK_FILE = {path for files in FILES_BY_STACK.values() for path in files.values()}


def holding(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (root / name).write_text(text)
    return root


@pytest.mark.parametrize("stack", list(Stack))
def test_the_manifest_of_a_stack_shows_that_stack_alone(project, stack):
    assert quality_rows.detect_stacks(holding(project, MANIFESTS[stack])) == {stack}


def test_a_package_json_no_reader_accepts_shows_plain_js_ts(project):
    assert quality_rows.detect_stacks(holding(project, {"package.json": "{"})) == {Stack.JS_TS}


def test_a_project_with_no_manifest_shows_no_stack(project):
    assert quality_rows.detect_stacks(project) == frozenset()


@pytest.mark.parametrize("stack", list(Stack))
def test_the_loaded_contract_selects_only_the_stack_rows_of_the_projects_own_stack(stack):
    bound = load_contract(PLUGIN_ROOT).for_stacks({stack})
    selected = {spec.id for spec in bound.select(WITH_QUALITY, Profile.MANAGED)}

    assert {surface_id for surface_id in selected if surface_id.startswith("quality-")} == (
        set(UNIVERSAL) | set(FILES_BY_STACK[stack])
    )


def run_apply_with_quality(root: Path) -> int:
    return main(
        ["apply", "--with", "quality"],
        tool_path=PLUGIN_ROOT / "scripts" / "praxion-project",
        cwd=root,
        environ={"HOME": str(root)},
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )


@pytest.mark.parametrize("stack", list(Stack))
def test_apply_with_quality_writes_the_files_of_the_projects_own_stack_alone(project, stack):
    holding(project, MANIFESTS[stack])

    run_apply_with_quality(project)

    assert {path for path in EVERY_STACK_FILE if (project / path).is_file()} == set(
        FILES_BY_STACK[stack].values()
    )
    assert (project / ".editorconfig").is_file()
