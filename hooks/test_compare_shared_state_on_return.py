"""`compare_shared_state_on_return.py` compares the shared state when an agent ends.

The comparison itself is judged in `scripts/test_shared_state_command.py` and the acceptance
scenarios; this file judges the adapter's decisions. Each test runs the real hook as a subprocess
inside a scratch plugin tree whose `scripts/shared_state.py` is a stand-in that records how it was
called and exits as told, so the tests see what the hook asks for and how it relays the answer.
The background mode reads the pipeline's store through the real `_*.py` modules of `scripts/`,
copied beside the stand-in.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = HOOKS_DIR.parent / "scripts"
HOOK_FILES = ("compare_shared_state_on_return.py", "_hook_utils.py")
HOOK_TIMEOUT_SECONDS = 60

STAND_IN_EXIT_ENV = "STAND_IN_EXIT"
STAND_IN_REPORT_ENV = "STAND_IN_REPORT"
STAND_IN_CALLS_ENV = "STAND_IN_CALLS"
STAND_IN = """\
import json, os, sys
with open(os.environ["STAND_IN_CALLS"], "a", encoding="utf-8") as calls:
    calls.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd()}) + "\\n")
print(os.environ.get("STAND_IN_REPORT", ""))
sys.exit(int(os.environ["STAND_IN_EXIT"]))
"""
SLUG = "env-safety"
DISTURBANCE_REPORT = "environment-disturbed: pre-rebase was added"


@dataclass(frozen=True)
class Tree:
    """A scratch plugin tree and the checkout a session works in."""

    root: Path
    checkout: Path

    @property
    def calls(self) -> list[dict]:
        log = self.root / "calls.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def tree(tmp_path: Path) -> Tree:
    hooks = tmp_path / "plugin" / "hooks"
    scripts = tmp_path / "plugin" / "scripts"
    checkout = tmp_path / "checkout"
    for directory in (hooks, scripts, checkout):
        directory.mkdir(parents=True)
    for name in HOOK_FILES:
        shutil.copy(HOOKS_DIR / name, hooks / name)
    for module in SCRIPTS_DIR.glob("_*.py"):
        shutil.copy(module, scripts / module.name)
    (scripts / "shared_state.py").write_text(STAND_IN, encoding="utf-8")
    return Tree(root=tmp_path, checkout=checkout)


def _payload(tree: Tree, *, prompt: object = None, status: str = "completed", **fields) -> dict:
    if prompt is None:
        prompt = f"Task slug: {SLUG}\n\nExplore and report."
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Agent",
        "cwd": str(tree.checkout),
        "tool_input": {"subagent_type": "researcher", "prompt": prompt},
        "tool_response": {"status": status, "agentId": "agent-1"},
    }
    payload.update(fields)
    return payload


def _run(tree: Tree, stdin: object, *, exit_code: int = 0, report: str = ""):
    raw = stdin if isinstance(stdin, str) else json.dumps(stdin)
    env = {
        **os.environ,
        STAND_IN_EXIT_ENV: str(exit_code),
        STAND_IN_REPORT_ENV: report,
        STAND_IN_CALLS_ENV: str(tree.root / "calls.jsonl"),
    }
    return subprocess.run(
        [sys.executable, str(tree.root / "plugin" / "hooks" / HOOK_FILES[0])],
        input=raw,
        capture_output=True,
        text=True,
        cwd=tree.root,
        env=env,
        timeout=HOOK_TIMEOUT_SECONDS,
        check=False,
    )


def test_a_background_launch_is_not_compared(tree):
    done = _run(tree, _payload(tree, status="async_launched"), exit_code=1)

    assert (done.returncode, done.stderr) == (0, "")
    assert tree.calls == []


@pytest.mark.parametrize(
    "prompt",
    [
        "Task slug: env-safety\nSpawn request: s30-a1-implement\nRead the step first.",
        "Spawn request: s30-a1-implement\nTask slug: env-safety\n",
    ],
)
def test_a_spawn_the_driver_issued_is_not_compared(tree, prompt):
    done = _run(tree, _payload(tree, prompt=prompt), exit_code=1)

    assert (done.returncode, done.stderr) == (0, "")
    assert tree.calls == []


def test_a_spawn_request_mentioned_inside_a_line_does_not_make_a_driven_spawn(tree):
    prompt = f"Task slug: {SLUG}\n\nExplain what a Spawn request: line is."

    _run(tree, _payload(tree, prompt=prompt))

    assert len(tree.calls) == 1


@pytest.mark.parametrize("prompt", ["Explore the repository and report.", "Task slug:\nDo it."])
def test_a_prompt_that_states_no_task_slug_is_not_compared(tree, prompt):
    done = _run(tree, _payload(tree, prompt=prompt), exit_code=1)

    assert (done.returncode, done.stderr) == (0, "")
    assert tree.calls == []


def test_a_disturbance_prints_the_report_on_stderr_and_exits_2(tree):
    done = _run(tree, _payload(tree), exit_code=1, report=DISTURBANCE_REPORT)

    assert done.returncode == 2, done.stderr
    assert DISTURBANCE_REPORT in done.stderr
    assert done.stdout == ""


def test_an_undisturbed_return_exits_0_and_says_nothing(tree):
    done = _run(tree, _payload(tree), exit_code=0, report="the shared state matches")

    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_the_comparison_is_asked_for_at_the_agent_return_in_the_payloads_checkout(tree):
    _run(tree, _payload(tree))

    (call,) = tree.calls
    assert call["argv"] == ["check", SLUG, "--at", "agent-return", "--agent", "researcher"]
    assert Path(call["cwd"]).resolve() == tree.checkout.resolve()


def test_an_agent_the_payload_does_not_name_is_compared_under_a_generic_name(tree):
    payload = _payload(tree)
    payload["tool_input"].pop("subagent_type")

    _run(tree, payload)

    assert tree.calls[0]["argv"][-2:] == ["--agent", "agent"]


def test_a_comparison_that_cannot_read_the_state_fails_open_with_one_line(tree):
    done = _run(tree, _payload(tree), exit_code=2, report="cannot read the reference")

    assert done.returncode == 0
    assert len(done.stderr.splitlines()) == 1
    assert "cannot read the reference" in done.stderr


def test_a_comparison_that_crashed_with_no_report_fails_open_with_one_line(tree):
    done = _run(tree, _payload(tree), exit_code=1, report="")

    assert done.returncode == 0
    assert len(done.stderr.splitlines()) == 1
    assert "could not run" in done.stderr


@pytest.mark.parametrize("raw", ["not json", "[]", ""])
def test_a_payload_the_hook_cannot_read_fails_open_with_one_line(tree, raw):
    done = _run(tree, raw, exit_code=1)

    assert done.returncode == 0
    assert len(done.stderr.splitlines()) == 1
    assert tree.calls == []


def test_a_payload_without_a_working_directory_fails_open_with_one_line(tree):
    payload = _payload(tree)
    payload.pop("cwd")

    done = _run(tree, payload, exit_code=1)

    assert done.returncode == 0
    assert len(done.stderr.splitlines()) == 1
    assert tree.calls == []


def test_a_missing_comparison_command_fails_open_with_one_line(tree):
    (tree.root / "plugin" / "scripts" / "shared_state.py").unlink()

    done = _run(tree, _payload(tree), exit_code=1)

    assert done.returncode == 0
    assert len(done.stderr.splitlines()) == 1


# --- the background end: SubagentStop ---------------------------------------------------------

ACTIVE_REFERENCE_TEXT = "not json"  # a reference nobody can read counts as active


def _hold_a_reference(tree: Tree, slug: str) -> None:
    store = tree.checkout / ".ai-work" / slug / "shared-state"
    store.mkdir(parents=True)
    (store / "reference.json").write_text(ACTIVE_REFERENCE_TEXT, encoding="utf-8")


def _stop_payload(tree: Tree, **fields) -> dict:
    payload = {
        "hook_event_name": "SubagentStop",
        "cwd": str(tree.checkout),
        "agent_id": "agent-1",
        "agent_type": "researcher",
    }
    payload.update(fields)
    return payload


def test_a_background_end_is_compared_for_the_one_pipeline_holding_a_reference(tree):
    _hold_a_reference(tree, SLUG)

    done = _run(tree, _stop_payload(tree))

    (call,) = tree.calls
    assert call["argv"] == ["check", SLUG, "--at", "agent-return", "--agent", "researcher"]
    assert Path(call["cwd"]).resolve() == tree.checkout.resolve()
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_a_background_end_in_a_checkout_with_no_reference_is_not_compared(tree):
    done = _run(tree, _stop_payload(tree), exit_code=1, report=DISTURBANCE_REPORT)

    assert (done.returncode, done.stderr) == (0, "")
    assert tree.calls == []


def test_a_background_end_with_several_active_references_is_not_compared(tree):
    _hold_a_reference(tree, SLUG)
    _hold_a_reference(tree, "other-task")

    done = _run(tree, _stop_payload(tree), exit_code=1, report=DISTURBANCE_REPORT)

    assert (done.returncode, done.stderr) == (0, "")
    assert tree.calls == []


def test_a_background_disturbance_is_left_to_the_comparison_and_exits_0_silently(tree):
    _hold_a_reference(tree, SLUG)

    done = _run(tree, _stop_payload(tree), exit_code=1, report=DISTURBANCE_REPORT)

    assert len(tree.calls) == 1
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_a_background_end_the_payload_does_not_name_is_compared_under_a_generic_name(tree):
    _hold_a_reference(tree, SLUG)
    payload = _stop_payload(tree)
    payload.pop("agent_type")

    _run(tree, payload)

    assert tree.calls[0]["argv"][-2:] == ["--agent", "agent"]


def test_a_background_comparison_that_cannot_read_the_state_fails_open_with_one_line(tree):
    _hold_a_reference(tree, SLUG)

    done = _run(tree, _stop_payload(tree), exit_code=2, report="cannot read the reference")

    assert done.returncode == 0
    assert len(done.stderr.splitlines()) == 1
    assert "cannot read the reference" in done.stderr
