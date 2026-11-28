"""Unit tests for what makes a removal return a file or a checkout to where it started: a file
Praxion's part was all of goes, a one-line JSON document stays on one line, and a sidecar's links
and state mount leave the checkout while the sidecar repository stays."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from _project_apply import apply_committed
from _project_contract import Contract
from _project_plan import Action, ActionVerb, Plan
from _project_sidecar import EXCLUDE_ROW_ID, MOUNT_DIRECTORY, take_out_links
from _project_surface import JsonSetting, Klass, ManagedBlock, Scope, SurfaceSpec
from _sidecar_link import BLOCK_END, BLOCK_START

VERSION = "0.70.0"
BLOCK = SurfaceSpec(
    "process",
    Scope.COMMITTED,
    Klass.MACHINERY,
    ManagedBlock("CLAUDE.md", "## Process", "b/process.md"),
    since=VERSION,
    changed_in=VERSION,
)
OPT_OUT = SurfaceSpec(
    "observability-opt-out",
    Scope.COMMITTED,
    Klass.MACHINERY,
    JsonSetting(".claude/settings.json", "/env/PRAXION_DISABLE_OBSERVABILITY", "1"),
    since=VERSION,
    changed_in=VERSION,
)
PROCESS_TEXT = "## Process\n\nThe text.\n"
SETTINGS_PATH = ".claude/settings.json"


def carry_out(root: Path, spec: SurfaceSpec, verb: ActionVerb) -> None:
    path = spec.policy.path
    action = Action(0, spec.id, verb, path, None, None, spec.scope)
    contract = Contract(VERSION, (spec,), (), "contract-digest")
    plan = Plan((action,), None, VERSION, "contract-digest")
    apply_committed(plan, contract, root, lambda _: PROCESS_TEXT)


def write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_a_file_praxion_created_for_its_block_is_deleted_by_the_removal(tmp_path):
    carry_out(tmp_path, BLOCK, ActionVerb.ADD)

    carry_out(tmp_path, BLOCK, ActionVerb.REMOVE)

    assert not (tmp_path / "CLAUDE.md").exists()


def test_a_blank_file_the_user_had_stays_when_the_removal_finds_nothing_of_praxions(tmp_path):
    write(tmp_path, "CLAUDE.md", "")

    carry_out(tmp_path, BLOCK, ActionVerb.REMOVE)

    assert (tmp_path / "CLAUDE.md").read_text() == ""


@pytest.mark.parametrize(
    "users_text",
    ['{"env": {"TEAM_FLAG": "1"}}\n', '{\n    "env": {\n        "TEAM_FLAG": "1"\n    }\n}\n'],
    ids=["one line", "four-space indent"],
)
def test_a_settings_file_returns_in_the_layout_it_started_in(tmp_path, users_text):
    path = write(tmp_path, SETTINGS_PATH, users_text)

    carry_out(tmp_path, OPT_OUT, ActionVerb.ADD)
    carry_out(tmp_path, OPT_OUT, ActionVerb.REMOVE)

    assert path.read_text() == users_text


def test_a_settings_file_that_held_only_praxions_setting_is_deleted_by_the_removal(tmp_path):
    carry_out(tmp_path, OPT_OUT, ActionVerb.ADD)

    carry_out(tmp_path, OPT_OUT, ActionVerb.REMOVE)

    assert not (tmp_path / SETTINGS_PATH).exists()


def test_a_settings_link_into_a_sidecar_stays_and_its_file_is_emptied_in_place(tmp_path):
    kept = write(tmp_path, "sidecar/settings.local.json", "{}\n")
    (tmp_path / ".claude").mkdir()
    os.symlink(kept, tmp_path / SETTINGS_PATH)
    carry_out(tmp_path, OPT_OUT, ActionVerb.ADD)

    carry_out(tmp_path, OPT_OUT, ActionVerb.REMOVE)

    assert (tmp_path / SETTINGS_PATH).is_symlink()
    assert kept.read_text() == "{}\n"


# --- A sidecar project's links and state mount ---------------------------------------------------


def sidecar_checkout(tmp_path: Path) -> Path:
    """A checkout the way `praxion-sidecar init` leaves it, with a sidecar repository beside it."""
    root = tmp_path / "project"
    mount = root / MOUNT_DIRECTORY
    write(mount, ".ai-state/record.md", "the record\n")
    write(mount, "CLAUDE.md", "shadowed\n")
    os.symlink(f"{MOUNT_DIRECTORY}/.ai-state", root / ".ai-state")
    os.symlink(f"{MOUNT_DIRECTORY}/CLAUDE.md", root / "CLAUDE.md")
    write(root, "README.md", "the user's own\n")
    fence = f"{BLOCK_START}\n/{MOUNT_DIRECTORY}/\n/.ai-state\n/CLAUDE.md\n/README.md\n{BLOCK_END}\n"
    write(root, ".git/info/exclude", fence)
    write(tmp_path, "sidecar/.git/HEAD", "ref: refs/heads/main\n")
    return root


def removal_plan(*surface_ids: str) -> Plan:
    actions = tuple(
        Action(0, surface_id, ActionVerb.REMOVE, ".git/info/exclude", None, None, Scope.LOCAL)
        for surface_id in surface_ids
    )
    return Plan(actions, None, VERSION, "contract-digest")


def test_a_removal_takes_the_shadow_links_and_the_state_mount_out_of_the_checkout(tmp_path):
    root = sidecar_checkout(tmp_path)

    take_out_links(removal_plan(EXCLUDE_ROW_ID), root)

    assert sorted(path.name for path in root.iterdir() if path.name != ".git") == ["README.md"]


def test_a_removal_keeps_the_sidecar_repository_and_a_real_file_the_fence_names(tmp_path):
    root = sidecar_checkout(tmp_path)

    take_out_links(removal_plan(EXCLUDE_ROW_ID), root)

    assert (tmp_path / "sidecar" / ".git" / "HEAD").is_file()
    assert (root / "README.md").read_text() == "the user's own\n"


def test_a_plan_that_leaves_the_sidecar_fence_leaves_the_links_and_the_mount(tmp_path):
    root = sidecar_checkout(tmp_path)

    take_out_links(removal_plan("hook-pre-commit"), root)

    assert (root / ".ai-state").is_symlink()
    assert (root / MOUNT_DIRECTORY).is_dir()
