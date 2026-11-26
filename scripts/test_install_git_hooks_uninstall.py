"""Tests for `install_git_hooks.uninstall`: what taking Praxion's hook chain out of a repository
leaves behind. Every repository is built under `tmp_path`; the plugin is a tmp_path tree."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import install_git_hooks as hooks  # noqa: E402
from _project_renders import HISTORY_TEMPLATE  # noqa: E402

MERGE_DRIVER_KEY = "merge.observations-jsonl.driver"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )


def _git_config(repo: Path, key: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "config", "--get", key], capture_output=True, text=True
    ).stdout.strip()


def _write_and_chmod(path: Path, content: str) -> None:
    path.write_text(content)
    path.chmod(0o755)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@t.t")
    _git(root, "config", "user.name", "t")
    (root / "README.md").write_text("x\n")
    _git(root, "add", "README.md")
    _git(root, "commit", "-q", "-m", "init")
    return root


@pytest.fixture
def plugin_root(tmp_path: Path) -> Path:
    root = tmp_path / "plugin"
    (root / "scripts" / "assets").mkdir(parents=True)
    _write_and_chmod(
        root / "scripts" / hooks.FINALIZE_DISPATCHER,
        '#!/usr/bin/env bash\necho "dispatch:$(basename "$0")" >&2\nexit 0\n',
    )
    _write_and_chmod(
        root / "scripts" / "assets" / "praxion-precommit-hook.sh.tmpl",
        "#!/usr/bin/env bash\nexit 0\n",
    )
    return root


class TestUninstall:
    def test_uninstall_restores_pre_praxion_hookspath(self, repo, plugin_root):
        (repo / ".husky" / "_").mkdir(parents=True)
        _git(repo, "config", "core.hooksPath", ".husky/_")
        hooks.install_or_heal(repo, "install", plugin_root, hooks.NO_CAPABILITY_BLOCKS)

        result = hooks.uninstall(repo)
        assert result.changed
        current = _git(repo, "config", "--get", "core.hooksPath").stdout.strip()
        assert current == ".husky/_"
        assert not hooks.wrapper_dir_path(repo).exists()

    def test_uninstall_restores_backup_for_wrapper_file(self, repo, plugin_root):
        hooks_dir = repo / ".git" / "hooks"
        _write_and_chmod(hooks_dir / "pre-commit", "#!/usr/bin/env bash\necho custom\nexit 0\n")
        original = (hooks_dir / "pre-commit").read_text()
        hooks.install_or_heal(repo, "install", plugin_root, hooks.NO_CAPABILITY_BLOCKS)

        hooks.uninstall(repo)
        assert (hooks_dir / "pre-commit").read_text() == original
        assert not (hooks_dir / "pre-commit.pre-praxion").exists()

    def test_uninstall_removes_fresh_install_with_no_backup(self, repo, plugin_root):
        hooks.install_or_heal(repo, "install", plugin_root, hooks.NO_CAPABILITY_BLOCKS)
        result = hooks.uninstall(repo)
        assert result.changed
        assert not (repo / ".git" / "hooks" / "pre-commit").exists()

    def test_uninstall_takes_out_a_gate_an_earlier_release_wrote_when_it_knows_the_history(
        self, repo, plugin_root
    ):
        past_gate = "#!/usr/bin/env bash\n# an earlier release's commit gate\nexit 0\n"
        history = plugin_root / HISTORY_TEMPLATE
        history.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(past_gate.encode()).hexdigest()
        history.write_text(
            json.dumps({"surfaces": {}, "hooks": {"pre-commit": {"0.68.0": digest}}})
        )
        slot = repo / ".git" / "hooks" / "pre-commit"
        _write_and_chmod(slot, past_gate)

        hooks.uninstall(repo)
        assert slot.read_text() == past_gate, "without the history it is the team's, so it stays"

        hooks.uninstall(repo, plugin_root)
        assert not slot.exists()

    def test_uninstall_touches_only_the_slots_it_is_given(self, repo, plugin_root):
        hooks.install_or_heal(repo, "install", plugin_root, hooks.NO_CAPABILITY_BLOCKS)
        hooks_dir = repo / ".git" / "hooks"

        hooks.uninstall(repo, hook_names=("post-merge",))

        assert not (hooks_dir / "post-merge").exists()
        assert (hooks_dir / "pre-commit").is_file()
        assert (hooks_dir / "post-commit").is_file()

    def test_uninstall_removes_the_shim_and_the_driver_it_set(self, repo, plugin_root):
        hooks.install_or_heal(repo, "install", plugin_root, hooks.NO_CAPABILITY_BLOCKS)
        hooks.uninstall(repo)
        assert not (repo / ".git" / "hooks" / "praxion-run").exists()
        assert _git_config(repo, MERGE_DRIVER_KEY) == ""

    def test_uninstall_leaves_a_merge_driver_that_is_not_praxions(self, repo, plugin_root):
        hooks.install_or_heal(repo, "install", plugin_root, hooks.NO_CAPABILITY_BLOCKS)
        _git(repo, "config", MERGE_DRIVER_KEY, "team-merge %O %A %B")
        hooks.uninstall(repo)
        assert _git_config(repo, MERGE_DRIVER_KEY) == "team-merge %O %A %B"
