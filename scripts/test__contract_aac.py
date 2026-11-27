"""Unit tests for `_contract_aac.py`: the `aac` capability's rows and its part of the commit gate.

The templates are read from this checkout, so the rows are judged against the very bytes Praxion
ships. The classification tests read a scratch repository through the real snapshot reader,
classifier and planner. The block is run for real, inside the gate the writer composes, in a
scratch repository whose checkers are stand-ins that record whether they ran; the end-to-end tests
drive the real command in-process.
"""

from __future__ import annotations

import io
import json
import os
import shlex
import subprocess
from pathlib import Path

import _contract_aac as aac
import _hook_composition
import _project_surface as surface
import pytest
from _project_answers import Answers
from _project_classify import classify
from _project_cli import main
from _project_contract import load_contract
from _project_renders import build_renders, read_past_digests
from _project_snapshot import gather
from _project_stamp import Profile
from _template_doc import installed_text

PLUGIN_ROOT = next(
    parent for parent in Path(__file__).resolve().parents if (parent / aac.AAC_TEMPLATES).is_dir()
)
TOOL = Path(__file__).resolve().parent / "praxion-project"
BASE_GATE = PLUGIN_ROOT / "scripts" / "assets" / _hook_composition.PRECOMMIT_STEP_TEMPLATE
AAC_CHECKER = "scripts/check_aac_golden_rule.py"
ID_CHECKER = "scripts/check_id_citation_discipline.py"
ARCH_CHECKER = "scripts/check_architecture_projection.py"
RAN_MARKER = "aac-checker-ran"
FITNESS_PATHS = {
    "aac-fitness-import-linter": "fitness/import-linter.cfg",
    "aac-fitness-readme": "fitness/README.md",
    "aac-fitness-conftest": "fitness/tests/conftest.py",
    "aac-fitness-meta-citation": "fitness/tests/test_meta_citation.py",
    "aac-fitness-starter": "fitness/tests/test_starter.py",
}
GATE_ROW = "hook-pre-commit-aac"
KIT_ROWS = {"aac-diagram-kit", "aac-architecture-workflow"}
NAMESPACE_ROW = "aac-workflow-namespace"
PLUGIN_NAMESPACE = "praxion"
RETIRED_NAMESPACE = "i-am"
BLOCK_D_FRAGMENT = "precommit-block-d.sh.frag"
WORKFLOW_TEMPLATE = "architecture.yml.tmpl"
WORKFLOW_PATH = ".github/workflows/architecture.yml"
WITH_AAC = Answers(
    surface.Mode.FULL,
    surface.Placement.IN_REPO,
    frozenset({surface.Capability.CORE, surface.Capability.AAC}),
)
WITHOUT_AAC = Answers(
    surface.Mode.FULL, surface.Placement.IN_REPO, frozenset({surface.Capability.CORE})
)


# --- the rows -----------------------------------------------------------------------------


def test_the_fitness_files_are_committed_seeds_copied_whole_from_templates_that_exist():
    files = [spec for spec in aac.aac_surfaces() if spec.id in FITNESS_PATHS]

    assert {spec.id: spec.policy.path for spec in files} == FITNESS_PATHS
    for spec in files:
        assert (spec.scope, spec.klass, spec.capability) == (
            surface.Scope.COMMITTED,
            surface.Klass.ASSET,
            surface.Capability.AAC,
        )
        assert isinstance(spec.policy, surface.Seed)
        assert (PLUGIN_ROOT / spec.policy.template).is_file(), spec.policy.template


def test_the_golden_rule_check_is_one_local_row_for_its_block_in_the_composed_commit_gate():
    (row,) = [spec for spec in aac.aac_surfaces() if spec.id == GATE_ROW]

    assert row.capability is surface.Capability.AAC
    assert (row.scope, row.klass) == (surface.Scope.LOCAL, surface.Klass.MACHINERY)
    assert row.policy == surface.HookBlock("pre-commit", "aac")


def test_the_contract_selects_the_rows_only_for_a_project_that_chose_the_capability():
    contract = load_contract(PLUGIN_ROOT)
    chosen = {spec.id for spec in contract.select(WITH_AAC, Profile.MANAGED)}
    unchosen = {spec.id for spec in contract.select(WITHOUT_AAC, Profile.MANAGED)}

    assert chosen - unchosen == {*FITNESS_PATHS, GATE_ROW, *KIT_ROWS, NAMESPACE_ROW}


