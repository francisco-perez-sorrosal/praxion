"""Unit tests for `_contract_ml.py`: the `ml` capability's rows.

The templates are read from this checkout, so the rows are judged against the very bytes Praxion
ships. The classification tests read a scratch repository through the real snapshot reader,
classifier and planner; the end-to-end tests drive the real command in-process.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import _contract_ml as ml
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
    parent for parent in Path(__file__).resolve().parents if (parent / ml.ML_TEMPLATES).is_dir()
)
TOOL = Path(__file__).resolve().parent / "praxion-project"
SEED_PATHS = {
    "ml-experiments-readme": ".ai-state/experiments/README.md",
    "ml-gpu-budget": ".ai-state/gpu_budget.yaml",
    "ml-program": "program.md",
}
IGNORE_ROW = "ml-checkpoint-gitignore"
IGNORE_HEADING = "# ML training checkpoints (Praxion-managed)"
WITH_ML = Answers(
    surface.Mode.FULL,
    surface.Placement.IN_REPO,
    frozenset({surface.Capability.CORE, surface.Capability.ML}),
)
WITHOUT_ML = Answers(
    surface.Mode.FULL, surface.Placement.IN_REPO, frozenset({surface.Capability.CORE})
)


# --- the rows -----------------------------------------------------------------------------


def test_the_scaffold_files_are_committed_seeds_copied_whole_from_templates_that_exist():
    files = [spec for spec in ml.ml_surfaces(PLUGIN_ROOT) if spec.id != IGNORE_ROW]

    assert {spec.id: spec.policy.path for spec in files} == SEED_PATHS
    for spec in files:
        assert (spec.scope, spec.capability) == (surface.Scope.COMMITTED, surface.Capability.ML)
        assert isinstance(spec.policy, surface.Seed)
        assert (PLUGIN_ROOT / spec.policy.template).is_file(), spec.policy.template


def test_the_checkpoint_block_is_a_set_of_ignore_lines_for_the_tracked_ignore_file_only():
    (row,) = [spec for spec in ml.ml_surfaces(PLUGIN_ROOT) if spec.id == IGNORE_ROW]

    assert isinstance(row.policy, surface.EnsureLines)
    assert (row.policy.path, "# " + row.policy.block_id) == (".gitignore", IGNORE_HEADING)
    assert {"runs/", "checkpoints/", "*.safetensors", "wandb/", "mlruns/"} <= set(row.policy.lines)
    assert row.policy.retired == ()
    assert row.placements == frozenset({surface.Placement.IN_REPO})


def test_the_contract_selects_the_rows_only_for_a_project_that_chose_the_capability():
    contract = load_contract(PLUGIN_ROOT)
    chosen = {spec.id for spec in contract.select(WITH_ML, Profile.MANAGED)}
    unchosen = {spec.id for spec in contract.select(WITHOUT_ML, Profile.MANAGED)}

    assert chosen - unchosen == {*SEED_PATHS, IGNORE_ROW}


def test_no_row_names_a_release_the_contract_has_not_reached():
    assert {spec.since for spec in ml.ml_surfaces(PLUGIN_ROOT)} == {ml.RELEASE}


def test_the_contract_history_keys_every_scaffold_row():
    past = read_past_digests(PLUGIN_ROOT).templates

    assert {*SEED_PATHS} <= set(past)


def test_a_block_template_without_a_heading_is_refused():
    with pytest.raises(ValueError, match="heading"):
        ml._checkpoint_ignore_row("runs/\n")


# --- classified on a scratch repository ------------------------------------------------------


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    return tmp_path


def classified(root: Path) -> dict[str, str]:
    contract = load_contract(PLUGIN_ROOT)
    snapshot = gather(root, contract, plugin_registry=root / "none.json", search_path="")
    renders = build_renders(contract, PLUGIN_ROOT, root / ".git" / "hooks")
    states = classify(snapshot, WITH_ML, contract, renders)
    return {surface_id: type(state).__name__ for surface_id, state in states.items()}


def ml_states(root: Path) -> set[str]:
    states = classified(root)
    return {states[surface_id] for surface_id in (*SEED_PATHS, IGNORE_ROW)}


def install_baselines(root: Path) -> None:
    for spec in ml.ml_surfaces(PLUGIN_ROOT):
        if spec.id == IGNORE_ROW:
            continue
        target = root / spec.policy.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            installed_text((PLUGIN_ROOT / spec.policy.template).read_text(encoding="utf-8"))
        )
    template = (PLUGIN_ROOT / ml.CHECKPOINT_IGNORE_TEMPLATE).read_text(encoding="utf-8")
    (root / ".gitignore").write_text(template)


def test_a_project_holding_none_of_the_scaffold_reads_every_ml_row_absent(project):
    assert ml_states(project) == {"Absent"}


def test_a_project_holding_every_baseline_reads_every_ml_row_ok(project):
    install_baselines(project)

    assert ml_states(project) == {"Ok"}


def test_a_project_that_filled_in_its_own_program_and_budget_still_reads_ok(project):
    install_baselines(project)
    (project / "program.md").write_text("# Program\n\nTrain a small ViT on CIFAR-10.\n")
    (project / ".ai-state" / "gpu_budget.yaml").write_text("gpu_hours_budget: 8.0\n")

    assert ml_states(project) == {"Ok"}


def test_a_gitignore_missing_one_checkpoint_line_reads_the_block_stale_or_absent(project):
    install_baselines(project)
    ignore = project / ".gitignore"
    ignore.write_text(ignore.read_text().replace("wandb/\n", ""))

    assert classified(project)[IGNORE_ROW] != "Ok"


# --- applied, then applied again -------------------------------------------------------------


def test_applying_writes_the_scaffold_and_leaves_a_program_the_project_wrote_alone(project):
    (project / "program.md").write_text("# Program\n\nMine.\n")

    run(project, "apply", "--with", "ml")

    assert (project / "program.md").read_text() == "# Program\n\nMine.\n"
    assert classified(project)[IGNORE_ROW] == "Ok"
    for path in (".ai-state/experiments/README.md", ".ai-state/gpu_budget.yaml"):
        assert (project / path).is_file(), path
    assert "gpu_hours_budget: 0\n" in (project / ".ai-state/gpu_budget.yaml").read_text()


def test_the_checkpoint_block_survives_a_re_apply_with_the_projects_own_lines_around_it(project):
    run(project, "apply", "--with", "ml")
    ignore = project / ".gitignore"
    ignore.write_text("data/\n" + ignore.read_text() + "notebooks/.ipynb_checkpoints/\n")
    before = ignore.read_bytes()

    run(project, "apply")

    assert ignore.read_bytes() == before
    assert ignore.read_text().count(IGNORE_HEADING) == 1


def test_a_checkpoint_line_the_project_deleted_comes_back_once_and_the_block_is_not_repeated(
    project,
):
    run(project, "apply", "--with", "ml")
    ignore = project / ".gitignore"
    ignore.write_text(ignore.read_text().replace("mlruns/\n", ""))

    run(project, "apply")

    assert ignore.read_text().count("mlruns/") == 1
    assert ignore.read_text().count(IGNORE_HEADING) == 1


def test_status_reads_every_ml_row_current_after_an_apply(project):
    run(project, "apply", "--with", "ml")
    status_code, out = run(project, "status", "--json")

    states = {s["id"]: s["state"] for s in json.loads(out)["surfaces"]}
    assert {states[surface_id] for surface_id in (*SEED_PATHS, IGNORE_ROW)} == {"ok"}
    assert status_code == 0, out


# --- helpers -------------------------------------------------------------------------------


def run(root: Path, *argv: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    status_code = main(
        list(argv), tool_path=TOOL, cwd=root, environ={"HOME": str(root)}, stdout=out, stderr=err
    )
    return status_code, out.getvalue()
