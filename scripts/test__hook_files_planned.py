"""The bytes planned for a hooks directory are the bytes the real installer writes there.

Each case builds a repository under `tmp_path` with git's configuration sandboxed, runs the real
installer, and compares every file it wrote with `planned_hook_files`: once for git's own hooks
directory, once for the wrapper directory a foreign `core.hooksPath` is adopted into. Nothing
outside `tmp_path` is read or written.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import install_git_hooks as writer  # noqa: E402
from _contract_machinery import SHIM_NAME  # noqa: E402
from _hook_files import GATE_FILENAME, PLUGIN_ROOT, planned_hook_files  # noqa: E402

BLOCKS = {"quality": "echo quality\n"}
PLAIN_NAMES = frozenset({SHIM_NAME, *writer.ALL_HOOK_NAMES})
WRAPPER_NAMES = frozenset({SHIM_NAME, GATE_FILENAME, *writer.ALL_HOOK_NAMES})


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    return root


def _plain_plan(blocks):
    return planned_hook_files(blocks, hook_names=writer.ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT)


def _adopt_foreign(repo: Path, blocks) -> tuple[Path, str]:
    foreign = repo.parent / "husky"
    foreign.mkdir()
    subprocess.run(
        ["git", "-C", str(repo), "config", "core.hooksPath", str(foreign)],
        check=True,
        capture_output=True,
    )
    writer.install_or_heal(repo, "install", PLUGIN_ROOT, blocks)
    return writer.wrapper_dir_path(repo), str(foreign)


def _wrapper_plan(blocks, delegate):
    return planned_hook_files(
        blocks,
        hook_names=writer.ALL_HOOK_NAMES,
        plugin_root=PLUGIN_ROOT,
        wrapper_delegate=delegate,
    )


def test_plain_hooks_directory_holds_the_planned_project_bytes(repo):
    writer.install_or_heal(repo, "install", PLUGIN_ROOT, BLOCKS)
    hooks = writer.hooks_dir_for(repo)

    written = {name: (hooks / name).read_bytes() for name in PLAIN_NAMES}

    assert written == {name: bodies[0] for name, bodies in _plain_plan(BLOCKS).items()}


def test_bare_installer_writes_a_gate_the_plan_lists_for_a_project_with_capabilities(repo):
    writer.install_or_heal(repo, "install", PLUGIN_ROOT, writer.NO_CAPABILITY_BLOCKS)
    written = (writer.hooks_dir_for(repo) / "pre-commit").read_bytes()

    assert written in _plain_plan(BLOCKS)["pre-commit"]
    assert written != _plain_plan(BLOCKS)["pre-commit"][0]


def test_wrapper_directory_holds_exactly_the_planned_files_and_bytes(repo):
    wrapper_dir, delegate = _adopt_foreign(repo, BLOCKS)

    written = {
        path.name: path.read_bytes()
        for path in wrapper_dir.iterdir()
        if path.name != writer.DELEGATE_RECORD_FILENAME
    }

    plan = _wrapper_plan(BLOCKS, delegate)
    assert written == {name: bodies[0] for name, bodies in plan.items()}


def test_bare_installer_writes_a_wrapper_directory_gate_the_plan_lists(repo):
    wrapper_dir, delegate = _adopt_foreign(repo, writer.NO_CAPABILITY_BLOCKS)

    written = (wrapper_dir / GATE_FILENAME).read_bytes()

    assert written in _wrapper_plan(BLOCKS, delegate)[GATE_FILENAME]


def test_plan_names_the_files_of_each_layout():
    assert set(_plain_plan(BLOCKS)) == PLAIN_NAMES
    assert set(_wrapper_plan(BLOCKS, "/somewhere")) == WRAPPER_NAMES


def test_plan_lists_one_gate_body_when_the_project_has_no_capability():
    assert len(_plain_plan({})["pre-commit"]) == 1


def test_plan_lists_the_project_gate_before_the_bare_one():
    project, bare = _plain_plan(BLOCKS)["pre-commit"]

    assert b"echo quality" in project
    assert b"echo quality" not in bare


def test_finalize_slots_hold_one_body_in_the_plain_layout():
    plan = _plain_plan(BLOCKS)

    assert {len(plan[name]) for name in writer.FINALIZE_HOOK_NAMES} == {1}


def test_planning_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    _plain_plan(BLOCKS)
    _wrapper_plan(BLOCKS, "/somewhere")

    assert list(tmp_path.iterdir()) == []