def test_the_diagram_kit_and_its_workflow_are_installed_and_checked_by_the_kit_installer():
    rows = {spec.id: spec for spec in aac.aac_surfaces() if spec.id in KIT_ROWS}
    sidecar = Answers(surface.Mode.FULL, surface.Placement.SIDECAR, WITH_AAC.capabilities)
    selected = {spec.id for spec in load_contract(PLUGIN_ROOT).select(sidecar, Profile.MANAGED)}

    assert {spec.policy for spec in rows.values()} == {
        surface.External(
            installer="python3 scripts/install_diagram_kit.py --project-root {project}",
            check="python3 scripts/install_diagram_kit.py --project-root {project} --dry-run",
        )
    }
    assert (PLUGIN_ROOT / "scripts/install_diagram_kit.py").is_file()
    assert KIT_ROWS & selected == {"aac-diagram-kit"}


def test_the_workflow_namespace_is_repaired_by_the_reconciler_in_the_projects_repository_only():
    (row,) = [spec for spec in aac.aac_surfaces() if spec.id == NAMESPACE_ROW]
    sidecar = Answers(surface.Mode.FULL, surface.Placement.SIDECAR, WITH_AAC.capabilities)
    selected = {spec.id for spec in load_contract(PLUGIN_ROOT).select(sidecar, Profile.MANAGED)}

    command = "python3 scripts/reconcile_aac_surfaces.py --plugin-root . --repo-root {project}"
    assert row.policy == surface.External(
        installer=f"{command} --surface workflow --no-stage --mode apply",
        check=f"{command} --surface workflow --no-stage --mode check",
    )
    assert (PLUGIN_ROOT / "scripts/reconcile_aac_surfaces.py").is_file()
    assert (row.scope, row.klass) == (surface.Scope.COMMITTED, surface.Klass.MACHINERY)
    assert NAMESPACE_ROW not in selected


def test_no_row_names_a_release_the_contract_has_not_reached():
    assert {spec.since for spec in aac.aac_surfaces()} == {aac.RELEASE}


def test_the_contract_history_holds_what_earlier_releases_gave_each_fitness_row():
    past = read_past_digests(PLUGIN_ROOT).templates

    assert all(past.get(surface_id) for surface_id in FITNESS_PATHS)


def test_the_template_that_documents_itself_for_maintainers_installs_without_that_header():
    template = (PLUGIN_ROOT / aac.AAC_TEMPLATES / "fitness-import-linter.cfg.tmpl").read_text()

    installed = installed_text(template)

    assert "template-doc" not in installed
    assert installed.startswith("# import-linter.cfg")
    assert "{{YOUR_ROOT_PACKAGE}}" in installed


# --- classified on a scratch repository ------------------------------------------------------


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    return tmp_path


def classified(root: Path) -> dict[str, str]:
    contract = load_contract(PLUGIN_ROOT)
    snapshot = gather(root, contract, plugin_registry=root / "none.json", search_path="")
    renders = build_renders(contract, PLUGIN_ROOT, root / ".git" / "hooks")
    states = classify(snapshot, WITH_AAC, contract, renders)
    return {surface_id: type(state).__name__ for surface_id, state in states.items()}


def test_a_project_holding_none_of_the_files_reads_every_fitness_row_absent(project):
    states = classified(project)

    assert {states[surface_id] for surface_id in FITNESS_PATHS} == {"Absent"}


def test_a_project_holding_every_baseline_reads_every_fitness_row_ok(project):
    for spec in aac.aac_surfaces():
        if spec.id not in FITNESS_PATHS:
            continue
        target = project / spec.policy.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            installed_text((PLUGIN_ROOT / spec.policy.template).read_text(encoding="utf-8"))
        )

    states = classified(project)

    assert {states[surface_id] for surface_id in FITNESS_PATHS} == {"Ok"}


