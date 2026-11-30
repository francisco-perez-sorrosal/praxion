"""Tests for the stop cause `environment-disturbed` of the step-loop driver.

`next_action` stops with it while `LoopInputs` holds an open disturbance and derives it no more once
the store reports none; its step is the check point's, and none when the difference was found outside
the loop. The pure cases pass values in and read values out. The last cases read the disturbance
from a real store through `read_open_disturbance`, on a git checkout and a scratch HOME under
`tmp_path`, so nothing outside it is read or written.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import shared_state  # noqa: E402
from _loop_state_testkit import PLAIN_STEP, read, verified  # noqa: E402
from _step_loop_action import (  # noqa: E402
    HUMAN_CAUSES,
    OPTIONAL_STEP_CAUSES,
    Spawn,
    Stop,
    next_action,
)
from _step_loop_environment import (  # noqa: E402
    OpenDisturbance,
    check_return,
    ensure_reference,
)
from _step_loop_files import read_open_disturbance  # noqa: E402
from _step_loop_render import _ACTIONS, StopView, stop_next_action, stop_stderr  # noqa: E402
from _step_loop_state import LoopInputs  # noqa: E402

CAUSE = "environment-disturbed"
SLUG, INVOKE = "pipeline-one", "python3 scripts/step_loop.py"
STEP_ID, REQUEST, AGENT = "1", "s1-a1-implement", "implementer"
REPORT = Path("/work/.ai-work/pipeline-one/shared-state/DISTURBANCE_1.md")
TIMEOUT_SECONDS = 120
FOREIGN_HOOK = "pre-rebase"
EXIT_DONE = 0


def disturbed_inputs(step: str | None = STEP_ID, **given) -> LoopInputs:
    """A one-step plan whose step has not been verified, with a disturbance open at `step`."""
    return replace(read([PLAIN_STEP]), disturbance=OpenDisturbance(1, step, REPORT), **given)


# --- The decision ---------------------------------------------------------------------------


def test_an_open_disturbance_stops_the_loop_at_the_step_that_found_it() -> None:
    action = next_action(disturbed_inputs())

    assert isinstance(action, Stop)
    assert (action.cause, action.step) == (CAUSE, STEP_ID)


def test_a_disturbance_found_outside_the_loop_stops_with_no_step() -> None:
    action = next_action(disturbed_inputs(step=None))

    assert isinstance(action, Stop)
    assert (action.cause, action.step) == (CAUSE, None)


def test_the_stop_names_the_disturbance_and_where_its_report_is() -> None:
    action = next_action(disturbed_inputs())

    assert isinstance(action, Stop)
    assert "disturbance 1" in action.evidence
    assert str(REPORT) in action.evidence


def test_without_an_open_disturbance_the_step_is_issued_as_before() -> None:
    assert isinstance(next_action(read([PLAIN_STEP])), Spawn)


def test_the_stop_comes_before_every_other_human_stop() -> None:
    inputs = disturbed_inputs(unnamed=("- Attempts: names no step",))

    action = next_action(inputs)

    assert isinstance(action, Stop)
    assert action.cause == CAUSE


def test_the_stop_is_derived_again_by_every_call_while_the_disturbance_is_open() -> None:
    inputs = disturbed_inputs()

    assert next_action(inputs) == next_action(inputs)


def test_a_finished_pipeline_with_a_closed_disturbance_is_complete() -> None:
    done = replace(read([PLAIN_STEP], records=[verified(PLAIN_STEP)]), disturbance=None)

    assert not isinstance(next_action(done), Stop)


# --- The cause's place among the others -----------------------------------------------------


def test_the_cause_is_a_human_stop_whose_step_is_optional() -> None:
    assert CAUSE in HUMAN_CAUSES
    assert CAUSE in OPTIONAL_STEP_CAUSES


@pytest.mark.parametrize("step", [None, STEP_ID])
def test_the_stop_is_built_with_or_without_a_step(step: str | None) -> None:
    assert Stop(CAUSE, step, "found").step == step


def test_a_stop_of_any_other_cause_still_needs_its_own_class_of_step() -> None:
    with pytest.raises(ValueError, match="disagree"):
        Stop("unnamed-attempts", STEP_ID, "an attempts line")


# --- The text -------------------------------------------------------------------------------


def stop_view(step: str | None) -> StopView:
    return StopView(CAUSE, step, "the evidence line", (), SLUG, INVOKE)


def test_the_cause_has_a_recovery_line_naming_restore_accept_and_investigate() -> None:
    text = _ACTIONS[CAUSE].format(step=STEP_ID, slug=SLUG)

    assert f"shared_state.py restore {SLUG}" in text
    assert f"shared_state.py accept {SLUG}" in text
    assert "investigate" in text
    assert "record" in text


def test_the_stderr_block_of_a_stop_at_a_step_names_the_step() -> None:
    assert f"Step {STEP_ID} needs a human decision ({CAUSE})" in stop_stderr(stop_view(STEP_ID))


def test_the_stderr_block_of_a_stop_outside_the_loop_names_no_step() -> None:
    block = stop_stderr(stop_view(None))

    assert f"the loop needs a human decision ({CAUSE})" in block
    assert "Step None" not in block


def test_the_handoff_paragraph_of_a_stop_outside_the_loop_names_no_step() -> None:
    paragraph = stop_next_action(stop_view(None))

    assert f"driver stopped: {CAUSE}" in paragraph
    assert _ACTIONS[CAUSE].format(step=None, slug=SLUG) in paragraph


# --- Read from the store --------------------------------------------------------------------


class Task:
    """What the adapter reads of a task: the slug and the checkout holding the pipeline."""

    def __init__(self, work: Path) -> None:
        self.slug, self.work = SLUG, work


@pytest.fixture
def task(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Task:
    home = tmp_path / "home"
    (home / ".praxion").mkdir(parents=True)
    (home / ".claude").mkdir()
    (home / ".gitconfig").write_text("[commit]\n\tgpgsign = false\n", encoding="utf-8")
    for key in [name for name in os.environ if name.startswith("PRAXION_")]:
        monkeypatch.delenv(key)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True, timeout=TIMEOUT_SECONDS)
    (repo / ".ai-work" / SLUG).mkdir(parents=True)
    return Task(repo)


def disturb(task: Task) -> None:
    """A hook another tool wrote, found by the check of `REQUEST`'s return."""
    hook = task.work / ".git" / "hooks" / FOREIGN_HOOK
    hook.write_text("#!/bin/sh\necho another tool\n", encoding="utf-8")
    hook.chmod(0o755)
    check_return(task, STEP_ID, REQUEST, AGENT)


def test_a_pipeline_with_no_reference_reads_no_disturbance(task: Task) -> None:
    assert read_open_disturbance(SLUG, task.work) is None


def test_the_open_disturbance_in_the_store_stops_next_and_closing_it_ends_the_stop(
    task: Task,
) -> None:
    ensure_reference(task)
    disturb(task)
    opened = read_open_disturbance(SLUG, task.work)
    stopped = next_action(replace(read([PLAIN_STEP]), disturbance=opened))
    accepted = shared_state.main(["accept", SLUG, "--repo-root", str(task.work)])
    closed = read_open_disturbance(SLUG, task.work)

    assert isinstance(stopped, Stop)
    assert (stopped.cause, stopped.step) == (CAUSE, STEP_ID)
    assert accepted == EXIT_DONE
    assert closed is None
    assert isinstance(next_action(replace(read([PLAIN_STEP]), disturbance=closed)), Spawn)


def test_inputs_read_at_the_boundary_carry_the_disturbance_they_are_given() -> None:
    opened = OpenDisturbance(2, None, REPORT)

    assert LoopInputs.read([PLAIN_STEP], {}, [], [], disturbance=opened).disturbance == opened
