"""Tests for the restore notice reaching the driver's envelope (``scripts/_step_loop_record.py``).

A check that answers `Restored` is no stop: the return is gated and recorded as for `Clean`. Its
one-line notice travels in the call's warnings under the code `restored-unattended`, so the
orchestrator that reads the envelope learns what was put back. The comparison, the gate and the
commit are stood in for; the command cases run the real `step_loop.execute` over a small checkout
built in ``tmp_path``.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import _step_loop_record as rec  # noqa: E402
import _step_loop_record_commit as rec_commit  # noqa: E402
import step_loop  # noqa: E402
from _agent_transcript import Final, Read  # noqa: E402
from _loop_fields import ATTEMPT_CAP  # noqa: E402
from _plan_steps import parse_plan_steps  # noqa: E402
from _step_loop_environment import RESTORED_UNATTENDED, Clean, Restored  # noqa: E402
from _step_loop_io import NothingToCommit  # noqa: E402
from _step_loop_render import RequestKey, spawn_request  # noqa: E402
from _step_loop_state import LoopInputs  # noqa: E402

STEP = "Step "
SLUG = "demo"
REQUEST = "s1-a1-implement"
AGENT = "a1b2c3d4"
GREEN_LINE = "Result: pass=3 fail=0 skip=0 pending=0 by=step-loop"
PLAN = (
    f"# Plan\n\n## Steps\n\n### {STEP}1: Do it\n\n**Assignee**: implementer\n"
    "**Files**: `src/one.py`\n**Check**: `python3 -m pytest -q` expects pass>=1 fail=0\n"
)
WIP = f"# WIP\n\n## Progress\n\n- [ ] {STEP}1: Do it\n"
KEY = RequestKey("1", 1, "implement", 1)
RESTORED = Restored(
    1, (".git/config",), "the return of step 1", "2026-11-30T10:00:00Z", "aaaa1111", "bbbb2222"
)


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


@pytest.fixture(autouse=True)
def started_by_path_to_the_script(monkeypatch):
    monkeypatch.setattr(sys, "argv", [str(SCRIPT_DIR / "step_loop.py")])


@pytest.fixture
def gated_red(monkeypatch):
    """The agent has ended and its gate is red: nothing is committed, the request is recorded."""
    reading = Read(4, f"Spawn request: {REQUEST}", Final("done [COMPLETE]"), False)
    seen = rec.Sighting(Path("absent.jsonl"), reading, False, "done [COMPLETE]", True)
    monkeypatch.setattr(rec, "await_end", lambda *_, **__: seen)
    monkeypatch.setattr(rec, "run_gate", lambda *_: SimpleNamespace(deciding=GREEN_LINE))
    monkeypatch.setattr(
        rec, "read_verdict", lambda *_: {"verdict": "mismatch", "decided_by": "check"}
    )


def call(root, verb, *more):
    where = ["--repo-root", str(root), "--base-ref", "HEAD"]
    return step_loop.execute([verb, SLUG, *more, *where])


def issued_then_returned(root):
    assert call(root, "next").doc["outcome"] == "spawn"
    return call(root, "record", "--request", REQUEST, "--agent-id", AGENT, "--marker", "complete")


def restore_warnings_of(reply):
    return [w for w in reply.doc["warnings"] if w["code"] == RESTORED_UNATTENDED]


# --- The envelope names a restore --------------------------------------------------------------


def test_a_return_whose_check_restored_carries_one_warning_naming_the_restore(
    root, gated_red, monkeypatch
):
    monkeypatch.setattr(rec, "check_return", lambda *_: RESTORED)

    reply = issued_then_returned(root)

    assert restore_warnings_of(reply) == [{"code": RESTORED_UNATTENDED, "message": RESTORED.notice}]


def test_a_return_whose_check_was_clean_carries_no_restore_warning(root, gated_red, monkeypatch):
    monkeypatch.setattr(rec, "check_return", lambda *_: Clean())

    reply = issued_then_returned(root)

    assert restore_warnings_of(reply) == []


def test_a_restored_return_is_gated_and_recorded_as_a_clean_one_is(root, gated_red, monkeypatch):
    monkeypatch.setattr(rec, "check_return", lambda *_: RESTORED)

    reply = issued_then_returned(root)

    assert reply.doc["recorded"]["gate"]["verdict"] == "mismatch", reply.doc


# --- The commit's own check ---------------------------------------------------------------------


def commit_view(tmp_path):
    step = parse_plan_steps(PLAN)[0]
    task = SimpleNamespace(
        dir=tmp_path,
        repo=tmp_path,
        work=tmp_path,
        slug=SLUG,
        base_ref="HEAD",
        inputs=LoopInputs.read((step,), {}, (), ()),
    )
    return task, step, spawn_request(SLUG, step, KEY, ATTEMPT_CAP, str(tmp_path))


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (RESTORED, ((RESTORED_UNATTENDED, RESTORED.notice),)),
        (Clean(), ()),
    ],
    ids=["restored", "clean"],
)
def test_a_commit_carries_the_restore_its_comparison_made(tmp_path, monkeypatch, answer, expected):
    task, step, asked = commit_view(tmp_path)
    monkeypatch.setattr(rec_commit, "head_commit_for", lambda *_: None)
    monkeypatch.setattr(rec_commit, "check_commit", lambda *_: answer)
    monkeypatch.setattr(rec_commit, "commit_paths", lambda *_: NothingToCommit(()))

    committing = rec.commit_attempt(task, step, asked, GREEN_LINE)

    assert committing.warnings == expected