def test_applying_writes_the_fitness_scaffold_and_leaves_a_contract_the_project_edited_alone(
    project,
):
    own = project / "fitness" / "import-linter.cfg"
    own.parent.mkdir()
    own.write_text("[importlinter]\nroot_packages = mine\n")

    run(project, "apply", "--with", "aac")

    assert own.read_text() == "[importlinter]\nroot_packages = mine\n"
    assert classified(project)["aac-fitness-import-linter"] == "Ok"
    for path in FITNESS_PATHS.values():
        assert (project / path).is_file(), path
    assert "template-doc" not in (project / "fitness" / "README.md").read_text()


# --- the block text ------------------------------------------------------------------------


def test_the_contract_carries_the_block_body_its_row_names():
    contract = load_contract(PLUGIN_ROOT)

    assert contract.gate_blocks["aac"] == aac.commit_gate_blocks()["aac"]
    assert set(contract.gate_blocks) == {"arch", "aac"}


def test_the_block_is_text_the_composer_accepts_and_a_shell_parses():
    composed = composed_gate()

    checked = subprocess.run(["bash", "-n"], input=composed, capture_output=True, check=False)

    assert checked.returncode == 0, checked.stderr.decode()


def composed_gate() -> bytes:
    return _hook_composition.compose(
        "pre-commit", BASE_GATE.read_text(encoding="utf-8"), load_contract(PLUGIN_ROOT).gate_blocks
    )


# --- the block, run inside the gate the writer composes ------------------------------------


