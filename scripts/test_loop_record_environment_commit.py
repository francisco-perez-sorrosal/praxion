"""Tests for the comparison made before every driver commit (``scripts/_step_loop_record.py``).

`commit_attempt` is the one place an ordinary step's and a goal iteration's commit pass: it
compares the shared machine state with the pipeline's reference first, refuses on a difference
and commits nothing, and `record_return` turns the refusal into the stop `environment-disturbed`.
The comparison and the commit itself are stood in for; the acceptance tests drive the real ones.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import _goal_record as goal  # noqa: E402
import _step_loop_record as rec  # noqa: E402
import _step_loop_record_commit as rec_commit  # noqa: E402
from _agent_transcript import Final, Read  # noqa: E402
from _loop_fields import ATTEMPT_CAP  # noqa: E402
from _plan_steps import parse_plan_steps  # noqa: E402
from _step_loop_environment import Clean, Disturbed  # noqa: E402
from _step_loop_io import NothingToCommit  # noqa: E402
from _step_loop_render import RequestKey, spawn_request  # noqa: E402
from _step_loop_state import LoopInputs  # noqa: E402

STEP = "Step "
SLUG = "demo"
REQUEST = "s1-a1-implement"
AGENT = "a1b2c3d4"
CAUSE = "environment-disturbed"
SHA = "c" * 40
GREEN_LINE = "Result: pass=3 fail=0 skip=0 pending=0 by=step-loop"
PLAN = (
    f"## Steps\n\n### {STEP}1: Do it\n\n**Assignee**: implementer\n**Files**: `src/one.py`\n"
    "**Check**: `python3 -m pytest -q` expects pass>=1 fail=0\n"
)
GOAL_PLAN = PLAN + "**Iterations**: 3\n"
KEY = RequestKey("1", 1, "implement", 1)


def _refuse(*_):
    raise AssertionError("work went on after a disturbed comparison")


def disturbed(tmp_path) -> Disturbed:
    report = tmp_path / "DISTURBANCE_1.md"
    report.write_text("report\n", encoding="utf-8")
    return Disturbed(1, SimpleNamespace(), report)


def view(tmp_path, plan=PLAN):
    step = parse_plan_steps(plan)[0]
    task = SimpleNamespace(
        dir=tmp_path,
        repo=tmp_path,
        work=tmp_path,
        slug=SLUG,
        base_ref="HEAD",
        inputs=LoopInputs.read((step,), {}, (), ()),
    )
    asked = spawn_request(SLUG, step, KEY, ATTEMPT_CAP, str(tmp_path))
    return task, step, asked


@pytest.fixture
def no_commit_yet(monkeypatch):
    monkeypatch.setattr(rec_commit, "head_commit_for", lambda *_: None)


# --- commit_attempt compares first ------------------------------------------------------------


def test_a_disturbance_found_before_the_commit_refuses_it_and_carries_the_report(
    tmp_path, monkeypatch, no_commit_yet
):
    task, step, asked = view(tmp_path)
    found = disturbed(tmp_path)
    monkeypatch.setattr(rec_commit, "check_commit", lambda *_: found)
    monkeypatch.setattr(rec_commit, "commit_paths", _refuse)

    with pytest.raises(rec.CommitDisturbedError) as refused:
        rec.commit_attempt(task, step, asked, GREEN_LINE)

    assert (refused.value.step, refused.value.request, refused.value.found) == ("1", REQUEST, found)


def test_the_comparison_names_the_step_and_request_and_precedes_the_commit(
    tmp_path, monkeypatch, no_commit_yet
):
    task, step, asked = view(tmp_path)
    calls = []
    monkeypatch.setattr(
        rec_commit, "check_commit", lambda *args: calls.append(("check", *args[1:])) or Clean()
    )
    monkeypatch.setattr(
        rec_commit, "commit_paths", lambda *_: calls.append(("commit",)) or NothingToCommit(())
    )

    rec.commit_attempt(task, step, asked, GREEN_LINE)

    assert calls == [("check", "1", REQUEST), ("commit",)]


def test_an_undisturbed_comparison_commits_as_before(tmp_path, monkeypatch, no_commit_yet):
    task, step, asked = view(tmp_path)
    monkeypatch.setattr(rec_commit, "check_commit", lambda *_: Clean())
    monkeypatch.setattr(
        rec_commit, "commit_paths", lambda *_: rec_commit.Committed("abc1234", ("a.py",), ())
    )

    committing = rec.commit_attempt(task, step, asked, GREEN_LINE)

    assert (committing.sha, committing.failure) == ("abc1234", None)


def test_a_commit_already_made_for_the_request_is_not_compared_again(tmp_path, monkeypatch):
    task, step, asked = view(tmp_path)
    monkeypatch.setattr(rec_commit, "head_commit_for", lambda *_: SHA)
    monkeypatch.setattr(rec_commit, "check_commit", _refuse)

    committing = rec.commit_attempt(task, step, asked, GREEN_LINE)

    assert committing.sha == SHA


def test_a_comparison_that_cannot_read_the_machine_is_never_taken_as_clean(
    tmp_path, monkeypatch, no_commit_yet
):
    task, step, asked = view(tmp_path)

    def unreadable(*_):
        raise rec_commit.GitUnavailableError("the common directory could not be read")

    monkeypatch.setattr(rec_commit, "check_commit", unreadable)
    monkeypatch.setattr(rec_commit, "commit_paths", _refuse)

    with pytest.raises(rec_commit.GitUnavailableError):
        rec.commit_attempt(task, step, asked, GREEN_LINE)


# --- record_return turns the refusal into the stop --------------------------------------------


def stood_in_for_everything_but_the_commit(monkeypatch, step):
    """The return is read, compared clean and gated green; only the commit's outcome is left."""
    reading = Read(4, f"Spawn request: {REQUEST}", Final("done [COMPLETE]"), False)
    seen = rec.Sighting(Path("absent.jsonl"), reading, False, "done [COMPLETE]", True)
    monkeypatch.setattr(rec, "_pending", lambda *_: SimpleNamespace(step=step, key=KEY))
    monkeypatch.setattr(rec, "await_end", lambda *_, **__: seen)
    monkeypatch.setattr(rec, "check_return", lambda *_: Clean())
    monkeypatch.setattr(rec, "append_ledger_record", _refuse)
    monkeypatch.setattr(rec, "tick_step", _refuse)


