"""Unit tests for `_contract_arch.py`: the `arch` capability's row and its part of the commit gate.

The block is run for real, inside the gate the writer composes, in a scratch repository whose
checkers are stand-ins that record whether they ran. The end-to-end tests drive the real command
in-process, once in a plain repository and once under a foreign hook manager, where the composed
blocks live in the gate file beside the wrapper and no hook slot holds them.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
from pathlib import Path

import _contract_arch as arch
import _hook_composition
import _project_surface as surface
import pytest
from _project_answers import Answers
from _project_cli import main
from _project_contract import load_contract
from _project_stamp import Profile

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "claude" / "project-contract" / "templates").is_dir()
)
TOOL = Path(__file__).resolve().parent / "praxion-project"
BASE_GATE = PLUGIN_ROOT / "scripts" / "assets" / _hook_composition.PRECOMMIT_STEP_TEMPLATE
ARCH_CHECKER = "scripts/check_architecture_projection.py"
ID_CHECKER = "scripts/check_id_citation_discipline.py"
RAN_MARKER = "arch-checker-ran"
ARCH_ANSWERS = Answers(
    surface.Mode.FULL,
    surface.Placement.IN_REPO,
    frozenset({surface.Capability.CORE, surface.Capability.ARCH}),
)


def real_block() -> str:
    text = (PLUGIN_ROOT / arch.ARCH_TEMPLATES).read_text(encoding="utf-8")
    return arch.commit_gate_blocks(text)["arch"]


# --- the row and the block text ------------------------------------------------------------


def test_the_capability_has_one_local_row_for_its_block_in_the_composed_commit_gate():
    (row,) = arch.arch_surfaces()

    assert row.capability is surface.Capability.ARCH
    assert (row.scope, row.klass) == (surface.Scope.LOCAL, surface.Klass.MACHINERY)
    assert row.policy == surface.HookBlock("pre-commit", "arch")


def test_the_contract_selects_the_row_only_for_a_project_that_chose_the_capability():
    contract = load_contract(PLUGIN_ROOT)
    core_only = Answers(
        surface.Mode.FULL, surface.Placement.IN_REPO, frozenset({surface.Capability.CORE})
    )
    chosen = {spec.id for spec in contract.select(ARCH_ANSWERS, Profile.MANAGED)}
    unchosen = {spec.id for spec in contract.select(core_only, Profile.MANAGED)}

    assert chosen - unchosen == {"hook-pre-commit-arch"}


def test_the_contract_carries_the_block_body_its_row_names():
    contract = load_contract(PLUGIN_ROOT)

    assert contract.gate_blocks == {"arch": real_block()}


@pytest.mark.parametrize(
    "text",
    ["{}", '{"commit-gate-block": "echo hi"}', '{"commit-gate-block": [1, 2]}'],
    ids=["no-key", "a-string", "lines-that-are-not-text"],
)
def test_a_template_without_a_list_of_lines_is_refused(text):
    with pytest.raises(ValueError, match="commit-gate-block"):
        arch.commit_gate_blocks(text)


def test_the_block_is_text_the_composer_accepts_and_a_shell_parses():
    composed = _hook_composition.compose(
        "pre-commit", BASE_GATE.read_text(encoding="utf-8"), {"arch": real_block()}
    )

    checked = subprocess.run(["bash", "-n"], input=composed, capture_output=True, check=False)

    assert checked.returncode == 0, checked.stderr.decode()


# --- the block, run inside the gate the writer composes ------------------------------------


@pytest.fixture
def gate(tmp_path: Path) -> Path:
    """A repository whose commit gate carries the block and whose checkers are stand-ins."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    git(repo, "init", "-q")
    (repo / ID_CHECKER).write_text("import sys\nsys.exit(0)\n")
    write_arch_checker(repo, exit_code=0)
    composed = _hook_composition.compose(
        "pre-commit", BASE_GATE.read_text(encoding="utf-8"), {"arch": real_block()}
    )
    hook = tmp_path / "gate"
    hook.write_bytes(composed)
    return hook