@pytest.fixture
def gate(tmp_path: Path) -> Path:
    """A repository whose commit gate carries both blocks and whose checkers are stand-ins (the
    architecture block also reads the documents the golden rule watches)."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    git(repo, "init", "-q")
    for checker in (ID_CHECKER, ARCH_CHECKER):
        (repo / checker).write_text("import sys\nsys.exit(0)\n")
    write_aac_checker(repo, exit_code=0)
    hook = tmp_path / "gate"
    hook.write_bytes(composed_gate())
    return hook


def write_aac_checker(repo: Path, *, exit_code: int) -> None:
    (repo / AAC_CHECKER).write_text(
        f"import pathlib, sys\npathlib.Path({RAN_MARKER!r}).write_text('x')\nsys.exit({exit_code})\n"
    )


def stage(repo: Path, name: str) -> None:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text("content\n")
    git(repo, "add", name)


def run_gate(gate: Path) -> subprocess.CompletedProcess[str]:
    repo = gate.parent / "repo"
    environ = {"HOME": str(gate.parent / "home"), "PATH": os.environ["PATH"]}
    return subprocess.run(
        ["bash", str(gate)], cwd=repo, env=environ, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize(
    "staged",
    [
        "docs/diagrams/architecture/rendered/overview.svg",
        "docs/diagrams/architecture/src/model.c4",
        "ARCHITECTURE.md",
        "docs/architecture.md",
    ],
)
def test_staging_a_diagram_a_model_or_an_architecture_document_runs_the_golden_rule_check(
    gate, staged
):
    repo = gate.parent / "repo"
    stage(repo, staged)

    result = run_gate(gate)

    assert result.returncode == 0, result.stderr
    assert (repo / RAN_MARKER).exists(), "the golden-rule checker never ran"


def test_staging_nothing_architectural_leaves_the_golden_rule_check_unrun(gate):
    repo = gate.parent / "repo"
    stage(repo, "src/app.py")

    result = run_gate(gate)

    assert result.returncode == 0, result.stderr
    assert not (repo / RAN_MARKER).exists()


def test_a_failing_golden_rule_check_refuses_the_commit_and_says_what_to_do(gate):
    repo = gate.parent / "repo"
    write_aac_checker(repo, exit_code=1)
    stage(repo, "docs/diagrams/architecture/rendered/overview.svg")

    result = run_gate(gate)

    assert result.returncode == 1
    assert "edited without its source" in result.stderr
    assert "aac-override" in result.stderr
    assert "git commit --no-verify" in result.stderr


def test_a_missing_golden_rule_checker_is_announced_never_skipped(gate):
    repo = gate.parent / "repo"
    (repo / AAC_CHECKER).unlink()
    stage(repo, "docs/architecture.md")

    result = run_gate(gate)

    assert result.returncode == 1
    assert "Praxion's commit gate did NOT run" in result.stderr
    assert "golden-rule checker was not found" in result.stderr


# --- applied, then read back ---------------------------------------------------------------


def test_applying_the_capability_installs_its_block_and_status_reads_it_current(project):
    run(project, "apply", "--with", "aac")
    status_code, out = run(project, "status", "--json")

    assert (project / ".git" / "hooks" / "pre-commit").read_text().count("praxion:aac") == 2
    states = {s["id"]: s["state"] for s in json.loads(out)["surfaces"]}
    assert {states[surface_id] for surface_id in (*FITNESS_PATHS, GATE_ROW)} == {"ok"}
    assert status_code == 0, out


def test_applying_again_leaves_the_gate_and_the_scaffold_as_they_were(project):
    run(project, "apply", "--with", "aac")
    hook = project / ".git" / "hooks" / "pre-commit"
    before = {path: (project / path).read_bytes() for path in FITNESS_PATHS.values()}
    gate_before = hook.read_bytes()

    run(project, "apply")

    assert hook.read_bytes() == gate_before
    assert {path: (project / path).read_bytes() for path in FITNESS_PATHS.values()} == before


# --- a project that holds a namespace the plugin has retired ---------------------------------


def _retired(text: str) -> str:
    current = f"{PLUGIN_NAMESPACE}:"
    assert current in text, "the shipped text no longer names the plugin namespace"
    return text.replace(current, f"{RETIRED_NAMESPACE}:")


def run_command(project: Path, command: str) -> subprocess.CompletedProcess[str]:
    """A row's command as the upgrade report prints it, run from the plugin root in a sandbox."""
    sandbox = project.parent / "sandbox"
    sandbox.mkdir(exist_ok=True)
    environ = {
        "PATH": os.environ["PATH"],
        "HOME": str(sandbox),
        "XDG_CONFIG_HOME": str(sandbox),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    return subprocess.run(
        shlex.split(command.replace(surface.PROJECT, str(project))),
        cwd=PLUGIN_ROOT,
        env=environ,
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_repair_command_of_the_row_re_points_a_workflow_that_names_a_retired_namespace(
    project,
):
    template = (PLUGIN_ROOT / aac.AAC_TEMPLATES / WORKFLOW_TEMPLATE).read_text(encoding="utf-8")
    workflow = project / WORKFLOW_PATH
    workflow.parent.mkdir(parents=True)
    workflow.write_text(_retired(template), encoding="utf-8")
    row = next(spec for spec in aac.aac_surfaces() if spec.id == NAMESPACE_ROW)

    drift = run_command(project, row.policy.check)
    repaired = run_command(project, row.policy.installer)
    after = run_command(project, row.policy.check)

    assert (drift.returncode, repaired.returncode, after.returncode) == (1, 0, 0), (
        drift.stdout + repaired.stdout + after.stdout
    )
    assert f"names '{RETIRED_NAMESPACE}'" in drift.stdout
    assert workflow.read_text(encoding="utf-8") == template
    staged = subprocess.run(
        ["git", "-C", str(project), "diff", "--cached", "--name-only"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert staged.stdout == "", "the repair staged a file the project's own commit should carry"


def test_an_upgrade_replaces_the_pre_commit_block_d_of_an_earlier_onboarding_whole(project):
    run(project, "apply", "--with", "aac")
    hook = project / ".git" / "hooks" / "pre-commit"
    composed = hook.read_bytes()
    fragment = (PLUGIN_ROOT / aac.AAC_TEMPLATES / BLOCK_D_FRAGMENT).read_text(encoding="utf-8")
    notice = "info: {} plugin not found"
    assert notice.format(PLUGIN_NAMESPACE) in fragment
    old = fragment.replace(notice.format(PLUGIN_NAMESPACE), notice.format(RETIRED_NAMESPACE))
    hook.write_text(
        f"#!/bin/sh\n# Praxion commit gate (installed by /onboard-project)\n{old}", encoding="utf-8"
    )

    status_code, out = run(project, "upgrade")

    assert status_code == 0, out
    assert hook.read_bytes() == composed
    assert notice.format(RETIRED_NAMESPACE) not in hook.read_text(encoding="utf-8")


# --- helpers -------------------------------------------------------------------------------


def git(repo: Path, *args: str) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def run(root: Path, *argv: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    status_code = main(
        list(argv), tool_path=TOOL, cwd=root, environ={"HOME": str(root)}, stdout=out, stderr=err
    )
    return status_code, out.getvalue()
