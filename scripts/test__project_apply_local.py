"""Unit tests for `_project_apply_local.py`: plans built by hand, applied to real git repositories."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from _hook_files import GATE_FILENAME
from _project_apply_local import apply_local, chosen_blocks
from _project_plan import Action, ActionVerb, Plan, PlanRefused
from _project_surface import (
    GitConfig,
    HookBlock,
    HookSlot,
    Klass,
    Link,
    Scope,
    Seed,
    SurfaceSpec,
)

VERSION = "0.70.0"
MERGE_DRIVER_KEY = "merge.observations-jsonl.driver"
ARCH_BODY = 'touch "$REPO_ROOT/arch-block-ran"\n'
QUALITY_BODY = 'touch "$REPO_ROOT/quality-block-ran"\n'
BLOCK_BODIES = {"arch": ARCH_BODY, "quality": QUALITY_BODY}


def row(surface_id, policy, scope=Scope.LOCAL, klass=Klass.MACHINERY) -> SurfaceSpec:
    return SurfaceSpec(surface_id, scope, klass, policy, since=VERSION, changed_in=VERSION)


SHIM = row("hook-shim", HookSlot("praxion-run"))
PRE_COMMIT = row("hook-pre-commit", HookSlot("pre-commit"))
POST_MERGE = row("hook-post-merge", HookSlot("post-merge"))
MERGE_DRIVER = row("merge-driver", GitConfig(MERGE_DRIVER_KEY, '"{{PRAXION_RUN}}" merge %O %A %B'))
ARCH = row("hook-block-arch", HookBlock("pre-commit", "arch"))
SIDECAR_LINK = row("sidecar-link", Link(".ai-state", ".praxion-state/.ai-state"))
GITIGNORE = row(
    "gitignore", Seed(".gitignore", "templates/gitignore"), Scope.COMMITTED, Klass.RECORD
)
LOCAL_ROWS = (SHIM, PRE_COMMIT, POST_MERGE, MERGE_DRIVER)


def act(spec, verb=ActionVerb.ADD, path=".git/hooks/x") -> Action:
    return Action(0, spec.id, verb, path, None, None, spec.scope)


def plan_of(*specs, verb=ActionVerb.ADD) -> Plan:
    return Plan(tuple(act(spec, verb) for spec in specs), None, VERSION, "contract-digest")


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return done.stdout


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    """A repository with committed content and none of this clone's machinery."""
    root = tmp_path / "clone"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@t.t")
    git(root, "config", "user.name", "t")
    (root / "README.md").write_text("kept\n")
    git(root, "add", "README.md")
    git(root, "commit", "-q", "-m", "init")
    return root


@pytest.fixture
def plugin_root(tmp_path: Path) -> Path:
    root = tmp_path / "plugin"
    assets = root / "scripts" / "assets"
    assets.mkdir(parents=True)
    (assets / "praxion-precommit-hook.sh.tmpl").write_text("#!/usr/bin/env bash\nexit 0\n")
    return root


def hook_names(clone: Path) -> set:
    return {path.name for path in (clone / ".git" / "hooks").iterdir() if path.is_file()}


def test_a_local_only_apply_in_a_fresh_clone_changes_no_tracked_file_and_installs_the_hooks(
    clone, plugin_root
):
    messages = apply_local(plan_of(*LOCAL_ROWS), LOCAL_ROWS, clone, plugin_root, BLOCK_BODIES)
    assert git(clone, "status", "--porcelain") == ""
    assert {"pre-commit", "post-merge", "praxion-run"} <= hook_names(clone)
    assert (
        git(clone, "config", "--get", MERGE_DRIVER_KEY)
        .strip()
        .endswith('praxion-run" merge_driver_observations.py %O %A %B')
    )
    assert messages


def test_a_hook_slot_no_selected_row_names_keeps_its_hook_byte_identical(clone, plugin_root):
    slot = clone / ".git" / "hooks" / "pre-commit"
    slot.write_bytes(b"#!/bin/sh\n# another manager's hook\n")
    rows = (SHIM, POST_MERGE, MERGE_DRIVER)

    apply_local(plan_of(*rows), rows, clone, plugin_root, BLOCK_BODIES)

    assert slot.read_bytes() == b"#!/bin/sh\n# another manager's hook\n"
    assert "post-merge" in hook_names(clone)


