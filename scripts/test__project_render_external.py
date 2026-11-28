"""Unit tests for the surfaces another installer owns, in the status and plan views: each listed
with its commands, never changing a verdict, from values built in memory.
"""

from __future__ import annotations

from _exit_contract import (
    EXIT_ACTIONABLE,
    EXIT_OK,
)
from _project_render import (
    ExternalRow,
)
from _project_render_plan import (
    NotInstalledRow,
    plan_json,
    render_plan,
)
from _project_render_status import render_status, status_json
from _project_render_testkit import (
    TOOL,
    plan_report,
    report,
)
from _project_surface import (
    Capability,
)

# --- Surfaces other installers own ---------------------------------------------------------------

CODEX = ExternalRow(
    "codex", Capability.CODEX, "install.sh codex /work/proj", "install.sh codex /work/proj --check"
)
CLI_PROBE = ExternalRow("obsidian-claude-cli", Capability.OBSIDIAN, "claude")


def test_status_lists_each_external_surface_under_its_capability_with_its_commands():
    text = render_status(report(external=(CODEX, CLI_PROBE)), TOOL)

    assert f"codex     run: {CODEX.installer} · check: {CODEX.check}" in text
    assert "obsidian  run: claude" in text


def test_external_surfaces_never_change_the_status_verdict():
    assert report(external=(CODEX,)).exit_status == report().exit_status


def test_status_and_plan_json_carry_each_external_surface_and_its_check():
    status_document = status_json(report(external=(CLI_PROBE,)), TOOL)
    plan_document = plan_json(plan_report(external=(CODEX,)), TOOL)

    assert status_document["external"] == [
        {"id": CLI_PROBE.id, "capability": "obsidian", "installer": "claude", "check": None}
    ]
    assert plan_document["external"][0]["check"] == CODEX.check


def test_the_plan_lists_external_surfaces_as_yours_to_do():
    text = render_plan(plan_report(external=(CODEX,)))

    assert "Yours to do — outside this repo (1)" in text


CODEX_REMOVAL = ExternalRow(
    "codex",
    Capability.CODEX,
    "install.sh codex /work/proj",
    uninstaller="install.sh codex /work/proj --uninstall",
)


def test_a_removal_plan_lists_each_uninstaller_with_its_command():
    text = render_plan(plan_report(uninstalls=(CODEX_REMOVAL,)))

    assert "Uninstalled by their own installers (1)" in text
    assert f"run: {CODEX_REMOVAL.uninstaller}" in text
    assert "1 to uninstall" in text


def test_a_plan_with_only_an_uninstaller_to_run_is_actionable():
    assert plan_report(uninstalls=(CODEX_REMOVAL,)).exit_status == EXIT_ACTIONABLE
    assert plan_report().exit_status == EXIT_OK


def test_the_plan_document_carries_each_uninstaller_and_leaves_the_external_list_alone():
    document = plan_json(plan_report(uninstalls=(CODEX_REMOVAL,)), TOOL)

    assert document["uninstall"] == [
        {"id": "codex", "capability": "codex", "uninstaller": CODEX_REMOVAL.uninstaller}
    ]
    assert "external" not in document


WITHHELD = NotInstalledRow("quality-editorconfig", Capability.QUALITY, ".editorconfig")


def test_the_plan_names_each_file_left_unshared_and_the_option_that_writes_it():
    text = render_plan(plan_report(not_installed=(WITHHELD,)))

    assert "Not installed — tracked in the project, not shared (1)" in text
    assert "to write it: --share .editorconfig" in text


def test_the_plan_document_lists_the_files_left_unshared():
    document = plan_json(plan_report(not_installed=(WITHHELD,)), TOOL)

    assert document["not_installed"] == [
        {"id": "quality-editorconfig", "capability": "quality", "path": ".editorconfig"}
    ]
