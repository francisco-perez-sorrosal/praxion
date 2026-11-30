"""Tests for the reference the step-loop command takes at its first call when the pipeline has
none (``scripts/step_loop.py``, ``scripts/_step_loop_environment.py``).

Every case runs the real command over a small checkout built in ``tmp_path``; the machine it
watches is the one the suite's per-test home gives it.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import _step_loop_environment as environment  # noqa: E402
import step_loop  # noqa: E402

SLUG = "demo"
SCRIPT = SCRIPT_DIR / "step_loop.py"
SHARED_STATE = SCRIPT_DIR / "shared_state.py"
CAUSE = "environment-disturbed"
NOTICE_CODE = step_loop.REFERENCE_TAKEN_NOW
STEP = "Step "
PLAN = (
    f"# Plan\n\n## Steps\n\n### {STEP}1: Do it\n\n**Assignee**: implementer\n"
    "**Files**: `src/one.py`\n**Check**: `python3 -m pytest -q` expects pass>=1 fail=0\n"
)
WIP = f"# WIP\n\n## Progress\n\n- [ ] {STEP}1: Do it\n"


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


def call(root, verb, *more):
    where = ["--repo-root", str(root), "--base-ref", "HEAD"]
    return step_loop.execute([verb, SLUG, *more, *where])


def store(root) -> Path:
    return root / ".ai-work" / SLUG / "shared-state"


def reference_bytes(root) -> bytes:
    return (store(root) / "reference.json").read_bytes()


def codes(reply) -> list[str]:
    return [warning["code"] for warning in reply.doc.get("warnings", [])]


def test_the_first_next_takes_a_reference_and_says_so(root):
    reply = call(root, "next")

    assert reply.doc["outcome"] == "spawn", reply.doc
    assert NOTICE_CODE in codes(reply)
    assert (store(root) / "reference.json").is_file()
    assert any("taken now" in line for line in reply.lines), reply.lines


def test_the_notice_names_that_changes_before_the_call_are_not_checked(root):
    reply = call(root, "next")

    (notice,) = (w["message"] for w in reply.doc["warnings"] if w["code"] == NOTICE_CODE)
    assert "changes made before it are not checked" in notice


def test_a_second_next_takes_no_reference_and_says_nothing(root):
    call(root, "next")
    first = reference_bytes(root)

    reply = call(root, "next")

    assert NOTICE_CODE not in codes(reply)
    assert reference_bytes(root) == first


def test_status_takes_no_reference_and_writes_nothing(root):
    reply = call(root, "status", "--json")

    assert NOTICE_CODE not in codes(reply)
    assert not store(root).exists()


def test_a_change_made_before_the_reference_was_taken_is_not_a_disturbance(root):
    git(root, "config", "alias.co", "checkout")

    first = call(root, "next")
    second = call(root, "next")

    assert (first.doc["outcome"], second.doc["outcome"]) == ("spawn", "spawn")


def test_record_takes_the_reference_when_the_pipeline_holds_none(root):
    request = call(root, "next").doc["request"]["id"]
    shutil.rmtree(store(root))

    reply = call(root, "record", "--request", request, "--not-started", "the call failed")

    assert NOTICE_CODE in codes(reply), reply.doc
    assert (store(root) / "reference.json").is_file()


def test_an_open_disturbance_in_the_store_stops_next_with_environment_disturbed(root):
    call(root, "next")
    git(root, "config", "alias.co", "checkout")
    task = step_loop.read_task(_args(root))
    environment.check_return(task, "1", "s1-a1-implement", "implementer")

    reply = call(root, "next")

    assert reply.doc["outcome"] == "needs-human", reply.doc
    assert reply.doc["stop"]["cause"] == CAUSE


def test_the_exit_check_finds_the_reference_the_first_call_took(root):
    call(root, "next")

    done = subprocess.run(
        [
            sys.executable,
            str(SHARED_STATE),
            "check",
            SLUG,
            "--at",
            "exit",
            "--repo-root",
            str(root),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == 0, done.stdout + done.stderr


def _args(root):
    where = ["--repo-root", str(root), "--base-ref", "HEAD"]
    return step_loop.cli.parse(["next", SLUG, *where], step_loop.__doc__)