def test_a_committed_action_in_the_plan_writes_nothing(clone, plugin_root):
    plan = plan_of(GITIGNORE, *LOCAL_ROWS)
    apply_local(plan, (GITIGNORE, *LOCAL_ROWS), clone, plugin_root, BLOCK_BODIES)
    assert not (clone / ".gitignore").exists()


def test_a_chosen_capabilitys_block_lands_in_the_installed_pre_commit(clone, plugin_root):
    rows = (*LOCAL_ROWS, ARCH)
    apply_local(plan_of(*rows), rows, clone, plugin_root, BLOCK_BODIES)
    gate = (clone / ".git" / "hooks" / "pre-commit").read_text()
    assert ARCH_BODY in gate
    assert "praxion:arch" in gate


def test_a_capability_the_answers_do_not_choose_leaves_its_block_out(clone, plugin_root):
    rows = (*LOCAL_ROWS, ARCH)
    apply_local(plan_of(*rows), rows, clone, plugin_root, BLOCK_BODIES)
    assert QUALITY_BODY not in (clone / ".git" / "hooks" / "pre-commit").read_text()


def test_a_chained_gate_beside_a_foreign_manager_carries_the_chosen_block(clone, plugin_root):
    (clone / ".husky" / "_").mkdir(parents=True)
    git(clone, "config", "core.hooksPath", ".husky/_")
    rows = (*LOCAL_ROWS, ARCH)
    apply_local(plan_of(*rows), rows, clone, plugin_root, BLOCK_BODIES)
    wrapper_dir = Path(git(clone, "config", "--get", "core.hooksPath").strip())
    assert ARCH_BODY in (wrapper_dir / GATE_FILENAME).read_text()


def test_applying_again_leaves_every_hook_byte_identical(clone, plugin_root):
    rows = (*LOCAL_ROWS, ARCH)
    plan = plan_of(*rows)
    apply_local(plan, rows, clone, plugin_root, BLOCK_BODIES)
    hooks_dir = clone / ".git" / "hooks"
    before = {name: (hooks_dir / name).read_bytes() for name in hook_names(clone)}
    apply_local(plan, rows, clone, plugin_root, BLOCK_BODIES)
    assert {name: (hooks_dir / name).read_bytes() for name in hook_names(clone)} == before


def test_a_plan_with_no_local_action_makes_no_hook_writer_call(clone, plugin_root):
    messages = apply_local(plan_of(GITIGNORE), (GITIGNORE, *LOCAL_ROWS), clone, plugin_root, {})
    assert messages == ()
    assert "praxion-run" not in hook_names(clone)


def test_a_plan_holding_only_links_is_left_to_the_sidecar_step(clone, plugin_root):
    messages = apply_local(plan_of(SIDECAR_LINK), (SIDECAR_LINK,), clone, plugin_root, {})
    assert messages == ()
    assert "praxion-run" not in hook_names(clone)


def test_an_untouched_local_action_makes_no_hook_writer_call(clone, plugin_root):
    plan = plan_of(PRE_COMMIT, verb=ActionVerb.UNTOUCHED)
    assert apply_local(plan, LOCAL_ROWS, clone, plugin_root, {}) == ()
    assert "praxion-run" not in hook_names(clone)


def test_an_unresolvable_hooks_path_refuses_naming_the_cause_and_the_fix(clone, plugin_root):
    git(clone, "config", "core.hooksPath", "does/not/exist")
    with pytest.raises(PlanRefused) as refused:
        apply_local(plan_of(*LOCAL_ROWS), LOCAL_ROWS, clone, plugin_root, BLOCK_BODIES)
    assert refused.value.code == "hooks-refused"
    assert "core.hooksPath" in refused.value.cause
    assert refused.value.fixes[0].startswith("fix core.hooksPath")


def test_a_chosen_capability_without_a_block_body_is_refused_before_any_write(clone, plugin_root):
    rows = (*LOCAL_ROWS, ARCH)
    with pytest.raises(ValueError, match="no block body for capability 'arch'"):
        apply_local(plan_of(*rows), rows, clone, plugin_root, {})
    assert "praxion-run" not in hook_names(clone)


def test_a_block_row_for_a_slot_that_is_not_composed_is_refused():
    pre_push = row("hook-block-arch", HookBlock("pre-push", "arch"))
    with pytest.raises(ValueError, match="takes no blocks"):
        chosen_blocks((pre_push,), BLOCK_BODIES)
