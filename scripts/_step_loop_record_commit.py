"""The commit phase of `record`: a verified attempt's work, committed by explicit path, once.

`commit_attempt` compares the shared machine state with the pipeline's reference before it
commits: a difference refuses the commit and raises `CommitDisturbedError`, which the call turns
into the `environment-disturbed` stop. A HEAD commit that already names the request is reused;
otherwise the step's declared files are committed. `judge_commit` says what each outcome means for
the attempt, and a commit that cannot finish or would disturb the tree leaves a
`TREE_SNAPSHOT_<request>.patch`, which keeps the loop stopped for a person until they delete it.

This module imports neither `_step_loop_record` nor `_goal_record`: both import it.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from _git_runner import GitUnavailableError, run_git
from _plan_steps import PlanStep
from _step_loop_environment import Disturbed, check_commit, restored_warnings
from _step_loop_files import write_tree_snapshot
from _step_loop_gate import StopReason
from _step_loop_io import (
    HOOK_WORDS_LIMIT,
    CommitInterrupted,
    CommitOutcome,
    CommitRefused,
    Committed,
    GitCommandError,
    NothingToCommit,
    OutsideRepoError,
    commit_paths,
)
from _step_loop_record_gate import TaskView
from _step_loop_render import SpawnRequest, commit_message
from _step_loop_settle import Warnings
from _step_loop_state import MARKED_STOPS, VERIFIED

TRAILER = "Step-Loop-Request: "
_COMMIT_REFUSED = (
    "the gate passed, but the step-loop driver's commit was refused "
    "by the repository's hooks or by git itself"
)
_COMMIT_FIX = (
    "To fix: make the declared files pass the hook or clear what git names; "
    "they stay staged as the attempt left them"
)
_GIT_FAILED_FIRST = "the gate passed, but git failed before the step-loop driver's commit"
_GIT_FAILED_FIX = "To fix: clear what git names; the declared files stay as the attempt left them"


class CommitDisturbedError(Exception):
    """The shared machine state differs from the pipeline's reference at the moment of a driver
    commit: nothing was committed. Carries the check's answer for `record_return` to stop on."""

    def __init__(self, step: str, request: str, found: Disturbed) -> None:
        super().__init__(f"the shared state changed while the gate of {request} ran")
        self.step, self.request, self.found = step, request, found


# --- 4. Commit: by explicit path, once per request -------------------------------------------


def commits_work(verdict_word: str, stop_reason: StopReason) -> bool:
    """Whether the attempt's work is committed and its step ticked: it verified, and its agent
    did not call the scope incomplete. [PARTIAL] is not such a call: the check decides."""
    return verdict_word == VERIFIED and stop_reason not in MARKED_STOPS


class Committing(NamedTuple):
    """The commit's sha (None: none holds the work), why no commit holds it, and the warnings
    the shared-state comparison before it gave."""

    sha: str | None
    failure: str | None
    warnings: Warnings = ()


def commit_attempt(
    task: TaskView, step: PlanStep, asked: SpawnRequest, deciding: str
) -> Committing:
    """Commit the step's declared files, unless HEAD already is the request's commit. The shared
    state is compared first: a difference refuses the commit (`CommitDisturbedError`)."""
    sha = head_commit_for(task.repo, asked.key.id)
    if sha is not None:
        return Committing(sha, None)
    found = check_commit(task, step.id, asked.key.id)
    if isinstance(found, Disturbed):
        raise CommitDisturbedError(step.id, asked.key.id, found)
    notes = restored_warnings(found)
    earlier_kept = any(r.commit for r in task.inputs.driver_records(step.id))
    message = commit_message(step, task.slug, asked, deciding, earlier_kept)
    read_only = tuple(entry for s in task.inputs.steps for entry in s.read_only)
    try:
        outcome = commit_paths(task.repo, step.files, message, read_only)
    except (GitCommandError, GitUnavailableError, OutsideRepoError) as exc:
        why = f"the step-loop driver could not commit: {_first_line(str(exc))}"
        _save_snapshot(task, asked.key.id, "", why)  # the repository could not be read
        return Committing(None, why, notes)
    return judge_commit(task, asked.key.id, outcome)._replace(warnings=notes)


def judge_commit(task: TaskView, request: str, outcome: CommitOutcome) -> Committing:
    """What each commit outcome means for the attempt (see `Committing`)."""
    if isinstance(outcome, Committed):
        return Committing(outcome.sha, None)
    if isinstance(outcome, NothingToCommit):
        return Committing(None, None)
    if isinstance(outcome, CommitRefused):
        what, fix = (
            (_GIT_FAILED_FIRST, _GIT_FAILED_FIX)
            if outcome.before_commit
            else (_COMMIT_REFUSED, _COMMIT_FIX)
        )
        return Committing(None, f"{what}: {_one_line(outcome.detail)}. {fix}")
    if isinstance(outcome, CommitInterrupted):
        why = f"the step-loop driver's commit did not finish: {_first_line(outcome.detail)}"
        _save_snapshot(task, request, outcome.after.patch_text(), why)
        return Committing(None, why)
    why = f"the step-loop driver's commit met files outside its paths: {', '.join(outcome.paths)}"
    _save_snapshot(task, request, outcome.before.patch_text(), why)
    return Committing(outcome.sha, why)


def _save_snapshot(task: TaskView, request: str, patch_text: str, why: str) -> None:
    """Write `TREE_SNAPSHOT_<request>.patch`, headed by why and the lock when one stands.

    The file is the stop: `next` and `status` stop while it exists, until a person deletes it.
    """
    write_tree_snapshot(task.dir, request, f"# {why}{_lock_note(task.repo)}\n{patch_text}")


def head_commit_for(repo: Path, request: str) -> str | None:
    """HEAD's sha when its message carries the request's trailer: the commit already made."""
    shown = run_git(repo, "log", "-1", "--format=%H%n%B")
    if shown.returncode != 0:
        return None
    sha, _, body = shown.stdout.partition("\n")
    return sha.strip() if f"{TRAILER}{request}" in body.splitlines() else None


def _lock_note(repo: Path) -> str:
    found = run_git(repo, "rev-parse", "--git-path", "index.lock")
    lock = repo / found.stdout.strip() if found.returncode == 0 else None
    return f"; {lock} exists: remove it once no git is running" if lock and lock.exists() else ""


def _one_line(text: str) -> str:
    """The text as one line of at most the hook-words limit (git's own failures run longer)."""
    line = " ".join(text.split()) or "no detail"
    return line if len(line) <= HOOK_WORDS_LIMIT else line[: HOOK_WORDS_LIMIT - 1] + "…"


def _first_line(text: str) -> str:
    return " ".join((text.strip().splitlines() or ["no detail"])[0].split())
