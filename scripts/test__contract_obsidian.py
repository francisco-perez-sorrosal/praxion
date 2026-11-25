"""Unit tests for `_contract_obsidian.py`: the `obsidian` capability's rows.

The templates are read from this checkout, so the rows are judged against the very bytes Praxion
ships. The classification tests read a scratch repository through the real snapshot reader,
classifier and planner; the end-to-end tests drive the real command in-process.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import _contract_obsidian as obsidian
import _project_surface as surface
import pytest
from _project_answers import Answers
from _project_classify import classify
from _project_cli import main
from _project_contract import load_contract
from _project_renders import build_renders
from _project_snapshot import gather
from _project_stamp import Profile

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / obsidian.OBSIDIAN_TEMPLATES).is_dir()
)
TOOL = Path(__file__).resolve().parent / "praxion-project"
IGNORE_ROW = "obsidian-gitignore"
LINK_SAFETY_ROW = "obsidian-link-safety"
DENY_ROW = "obsidian-settings-deny"
PLANNED_ROWS = {IGNORE_ROW, LINK_SAFETY_ROW, DENY_ROW}
EXTERNAL_ROWS = {"obsidian-claude-cli", "obsidian-skills-plugin"}
WITH_OBSIDIAN = Answers(
    surface.Mode.FULL,
    surface.Placement.IN_REPO,
    frozenset({surface.Capability.CORE, surface.Capability.OBSIDIAN}),
)
WITHOUT_OBSIDIAN = Answers(
    surface.Mode.FULL, surface.Placement.IN_REPO, frozenset({surface.Capability.CORE})
)
USERS_VAULT_CONFIG = '{"theme": "obsidian", "useMarkdownLinks": false}\n'


# --- the rows -----------------------------------------------------------------------------


def rows_by_id() -> dict[str, surface.SurfaceSpec]:
    return {spec.id: spec for spec in obsidian.obsidian_surfaces(PLUGIN_ROOT)}


def test_the_ignore_block_keeps_the_heading_an_earlier_onboarding_wrote_for_the_tracked_file_only():
    row = rows_by_id()[IGNORE_ROW]

    assert isinstance(row.policy, surface.EnsureLines)
    assert (row.policy.path, row.policy.block_id) == (".gitignore", "Obsidian")
    assert {".obsidian/workspace.json", ".obsidian/cache/", ".obsidian/hotkeys.json"} <= set(
        row.policy.lines
    )
    assert row.policy.retired == ()
    assert row.placements == frozenset({surface.Placement.IN_REPO})


def test_the_link_safety_file_is_a_whole_file_pinning_both_link_keys_from_a_template_that_exists():
    row = rows_by_id()[LINK_SAFETY_ROW]

    assert isinstance(row.policy, surface.CreateIfAbsent)
    assert row.policy.path == ".obsidian/app.json"
    template = (PLUGIN_ROOT / row.policy.template).read_text(encoding="utf-8")
    assert json.loads(template) == {"useMarkdownLinks": True, "alwaysUpdateLinks": False}


def test_the_deny_row_names_every_dangerous_subcommand_in_the_settings_deny_list():
    row = rows_by_id()[DENY_ROW]

    assert isinstance(row.policy, surface.JsonEntries)
    assert (row.policy.path, row.policy.pointer) == (".claude/settings.json", "/permissions/deny")
    assert len(row.policy.entries) == 10
    assert {"Bash(obsidian eval*)", "Bash(obsidian move*)", "Bash(obsidian rename*)"} <= set(
        row.policy.entries
    )


def test_the_claude_cli_and_the_marketplace_plugin_are_external_rows_outside_the_repository():
    rows = rows_by_id()

    assert {rows[surface_id].scope for surface_id in EXTERNAL_ROWS} == {surface.Scope.OUTSIDE}
    assert all(
        isinstance(rows[surface_id].policy, surface.External) for surface_id in EXTERNAL_ROWS
    )


def test_the_contract_selects_the_rows_only_for_a_project_that_chose_the_capability():
    contract = load_contract(PLUGIN_ROOT)
    chosen = {spec.id for spec in contract.select(WITH_OBSIDIAN, Profile.MANAGED)}
    unchosen = {spec.id for spec in contract.select(WITHOUT_OBSIDIAN, Profile.MANAGED)}

    assert chosen - unchosen == {
        *PLANNED_ROWS,
        *EXTERNAL_ROWS,
        "claude-md-obsidian-integration",
    }


def test_no_row_names_a_release_the_contract_has_not_reached():
    assert {spec.since for spec in obsidian.obsidian_surfaces(PLUGIN_ROOT)} == {obsidian.RELEASE}


def test_a_block_template_without_a_heading_is_refused():
    with pytest.raises(ValueError, match="heading"):
        obsidian._ignore_row(".obsidian/cache/\n")


# --- classified on a scratch repository ------------------------------------------------------


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    return tmp_path


def classified(root: Path) -> dict[str, str]:
    contract = load_contract(PLUGIN_ROOT)
    snapshot = gather(root, contract, plugin_registry=root / "none.json", search_path="")
    renders = build_renders(contract, PLUGIN_ROOT, root / ".git" / "hooks")
    states = classify(snapshot, WITH_OBSIDIAN, contract, renders)
    return {surface_id: type(state).__name__ for surface_id, state in states.items()}


def obsidian_states(root: Path) -> dict[str, str]:
    states = classified(root)
    return {surface_id: states[surface_id] for surface_id in PLANNED_ROWS}


def install_baselines(root: Path) -> None:
    link_safety = rows_by_id()[LINK_SAFETY_ROW].policy
    (root / ".obsidian").mkdir()
    (root / link_safety.path).write_bytes((PLUGIN_ROOT / link_safety.template).read_bytes())
    (root / ".gitignore").write_bytes((PLUGIN_ROOT / obsidian.IGNORE_TEMPLATE).read_bytes())
    (root / ".claude").mkdir()
    (root / ".claude/settings.json").write_bytes(
        (PLUGIN_ROOT / obsidian.DENY_TEMPLATE).read_bytes()
    )


def test_a_project_holding_none_of_the_surfaces_reads_every_planned_row_absent(project):
    assert set(obsidian_states(project).values()) == {"Absent"}


def test_a_project_holding_every_baseline_reads_every_planned_row_ok(project):
    install_baselines(project)

    assert set(obsidian_states(project).values()) == {"Ok"}


def test_a_vault_the_user_configured_reads_foreign(project):
    (project / ".obsidian").mkdir()
    (project / ".obsidian/app.json").write_text(USERS_VAULT_CONFIG)

    assert obsidian_states(project)[LINK_SAFETY_ROW] == "Foreign"


def test_a_settings_file_missing_one_deny_entry_reads_the_row_stale(project):
    install_baselines(project)
    settings = project / ".claude/settings.json"
    document = json.loads(settings.read_text())
    document["permissions"]["deny"].remove("Bash(obsidian rename*)")
    settings.write_text(json.dumps(document))

    assert obsidian_states(project)[DENY_ROW] == "Stale"


# --- applied, then applied again -------------------------------------------------------------


def test_applying_writes_every_planned_surface_and_status_reads_them_current(project):
    run(project, "apply", "--with", "obsidian")
    status_code, out = run(project, "status", "--json")

    assert json.loads((project / ".obsidian/app.json").read_text()) == {
        "useMarkdownLinks": True,
        "alwaysUpdateLinks": False,
    }
    states = {s["id"]: s["state"] for s in json.loads(out)["surfaces"]}
    assert {states[surface_id] for surface_id in PLANNED_ROWS} == {"ok"}
    assert status_code == 0, out


def test_applying_leaves_a_vault_the_user_configured_as_it_was(project):
    (project / ".obsidian").mkdir()
    (project / ".obsidian/app.json").write_text(USERS_VAULT_CONFIG)

    run(project, "apply", "--with", "obsidian")

    assert (project / ".obsidian/app.json").read_text() == USERS_VAULT_CONFIG
    assert obsidian_states(project)[LINK_SAFETY_ROW] == "Foreign"


def test_the_deny_entries_join_the_permissions_the_project_already_holds(project):
    (project / ".claude").mkdir()
    (project / ".claude/settings.json").write_text(
        json.dumps({"permissions": {"allow": ["Bash(ls*)"], "deny": ["Bash(rm -rf*)"]}})
    )

    run(project, "apply", "--with", "obsidian")

    permissions = json.loads((project / ".claude/settings.json").read_text())["permissions"]
    assert "Bash(ls*)" in permissions["allow"]
    assert "Bash(rm -rf*)" in permissions["deny"]
    assert set(rows_by_id()[DENY_ROW].policy.entries) <= set(permissions["deny"])


def test_a_re_apply_changes_neither_the_ignore_file_nor_the_settings(project):
    run(project, "apply", "--with", "obsidian")
    watched = (project / ".gitignore", project / ".claude/settings.json")
    before = [path.read_bytes() for path in watched]

    run(project, "apply")

    assert [path.read_bytes() for path in watched] == before
    assert watched[0].read_text().count("# Obsidian\n") == 1


# --- helpers -------------------------------------------------------------------------------


def run(root: Path, *argv: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    status_code = main(
        list(argv), tool_path=TOOL, cwd=root, environ={"HOME": str(root)}, stdout=out, stderr=err
    )
    return status_code, out.getvalue()
