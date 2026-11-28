"""The push-triggered job that checks Praxion's own committed surfaces.

`praxion-project status --committed-only` reports every committed surface Praxion manages as
current or names the ones missing or behind. The job that runs it must fire on every push, hold
only a read grant, and fail the run on an actionable verdict. These tests read the workflow that
runs the command, so an edit that gates the job on another event, widens its grant or swallows its
exit code fails by name. Whether GitHub runs the job is proven only by a live push.
"""

from __future__ import annotations

from pathlib import Path

import yaml

WORKFLOW_FILE = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "test.yml"
STATUS_COMMAND = "scripts/praxion-project status --committed-only"
PUSH_CONDITION = "github.event_name == 'push'"
READ_ONLY_GRANT = {"contents": "read"}


def _committed_status_job() -> dict:
    jobs = yaml.safe_load(WORKFLOW_FILE.read_text(encoding="utf-8"))["jobs"]
    matches = [job for job in jobs.values() if _status_steps(job)]
    assert matches, f"no job in {WORKFLOW_FILE.name} runs `{STATUS_COMMAND}`"
    return matches[0]


def _status_steps(job: dict) -> list[dict]:
    return [step for step in job.get("steps", []) if STATUS_COMMAND in str(step.get("run", ""))]


def test_the_committed_status_job_runs_on_every_push() -> None:
    assert _committed_status_job().get("if") == PUSH_CONDITION


def test_the_committed_status_job_holds_only_a_read_grant() -> None:
    assert _committed_status_job().get("permissions") == READ_ONLY_GRANT


def test_a_failing_committed_status_check_fails_the_job() -> None:
    job = _committed_status_job()
    (step,) = _status_steps(job)
    assert "continue-on-error" not in job, "a job-level continue-on-error masks the verdict"
    assert "continue-on-error" not in step, "a step-level continue-on-error masks the verdict"
    assert "||" not in step["run"], f"the status run must not swallow its exit code: {step['run']}"