def test_a_commit_refused_for_a_disturbance_stops_the_record_and_writes_nothing(
    tmp_path, monkeypatch
):
    task, step, _ = view(tmp_path)
    found = disturbed(tmp_path)
    stood_in_for_everything_but_the_commit(monkeypatch, step)
    monkeypatch.setattr(rec, "run_gate", lambda *_: SimpleNamespace(deciding=GREEN_LINE))
    monkeypatch.setattr(
        rec, "read_verdict", lambda *_: {"verdict": rec.VERIFIED, "decided_by": "check"}
    )

    def refuse_for_a_disturbance(_task, step_, asked, _deciding):
        raise rec.CommitDisturbedError(step_.id, asked.key.id, found)

    monkeypatch.setattr(rec, "commit_attempt", refuse_for_a_disturbance)

    taken = rec.record_return(task, REQUEST, AGENT, "complete", exited=True)

    assert (taken.step, taken.recorded["stop_reason"], taken.recorded["disturbance"]) == (
        "1",
        CAUSE,
        {"number": 1, "report": str(found.report_path), "session_exited": True},
    )


def test_a_goal_iterations_commit_is_compared_and_refused_the_same_way(tmp_path, monkeypatch):
    task, step, _ = view(tmp_path, GOAL_PLAN)
    found = disturbed(tmp_path)
    stood_in_for_everything_but_the_commit(monkeypatch, step)
    monkeypatch.setattr(goal, "take_end", lambda *_: SimpleNamespace(stop_reason="completed"))
    monkeypatch.setattr(goal, "run_gate", lambda *_: SimpleNamespace(deciding=GREEN_LINE))
    monkeypatch.setattr(goal, "progress_line_count", lambda *_: 1)
    monkeypatch.setattr(goal, "settled_before", lambda *_: None)
    monkeypatch.setattr(goal, "gather_evidence", lambda *_: None)
    monkeypatch.setattr(goal, "judge", lambda *_: goal.Progressing())
    monkeypatch.setattr(rec_commit, "head_commit_for", lambda *_: None)
    monkeypatch.setattr(rec_commit, "check_commit", lambda *_: found)
    monkeypatch.setattr(rec_commit, "commit_paths", _refuse)
    (tmp_path / "WIP.md").write_text("# WIP\n", encoding="utf-8")

    taken = rec.record_return(task, REQUEST, AGENT, "none")

    assert (taken.step, taken.recorded["stop_reason"]) == ("1", CAUSE)
