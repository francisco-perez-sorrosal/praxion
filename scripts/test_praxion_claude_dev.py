"""Tests for `praxion-claude-dev`'s choice of plugin source: the Praxion checkout the session starts
in, else `PRAXION_DEV_PLUGIN_DIR`, else the checkout the launcher lives in.

Each case runs the real launcher with a scratch `HOME`, `TMPDIR` and `PATH` whose `claude` records its
argv instead of starting a session, so nothing outside `tmp_path` is read or written.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parent / "praxion-claude-dev"
TIMEOUT_SECONDS = 120
RECORDING_CLAUDE = '#!/bin/sh\necho "$@" >> "$CLAUDE_CALLS"\nexit 1\n'
MANAGED_PREFIXES = ("CLAUDE", "PRAXION_", "GIT_", "ANTHROPIC_")
OVERLAY_NAME = "praxion-claude-dev-settings-overlay.json"


@dataclass(frozen=True)
class Launch:
    argv: str
    stderr: str
    returncode: int


def _checkout(root: Path, plugin_name: str = "praxion", *, as_git_repo: bool = False) -> Path:
    manifest = root / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"name": plugin_name}) + "\n", encoding="utf-8")
    if as_git_repo:
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    return root


def _launcher_checkout(tmp_path: Path) -> Path:
    """A Praxion checkout holding its own copy of the launcher: the checkout the launcher lives in."""
    root = _checkout(tmp_path / "launcher-checkout")
    (root / "scripts").mkdir()
    shutil.copy2(LAUNCHER, root / "scripts" / "praxion-claude-dev")
    return root


def _launch(tmp_path: Path, cwd: Path, *, launcher: Path = LAUNCHER, **extra_env: str) -> Launch:
    stub_dir = tmp_path / "stub-bin"
    stub_dir.mkdir(exist_ok=True)
    stub = stub_dir / "claude"
    stub.write_text(RECORDING_CLAUDE, encoding="utf-8")
    stub.chmod(0o755)
    calls = tmp_path / "claude-calls.log"
    (tmp_path / "tmp").mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(MANAGED_PREFIXES)}
    env.update(
        HOME=str(tmp_path / "home"),
        TMPDIR=str(tmp_path / "tmp"),
        PATH=f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
        CLAUDE_CALLS=str(calls),
        **extra_env,
    )
    proc = subprocess.run(
        [str(launcher)],
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
        check=False,
    )
    argv = calls.read_text(encoding="utf-8") if calls.exists() else ""
    return Launch(argv, proc.stderr, proc.returncode)


def _loaded_plugin_dir(launch: Launch) -> Path:
    words = launch.argv.split()
    return Path(words[words.index("--plugin-dir") + 1]).resolve()


def test_a_session_started_in_a_praxion_checkout_loads_that_checkout_over_the_override(tmp_path):
    worktree = _checkout(tmp_path / "praxion-wt", as_git_repo=True)
    override = _checkout(tmp_path / "override")
    (worktree / "src" / "deep").mkdir(parents=True)

    launch = _launch(tmp_path, worktree / "src" / "deep", PRAXION_DEV_PLUGIN_DIR=str(override))

    assert _loaded_plugin_dir(launch) == worktree.resolve(), launch.argv


def test_a_session_started_in_a_repository_that_is_not_praxion_loads_the_override(tmp_path):
    other_repo = _checkout(tmp_path / "other", plugin_name="not-praxion", as_git_repo=True)
    override = _checkout(tmp_path / "override")

    launch = _launch(tmp_path, other_repo, PRAXION_DEV_PLUGIN_DIR=str(override))

    assert _loaded_plugin_dir(launch) == override.resolve(), launch.argv


def test_a_session_started_outside_any_repository_loads_the_checkout_the_launcher_lives_in(
    tmp_path,
):
    launcher_checkout = _launcher_checkout(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    launch = _launch(
        tmp_path, elsewhere, launcher=launcher_checkout / "scripts" / "praxion-claude-dev"
    )

    assert _loaded_plugin_dir(launch) == launcher_checkout.resolve(), launch.argv


def test_the_checkout_loaded_is_named_on_stderr_with_the_reason(tmp_path):
    worktree = _checkout(tmp_path / "praxion-wt", as_git_repo=True)

    launch = _launch(tmp_path, worktree)

    assert str(worktree.resolve()) in launch.stderr, launch.stderr
    assert "starts in" in launch.stderr, launch.stderr


def test_a_directory_without_a_praxion_manifest_is_refused_before_any_session_starts(tmp_path):
    not_a_checkout = tmp_path / "not-a-checkout"
    not_a_checkout.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    launch = _launch(tmp_path, elsewhere, PRAXION_DEV_PLUGIN_DIR=str(not_a_checkout))

    assert launch.returncode == 1, launch.stderr
    assert "does not look like the Praxion repo root" in launch.stderr, launch.stderr
    assert launch.argv == "", launch.argv


def test_the_marketplace_copy_stays_disabled_for_the_session(tmp_path):
    worktree = _checkout(tmp_path / "praxion-wt", as_git_repo=True)

    launch = _launch(tmp_path, worktree)

    overlay = Path(launch.argv.split()[launch.argv.split().index("--settings") + 1])
    assert json.loads(overlay.read_text(encoding="utf-8"))["enabledPlugins"] == {
        "praxion@bit-agora": False
    }, launch.argv
    assert overlay.name == OVERLAY_NAME
