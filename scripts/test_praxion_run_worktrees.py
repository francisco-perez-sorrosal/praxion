"""In a Praxion checkout with linked worktrees, the `praxion-run` shim runs the main working
tree's scripts, whichever worktree fires the hook.

The worktrees share one hooks directory, so a hook fired in a worktree branched before the
dispatcher read its hook name from the environment would otherwise run that worktree's
old dispatcher, which dispatches on its invocation name and does nothing. Every repository
here is built under `tmp_path`, with a scratch `HOME`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import _contract_machinery as machinery
import pytest

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "claude" / "project-contract" / "templates").is_dir()
)
DISPATCHER = "scripts/git-finalize-hook.sh"
MAIN_DISPATCHER = '#!/bin/sh\necho "main dispatcher ran $PRAXION_HOOK_NAME"\n'
# The dispatcher's shape before it read PRAXION_HOOK_NAME: under the shim its name is its own.
OLD_BASENAME_DISPATCHER = (
    '#!/bin/sh\ncase "$(basename "$0")" in\n'
    '  post-commit) echo "worktree dispatcher ran post-commit" ;;\n'
    "  *) exit 0 ;;\n"
    "esac\n"
)
WORKTREE_DISPATCHER = '#!/bin/sh\necho "worktree dispatcher ran $PRAXION_HOOK_NAME"\n'
IDENTITY = {
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    home = tmp_path / "home"
    home.mkdir()
    ambient = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_") and key not in {"CLAUDE_CONFIG_DIR", "PRAXION_HOOK_NAME"}
    }
    return {**ambient, **IDENTITY, "HOME": str(home)}


def _git(repo: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args], env=env, capture_output=True, text=True, check=True
    )


def _write_executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


def _install_finalize_hook(repo: Path, hook_name: str) -> None:
    """The shim and one finalize hook in the hooks directory every worktree shares."""
    hooks = repo / ".git" / "hooks"
    shutil.copy(PLUGIN_ROOT / machinery.SHIM_TEMPLATE, hooks / machinery.SHIM_NAME)
    shutil.copy(PLUGIN_ROOT / machinery.FINALIZE_HOOK_TEMPLATE, hooks / hook_name)
    for name in (machinery.SHIM_NAME, hook_name):
        (hooks / name).chmod(0o755)


@pytest.fixture
def praxion_with_old_worktree(tmp_path: Path, env: dict[str, str]) -> Path:
    """A Praxion-shaped main tree and a linked worktree whose dispatcher is the old form."""
    main = tmp_path / "praxion"
    main.mkdir()
    _git(main, env, "init", "-q", "-b", "main")
    (main / ".claude-plugin").mkdir()
    (main / ".claude-plugin" / "plugin.json").write_text('{"name": "praxion"}\n', encoding="utf-8")
    _write_executable(main / DISPATCHER, MAIN_DISPATCHER)
    _git(main, env, "add", "-A")
    _git(main, env, "commit", "-q", "-m", "init")
    worktree = tmp_path / "old-worktree"
    _git(main, env, "worktree", "add", "-q", "-b", "old", str(worktree))
    _write_executable(worktree / DISPATCHER, OLD_BASENAME_DISPATCHER)
    _install_finalize_hook(main, "post-commit")
    return worktree


def test_a_finalize_hook_fired_in_a_worktree_runs_the_main_trees_dispatcher(
    praxion_with_old_worktree: Path, env: dict[str, str]
) -> None:
    result = _git(praxion_with_old_worktree, env, "commit", "-q", "--allow-empty", "-m", "wt")

    hook_output = result.stdout + result.stderr
    assert "main dispatcher ran post-commit" in hook_output, hook_output
    assert "worktree dispatcher" not in hook_output, hook_output


def test_in_the_main_tree_the_hook_runs_its_own_dispatcher(
    praxion_with_old_worktree: Path, env: dict[str, str], tmp_path: Path
) -> None:
    result = _git(tmp_path / "praxion", env, "commit", "-q", "--allow-empty", "-m", "main")

    assert "main dispatcher ran post-commit" in result.stdout + result.stderr


def test_a_worktree_whose_main_tree_is_no_praxion_checkout_runs_its_own_scripts(
    praxion_with_old_worktree: Path, env: dict[str, str], tmp_path: Path
) -> None:
    (tmp_path / "praxion" / ".claude-plugin" / "plugin.json").unlink()
    _write_executable(praxion_with_old_worktree / DISPATCHER, WORKTREE_DISPATCHER)

    result = _git(praxion_with_old_worktree, env, "commit", "-q", "--allow-empty", "-m", "wt")

    assert "worktree dispatcher ran post-commit" in result.stdout + result.stderr