def write_arch_checker(repo: Path, *, exit_code: int) -> None:
    (repo / ARCH_CHECKER).write_text(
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
    ["docs/architecture.md", ".ai-state/DESIGN.md", "docs/diagrams/architecture/src/model.c4"],
)
def test_staging_the_model_or_one_of_its_documents_runs_the_architecture_check(gate, staged):
    repo = gate.parent / "repo"
    stage(repo, staged)

    result = run_gate(gate)

    assert result.returncode == 0, result.stderr
    assert (repo / RAN_MARKER).exists(), "the architecture checker never ran"


def test_staging_nothing_architectural_leaves_the_architecture_check_unrun(gate):
    repo = gate.parent / "repo"
    stage(repo, "src/app.py")

    result = run_gate(gate)

    assert result.returncode == 0, result.stderr
    assert not (repo / RAN_MARKER).exists()


def test_a_failing_architecture_check_refuses_the_commit_and_says_what_to_do(gate):
    repo = gate.parent / "repo"
    write_arch_checker(repo, exit_code=1)
    stage(repo, "docs/architecture.md")

    result = run_gate(gate)

    assert result.returncode == 1
    assert "architecture model and its documents disagree" in result.stderr
    assert "git commit --no-verify" in result.stderr


def test_a_missing_architecture_checker_is_announced_never_skipped(gate):
    repo = gate.parent / "repo"
    (repo / ARCH_CHECKER).unlink()
    stage(repo, "docs/architecture.md")

    result = run_gate(gate)

    assert result.returncode == 1
    assert "Praxion's commit gate did NOT run" in result.stderr
    assert "architecture checker was not found" in result.stderr


# --- applied, then read back ---------------------------------------------------------------


def apply_arch_then_status(root: Path) -> tuple[int, dict]:
    run(root, "apply", "--with", "arch")
    status_code, out = run(root, "status", "--json")
    return status_code, json.loads(out)


def test_applying_the_capability_installs_its_block_and_status_reads_it_current(tmp_path):
    root = new_repository(tmp_path / "plain")

    status_code, report = apply_arch_then_status(root)

    assert (root / ".git" / "hooks" / "pre-commit").read_text().count("praxion:arch") == 2
    assert row_states(report, "arch") == {"hook-pre-commit-arch": "ok"}
    assert status_code == 0, report


def test_applying_again_leaves_the_capabilitys_rows_and_the_gate_as_they_were(tmp_path):
    root = new_repository(tmp_path / "again")
    apply_arch_then_status(root)
    gate_before = (root / ".git" / "hooks" / "pre-commit").read_bytes()

    run(root, "apply")
    status_code, out = run(root, "status", "--json")

    assert (root / ".git" / "hooks" / "pre-commit").read_bytes() == gate_before
    assert row_states(json.loads(out), "arch") == {"hook-pre-commit-arch": "ok"}
    assert status_code == 0


def test_under_a_foreign_hook_manager_the_block_in_the_gate_file_reads_current(tmp_path):
    root = new_repository(tmp_path / "husky")
    (root / ".husky" / "_").mkdir(parents=True)
    git(root, "config", "core.hooksPath", ".husky/_")
    (root / ".husky" / "_" / "pre-commit").write_text("#!/bin/sh\necho users hook\n")

    status_code, report = apply_arch_then_status(root)

    wrapper_dir = Path(git_output(root, "config", "--get", "core.hooksPath"))
    assert "praxion:arch" in (wrapper_dir / "praxion-pre-commit-gate").read_text()
    assert row_states(report, "arch") == {"hook-pre-commit-arch": "ok"}
    assert states_of(report, "hook-pre-commit") == {"hook-pre-commit": "ok"}
    assert status_code == 0, report


# --- helpers -------------------------------------------------------------------------------


def git(repo: Path, *args: str) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def git_output(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def new_repository(root: Path) -> Path:
    git(root, "init", "-q")
    return root


def run(root: Path, *argv: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    status_code = main(
        list(argv), tool_path=TOOL, cwd=root, environ={"HOME": str(root)}, stdout=out, stderr=err
    )
    return status_code, out.getvalue()


def states_of(report: dict, *ids: str) -> dict[str, str]:
    return {s["id"]: s["state"] for s in report["surfaces"] if s["id"] in ids}


def row_states(report: dict, capability: str) -> dict[str, str]:
    return {s["id"]: s["state"] for s in report["surfaces"] if s.get("capability") == capability}
