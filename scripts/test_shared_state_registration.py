"""The shared-state judge is registered where the harness runs it, and runs through the gate.

Behavior is judged in `test__shared_state_gate.py` and the acceptance scenarios; this file pins the
wiring: the fourth `--blocking` entry of the `Bash` `PreToolUse` group, the executable bits a
registered command needs, and one real pass through `hooks/commit_gate.sh` over a scratch checkout
(its HOME under `tmp_path`, a `python3` stand-in that is this interpreter) for a commit that is let
through and one that is refused.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT_VAR = "${CLAUDE_PLUGIN_ROOT}"
GATE_PREFIX = f"{PLUGIN_ROOT_VAR}/hooks/commit_gate.sh --blocking {PLUGIN_ROOT_VAR}/scripts/"
SHARED_STATE_COMMAND = f"{GATE_PREFIX}shared_state.py"
BLOCKING_ORDER = (
    "check_id_citation_discipline.py",
    "check_decision_records.py",
    "check_token_ratchet.py",
    "shared_state.py",
)
EXECUTABLES = ("hooks/commit_gate.sh", "scripts/shared_state.py")
SLUG = "loop-task"
COMMIT_PAYLOAD = {"tool_name": "Bash", "tool_input": {"command": "git commit -q -m 'chore: x'"}}
GATE_TIMEOUT_SECONDS = 120


def _bash_group() -> dict:
    registry = json.loads((REPO_ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
    return next(g for g in registry["hooks"]["PreToolUse"] if g.get("matcher") == "Bash")


def test_the_judge_is_the_fourth_blocking_entry_of_the_bash_group_with_its_timeout():
    entries = [h for h in _bash_group()["hooks"] if GATE_PREFIX in h["command"]]

    assert [e["command"].removeprefix(GATE_PREFIX) for e in entries] == list(BLOCKING_ORDER)
    assert entries[-1]["command"] == SHARED_STATE_COMMAND
    assert entries[-1]["timeout"] == 20


def test_the_return_comparison_is_the_one_synchronous_hook_of_the_agent_post_tool_group():
    registry = json.loads((REPO_ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
    groups = [g for g in registry["hooks"]["PostToolUse"] if g.get("matcher") == "Agent|Task"]

    (group,) = groups
    (entry,) = group["hooks"]
    assert entry["command"] == f"python3 {PLUGIN_ROOT_VAR}/hooks/compare_shared_state_on_return.py"
    assert entry["async"] is False
    assert entry["timeout"] == 20
    assert (REPO_ROOT / "hooks/compare_shared_state_on_return.py").is_file()


def test_the_background_end_comparison_is_a_synchronous_subagent_stop_entry_of_its_own():
    registry = json.loads((REPO_ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
    command = f"python3 {PLUGIN_ROOT_VAR}/hooks/compare_shared_state_on_return.py"
    groups = [
        g
        for g in registry["hooks"]["SubagentStop"]
        if any(h["command"] == command for h in g["hooks"])
    ]

    (group,) = groups
    (entry,) = group["hooks"]
    assert group["matcher"] == ""
    assert (entry["async"], entry["timeout"]) == (False, 10)


@pytest.mark.parametrize("relative", EXECUTABLES)
def test_a_registered_command_is_executable(relative):
    assert os.access(REPO_ROOT / relative, os.X_OK), f"{relative} is not executable"


def _run_through_the_gate(
    tmp_path: Path, reference_text: str | None
) -> subprocess.CompletedProcess:
    home = tmp_path / "home"
    bin_dir = tmp_path / "bin"
    checkout = tmp_path / "checkout"
    for directory in (home, bin_dir, checkout):
        directory.mkdir()
    python = bin_dir / "python3"
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    python.chmod(0o755)
    env = {"HOME": str(home), "PATH": f"{bin_dir}:/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", "init", "-q", str(checkout)], check=True, env=env, capture_output=True)
    if reference_text is not None:
        store = checkout / ".ai-work" / SLUG / "shared-state"
        store.mkdir(parents=True)
        (store / "reference.json").write_text(reference_text, encoding="utf-8")
    return subprocess.run(
        [
            str(REPO_ROOT / "hooks/commit_gate.sh"),
            "--blocking",
            str(REPO_ROOT / "scripts/shared_state.py"),
        ],
        input=json.dumps(COMMIT_PAYLOAD),
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        timeout=GATE_TIMEOUT_SECONDS,
        check=False,
    )


def test_a_commit_in_a_checkout_with_no_reference_goes_through_the_registered_gate(tmp_path):
    done = _run_through_the_gate(tmp_path, reference_text=None)

    assert done.returncode == 0, done.stderr
    assert done.stdout == ""


def test_a_commit_with_an_unreadable_reference_is_blocked_by_the_registered_gate(tmp_path):
    done = _run_through_the_gate(tmp_path, reference_text="not json")

    assert done.returncode == 2, done.stderr
    assert "environment-disturbed" in done.stderr
    assert SLUG in done.stderr
