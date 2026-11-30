"""Tests for the comparison `record` makes once an agent has ended, before anything is gated
(``scripts/_step_loop_record.py``, ``scripts/_goal_record.py``, ``scripts/_step_loop_cli.py``).

The command cases run the real `step_loop.execute` over a small checkout built in ``tmp_path``,
with the agent's end stood in for (no transcript is written) and the shared state the suite's
per-test home gives it; a change to the checkout's git configuration is the disturbance. The
review and goal cases call their record functions directly, with the comparison stood in for.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import _goal_record as goal  # noqa: E402
import _step_loop_cli as cli  # noqa: E402
import _step_loop_record as rec  # noqa: E402
import step_loop  # noqa: E402
from _agent_transcript import Final, Read  # noqa: E402
from _plan_steps import parse_plan_steps  # noqa: E402
from _shared_state_store import StoreError  # noqa: E402
from _step_loop_action import Spawn, Stop  # noqa: E402
from _step_loop_environment import Clean, Disturbed  # noqa: E402
from _step_loop_render import RequestKey  # noqa: E402

SLUG = "demo"
SCRIPT = SCRIPT_DIR / "step_loop.py"
CAUSE = "environment-disturbed"
STEP = "Step "
REQUEST = "s1-a1-implement"
AGENT = "a1b2c3d4"
PLAN = (
    f"# Plan\n\n## Steps\n\n### {STEP}1: Do it\n\n**Assignee**: implementer\n"
    "**Files**: `src/one.py`\n**Check**: `python3 -m pytest -q` expects pass>=1 fail=0\n"
)
GOAL_PLAN = (
    f"# Plan\n\n## Steps\n\n### {STEP}1: Reach it\n\n**Assignee**: implementer\n"
    "**Files**: `src/one.py`\n**Check**: `python3 -m pytest -q` expects pass>=1 fail=0\n"
    "**Iterations**: 3\n"
)
WIP = f"# WIP\n\n## Progress\n\n- [ ] {STEP}1: Do it\n"


class GateReachedError(Exception):
    """Raised by a stand-in gate: the return got as far as being gated."""


@pytest.fixture(autouse=True)
def started_by_path_to_the_script(monkeypatch):
    monkeypatch.setattr(sys, "argv", [str(SCRIPT)])


def git(root, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True
    )


@pytest.fixture
def root(tmp_path):
    task = tmp_path / ".ai-work" / SLUG
    task.mkdir(parents=True)
    (task / "IMPLEMENTATION_PLAN.md").write_text(PLAN, encoding="utf-8")
    (task / "WIP.md").write_text(WIP, encoding="utf-8")
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "init")
    return tmp_path


@pytest.fixture
def ended(monkeypatch):
    """The agent has ended: its end is stood in for, and no gate may run unless a test says."""
    reading = Read(4, f"Spawn request: {REQUEST}", Final("done [COMPLETE]"), False)
    seen = rec.Sighting(Path("absent.jsonl"), reading, False, "done [COMPLETE]", True)
    monkeypatch.setattr(rec, "await_end", lambda *_, **__: seen)
    monkeypatch.setattr(rec, "run_gate", _refuse_the_gate)


def _refuse_the_gate(*_):
    raise AssertionError("the gate ran after a disturbed return")


def _gate_reached(*_):
    raise GateReachedError


def call(root, verb, *more):
    where = ["--repo-root", str(root), "--base-ref", "HEAD"]
    return step_loop.execute([verb, SLUG, *more, *where])


def record(root, marker="complete", *more):
    return call(
        root, "record", "--request", REQUEST, "--agent-id", AGENT, "--marker", marker, *more
    )


def issued_then_disturbed(root):
    """`next` takes the reference and issues the request; the agent then changes git's config."""
    assert call(root, "next").doc["outcome"] == "spawn"
    git(root, "config", "alias.co", "checkout")


