"""Unit tests for `_contract_assistants.py`: the Codex and Cursor rows, each owned by its installer.

The contract is loaded from this checkout, so each row is judged against the installer Praxion
ships. The status test reads a scratch repository through the real snapshot reader and
classifier.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import _contract_assistants as assistants
import _project_surface as surface
import pytest
from _project_answers import Answers
from _project_classify import classify
from _project_contract import load_contract
from _project_renders import build_renders
from _project_snapshot import gather
from _project_stamp import Profile

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "install.sh").is_file() and (parent / "install_codex.sh").is_file()
)
INSTALLERS = {"codex": "install_codex.sh", "cursor": "install_cursor.sh"}
BOTH = Answers(
    surface.Mode.FULL,
    surface.Placement.IN_REPO,
    frozenset({surface.Capability.CORE, surface.Capability.CODEX, surface.Capability.CURSOR}),
)


def rows_by_id() -> dict[str, surface.SurfaceSpec]:
    return {spec.id: spec for spec in assistants.assistants_surfaces()}


def test_each_assistant_is_one_external_row_of_its_own_capability():
    rows = rows_by_id()

    assert set(rows) == set(INSTALLERS)
    assert {surface_id: rows[surface_id].capability.value for surface_id in rows} == {
        "codex": "codex",
        "cursor": "cursor",
    }
    assert all(isinstance(spec.policy, surface.External) for spec in rows.values())


@pytest.mark.parametrize("target", sorted(INSTALLERS))
def test_each_row_carries_the_install_uninstall_and_check_entry_points_for_the_project(target):
    install = f"install.sh {target} {surface.PROJECT}"

    assert rows_by_id()[target].policy == surface.External(
        installer=install, uninstaller=f"{install} --uninstall", check=f"{install} --check"
    )


@pytest.mark.parametrize("script", sorted(INSTALLERS.values()))
def test_the_entry_points_name_an_installer_that_install_sh_runs_and_that_takes_both_options(
    script,
):
    source = (PLUGIN_ROOT / script).read_text(encoding="utf-8")
    install = (PLUGIN_ROOT / "install.sh").read_text(encoding="utf-8")

    assert "--uninstall)" in source
    assert "--check)" in source
    assert f'"$SCRIPT_DIR/{script}"' in install


def test_the_rows_are_selected_only_for_the_assistants_a_project_chose():
    contract = load_contract(PLUGIN_ROOT)
    core_only = Answers(
        surface.Mode.FULL, surface.Placement.IN_REPO, frozenset({surface.Capability.CORE})
    )

    assert {"codex", "cursor"} <= {spec.id for spec in contract.select(BOTH, Profile.MANAGED)}
    assert {"codex", "cursor"}.isdisjoint(
        spec.id for spec in contract.select(core_only, Profile.MANAGED)
    )


def test_status_never_judges_an_installers_surface_itself(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    (tmp_path / "AGENTS.md").write_text("# not Praxion's\n")
    contract = load_contract(PLUGIN_ROOT)
    snapshot = gather(tmp_path, contract, plugin_registry=tmp_path / "none.json", search_path="")
    renders = build_renders(contract, PLUGIN_ROOT, tmp_path / ".git" / "hooks")

    states = classify(snapshot, BOTH, contract, renders)

    assert {"codex", "cursor"}.isdisjoint(states)
    assert {"codex", "cursor"}.isdisjoint(snapshot.surfaces)
