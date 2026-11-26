"""Tests for the contract's profiles: the rows Praxion's own checkout (`plugin-source`) is brought
to beside a managed project's, the profile a snapshot reads from the checkout, and the root a run
inside a Praxion worktree reads.

The contract is loaded from this checkout, so the rows judged are the ones Praxion ships; the
root is read from real repositories built in `tmp_path`.
"""

from __future__ import annotations

import json
from pathlib import Path

import _project_contract as contract_module
import _project_snapshot as snap
import pytest
from _git_runner import run_git
from _project_answers import Answers
from _project_stamp import Profile
from _project_surface import Capability, Mode, Placement
from _state_repo import InRepo

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "claude" / "project-contract" / "templates").is_dir()
)
EVERY_CAPABILITY = Answers(Mode.FULL, Placement.IN_REPO, frozenset(Capability))
LEFT_OUT_HOOKS = {"hook-pre-commit"}
KEPT_MACHINERY = {
    "hook-shim",
    "merge-driver",
    "hook-post-merge",
    "hook-post-commit",
    "hook-post-checkout",
    "hook-post-rewrite",
}


@pytest.fixture(scope="module")
def contract() -> contract_module.Contract:
    return contract_module.load_contract(PLUGIN_ROOT)


def _ids(contract: contract_module.Contract, profile: Profile) -> set[str]:
    return {spec.id for spec in contract.select(EVERY_CAPABILITY, profile)}


def _left_out(contract: contract_module.Contract) -> set[str]:
    return _ids(contract, Profile.MANAGED) - _ids(contract, Profile.PLUGIN_SOURCE)


def test_plugin_source_takes_no_row_a_managed_project_does_not(contract):
    assert _ids(contract, Profile.PLUGIN_SOURCE) <= _ids(contract, Profile.MANAGED)


def _gate_block_ids(contract: contract_module.Contract) -> set[str]:
    return {
        spec.id
        for spec in contract.select(EVERY_CAPABILITY, Profile.MANAGED)
        if getattr(spec.policy, "slot", None) == "pre-commit"
    }


def _canonical_block_ids(contract: contract_module.Contract) -> set[str]:
    return {
        spec_id for spec_id in _ids(contract, Profile.MANAGED) if spec_id.startswith("claude-md-")
    }


def test_plugin_source_leaves_out_the_pre_commit_hook_and_the_gate_blocks_composed_into_it(
    contract,
):
    gate_blocks = _gate_block_ids(contract)

    assert gate_blocks, "the managed profile composes no commit-gate block to leave out"
    assert LEFT_OUT_HOOKS | gate_blocks <= _left_out(contract)


def test_plugin_source_leaves_out_every_canonical_claude_md_block(contract):
    blocks = _canonical_block_ids(contract)

    assert blocks, "the managed profile selects no canonical block to leave out"
    assert blocks <= _left_out(contract)


def test_plugin_source_leaves_out_nothing_but_the_pre_commit_slot_and_the_blocks(contract):
    named = LEFT_OUT_HOOKS | _gate_block_ids(contract) | _canonical_block_ids(contract)

    assert _left_out(contract) - named == set()


def test_plugin_source_keeps_the_shim_the_merge_driver_and_the_finalize_hooks(contract):
    assert KEPT_MACHINERY <= _ids(contract, Profile.PLUGIN_SOURCE)


def _snapshot(*, is_praxion_checkout: bool) -> snap.ProjectSnapshot:
    root = Path("/project")
    return snap.ProjectSnapshot(
        root=root,
        is_praxion_checkout=is_praxion_checkout,
        placement=InRepo(root, root / ".ai-state", root),
        stamp=None,
        surfaces={},
        hooks=snap.HookDirectory(root / ".git" / "hooks", None, {}),
        dirty_tracked_paths=frozenset(),
    )


@pytest.mark.parametrize(
    ("is_praxion_checkout", "profile"),
    [(True, Profile.PLUGIN_SOURCE), (False, Profile.MANAGED)],
    ids=["praxion-checkout", "any-other-project"],
)
def test_a_snapshot_reads_its_profile_from_the_checkout(is_praxion_checkout, profile):
    assert _snapshot(is_praxion_checkout=is_praxion_checkout).profile is profile


# --- The root a run reads -------------------------------------------------------------------


def _git(repo: Path, *args: str) -> None:
    result = run_git(repo, "-c", "user.name=t", "-c", "user.email=t@t", *args)
    assert result.returncode == 0, result.stderr


def _repository_with_worktree(tmp_path: Path, *, names_praxion: bool) -> tuple[Path, Path]:
    main = tmp_path / "main"
    main.mkdir()
    _git(main, "init", "-q")
    if names_praxion:
        manifest = main / snap.PLUGIN_MANIFEST
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps({"name": snap.PLUGIN_NAME}) + "\n")
        _git(main, "add", ".")
    _git(main, "commit", "-q", "--allow-empty", "-m", "x")
    linked = tmp_path / "linked"
    _git(main, "worktree", "add", "-q", str(linked))
    return main.resolve(), linked.resolve()


def test_a_run_in_a_praxion_worktree_subdirectory_reads_that_worktree(tmp_path):
    _, linked = _repository_with_worktree(tmp_path, names_praxion=True)
    deep = linked / "src" / "deep"
    deep.mkdir(parents=True)

    assert snap.project_root(deep) == linked


def test_a_run_in_another_projects_worktree_reads_its_main_checkout(tmp_path):
    main, linked = _repository_with_worktree(tmp_path, names_praxion=False)

    assert snap.project_root(linked) == main