def task_dir(root) -> Path:
    return root / ".ai-work" / SLUG


# --- A disturbed return is a stop for a person ------------------------------------------------


@pytest.mark.parametrize("marker", ["complete", "blocked", "conflict", "partial", "none"])
def test_a_disturbed_return_stops_needs_human_whatever_its_marker(root, ended, marker):
    issued_then_disturbed(root)

    reply = record(root, marker)

    assert (reply.doc["outcome"], reply.exit, reply.doc["stop"]["cause"]) == (
        "needs-human",
        2,
        CAUSE,
    ), reply.doc


def test_the_stop_names_the_step_whose_return_found_the_difference(root, ended):
    issued_then_disturbed(root)

    reply = record(root)

    assert reply.doc["stop"]["step"] == "1", reply.doc


def test_the_stop_points_at_the_disturbances_full_report(root, ended):
    issued_then_disturbed(root)

    reply = record(root)

    handoff = Path(reply.doc["stop"]["handoff"])
    assert handoff.name == "DISTURBANCE_1.md", handoff
    assert "alias.co" in handoff.read_text(encoding="utf-8")


def test_the_stop_resumes_with_the_same_record(root, ended):
    issued_then_disturbed(root)

    reply = record(root, "partial")

    resume = shlex.split(reply.doc["stop"]["resume"])
    expected = ["record", SLUG, "--request", REQUEST, "--agent-id", AGENT, "--marker", "partial"]
    start = resume.index("record")
    assert resume[start : start + len(expected)] == expected, resume


def test_a_resume_after_an_exited_session_repeats_that_assertion(root, ended):
    issued_then_disturbed(root)

    reply = record(root, "complete", "--session-exited")

    assert "--session-exited" in shlex.split(reply.doc["stop"]["resume"])


def test_a_disturbed_return_writes_no_ledger_record_and_keeps_the_request_pending(root, ended):
    issued_then_disturbed(root)

    reply = record(root)

    assert not (task_dir(root) / "ITERATION_LEDGER.jsonl").exists()
    assert f"request={REQUEST}" in (task_dir(root) / "WIP.md").read_text(encoding="utf-8")
    assert (reply.doc["recorded"]["ledger"], reply.doc["recorded"]["commit"]) == (None, None)


def test_a_disturbed_return_ticks_nothing(root, ended):
    issued_then_disturbed(root)

    record(root)

    assert f"- [ ] {STEP}1" in (task_dir(root) / "WIP.md").read_text(encoding="utf-8")


# --- A clean return goes on, and the same record resumes once the difference is settled -------


def test_a_return_that_changed_nothing_shared_goes_on_to_its_gate(root, ended, monkeypatch):
    call(root, "next")
    monkeypatch.setattr(rec, "run_gate", _gate_reached)

    reply = record(root)

    assert "GateReachedError" in reply.doc["error"]["message"], reply.doc


def test_the_same_record_gates_the_return_once_the_difference_is_restored(root, ended, monkeypatch):
    issued_then_disturbed(root)
    record(root)
    git(root, "config", "--unset", "alias.co")
    monkeypatch.setattr(rec, "run_gate", _gate_reached)

    reply = record(root)

    assert "GateReachedError" in reply.doc["error"]["message"], reply.doc


def test_a_check_that_cannot_read_the_store_is_never_taken_as_clean(root, ended, monkeypatch):
    call(root, "next")

    def unreadable(*_):
        raise StoreError("the log could not be read")

    monkeypatch.setattr(rec, "check_return", unreadable)

    reply = record(root)

    assert (reply.exit, "the log could not be read" in reply.doc["error"]["message"]) == (1, True)


# --- Every kind of return is compared ---------------------------------------------------------


def disturbed(tmp_path) -> Disturbed:
    report = tmp_path / "DISTURBANCE_1.md"
    report.write_text("report\n", encoding="utf-8")
    return Disturbed(1, SimpleNamespace(), report)


def view(tmp_path, plan_text, kind="implement"):
    steps = parse_plan_steps(plan_text)
    round_ = None if kind == "implement" else 1
    spawn = Spawn(steps[0], RequestKey("1", 1, kind, round=round_))
    inputs = SimpleNamespace(records=(), steps=steps)
    task = SimpleNamespace(
        slug=SLUG, repo=tmp_path, work=tmp_path, dir=tmp_path, base_ref="HEAD", inputs=inputs
    )
    return task, spawn


def test_a_disturbed_light_review_return_writes_no_record(tmp_path, ended, monkeypatch):
    task, spawn = view(tmp_path, PLAN, kind="review")
    verified = SimpleNamespace(verdict=rec.VERIFIED)
    monkeypatch.setattr(rec, "series_work", lambda *_: (verified,))
    monkeypatch.setattr(rec, "check_return", lambda *_: disturbed(tmp_path))
    monkeypatch.setattr(rec, "append_ledger_record", _refuse_the_gate)

    taken = rec.record_review(task, spawn, AGENT, "complete")

    assert taken.recorded["disturbance"]["report"] == str(tmp_path / "DISTURBANCE_1.md")


def test_a_disturbed_goal_return_runs_no_gate(tmp_path, monkeypatch):
    task, spawn = view(tmp_path, GOAL_PLAN)
    monkeypatch.setattr(goal, "take_end", lambda *_: None)
    monkeypatch.setattr(rec, "check_return", lambda *_: disturbed(tmp_path))
    monkeypatch.setattr(goal, "run_gate", _refuse_the_gate)

    taken = goal.record_goal(task, spawn, AGENT, "none")

    assert (taken.step, taken.recorded["stop_reason"]) == ("1", CAUSE)


def test_the_comparison_names_the_step_request_and_agent_role(tmp_path, monkeypatch):
    task, spawn = view(tmp_path, GOAL_PLAN)
    asked = []
    monkeypatch.setattr(goal, "take_end", lambda *_: None)
    monkeypatch.setattr(rec, "check_return", lambda *args: asked.append(args[1:]) or Clean())
    monkeypatch.setattr(goal, "run_gate", _gate_reached)

    with pytest.raises(GateReachedError):
        goal.record_goal(task, spawn, AGENT, "none")

    assert asked == [("1", REQUEST, "implementer")]


# --- The envelope -----------------------------------------------------------------------------


def stop(cause=CAUSE):
    return Stop(cause, "1", "disturbance 1 of the shared machine state is open")


def test_a_stop_found_by_next_keeps_its_handoff_and_resumes_with_next(tmp_path):
    frame = cli.Frame(SLUG)

    doc = cli.stop_envelope(frame, stop(), "step_loop.py", tmp_path / "HANDOFF.md")

    assert (doc["stop"]["handoff"], doc["stop"]["resume"]) == (
        str(tmp_path / "HANDOFF.md"),
        f"step_loop.py next {SLUG}",
    )


def test_another_cause_never_takes_a_disturbed_returns_handoff(tmp_path):
    recorded = rec.disturbed_object(REQUEST, AGENT, "complete", disturbed(tmp_path), False)
    frame = cli.Frame(SLUG, recorded=recorded)

    doc = cli.stop_envelope(frame, stop("dependency-defect"), "step_loop.py", tmp_path / "H.md")

    assert doc["stop"]["handoff"] == str(tmp_path / "H.md")


def test_the_disturbed_envelope_is_json_with_the_recorded_disturbance(tmp_path):
    recorded = rec.disturbed_object(REQUEST, AGENT, "none", disturbed(tmp_path), False)
    frame = cli.Frame(SLUG, recorded=recorded)

    doc = json.loads(json.dumps(cli.stop_envelope(frame, stop(), "step_loop.py", tmp_path)))

    assert (doc["outcome"], doc["recorded"]["disturbance"]["number"]) == ("needs-human", 1)
