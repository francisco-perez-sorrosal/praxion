"""The shipped-template check runs as a job of its own in the weekly liveness workflow.

Exactly one job of the Gate liveness workflow runs the check, and it runs nothing else. The
workflow's invariant tests hold that job to every property they hold each job to: breaking one
property in that job alone, in a scratch copy, fails them naming the property. Nothing a release,
a merge or a commit must pass runs the check: no other workflow, no commit hook and no pre-commit
configuration of Praxion's own.
"""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest

from tests.acceptance.drivers.gate_liveness import make_copy
from tests.acceptance.drivers.liveness_workflow import (
    GATE_COMMAND,
    REPO_ROOT,
    all_workflows,
    liveness_workflow,
    pytest_invocations,
    run_tests,
)
from tests.acceptance.drivers.shipped_check import check_command_marker, jobs_running_the_check

INVARIANT_TESTS = "tests/test_gate_liveness_workflow_invariants.py"
COMMIT_PATH_FILES = ("hooks/commit_gate.sh", ".pre-commit-config.yaml")


def _check_job() -> str:
    jobs = jobs_running_the_check(liveness_workflow())
    assert len(jobs) == 1, f"expected one Gate liveness job running the check, found {jobs}"
    return jobs[0]


# -- A job of its own -------------------------------------------------------------------------


def test_exactly_one_gate_liveness_job_runs_the_shipped_template_check():
    assert _check_job()


def test_the_check_job_runs_no_gate_probe_and_no_liveness_scenario():
    workflow = liveness_workflow()
    job = workflow.jobs[_check_job()]

    probes = [s.get("run") for s in job.get("steps", []) if GATE_COMMAND in str(s.get("run", ""))]

    assert probes == [], f"the check job also runs {GATE_COMMAND}: {probes}"
    assert pytest_invocations(job) == [], (
        f"the check job also runs pytest: {pytest_invocations(job)}"
    )


# -- Never a block ------------------------------------------------------------------------------


def test_no_other_workflow_runs_the_check():
    marker = check_command_marker()
    liveness = liveness_workflow().relpath

    elsewhere = [
        wf.relpath for wf in all_workflows() if wf.relpath != liveness and marker in wf.text
    ]

    assert elsewhere == [], f"workflows other than {liveness} run the check: {elsewhere}"


@pytest.mark.parametrize("path", COMMIT_PATH_FILES)
def test_no_commit_time_check_runs_the_shipped_template_check(path):
    text = (REPO_ROOT / path).read_text(encoding="utf-8")

    assert check_command_marker() not in text, f"{path} runs the shipped-template check"


# -- The invariants hold the new job too ------------------------------------------------------


def test_the_workflow_invariant_tests_pass_on_the_workflow_as_it_stands(tmp_path):
    copy = make_copy(tmp_path)

    run = run_tests(copy, [INVARIANT_TESTS])

    assert run.exit_code == 0, f"{INVARIANT_TESTS} fail:\n{run.output[-3000:]}"


def _job_span(lines: list[str], job_id: str) -> tuple[int, int]:
    start = next(
        i for i, line in enumerate(lines) if re.match(rf"^  {re.escape(job_id)}:\s*(#.*)?$", line)
    )
    end = next(
        (i for i in range(start + 1, len(lines)) if re.match(r"^  \S", lines[i])), len(lines)
    )
    return start, end


def _in_job(change: Callable[[list[str]], list[str]]) -> Callable[[str, str], str]:
    """Apply `change` to the lines of one job's block only; the rest stays byte-identical."""

    def mutate(text: str, job_id: str) -> str:
        lines = text.split("\n")
        start, end = _job_span(lines, job_id)
        return "\n".join(lines[: start + 1] + change(lines[start + 1 : end]) + lines[end:])

    return mutate


def _first_sub(pattern: str, replacement: str) -> Callable[[list[str]], list[str]]:
    def change(block: list[str]) -> list[str]:
        joined = re.sub(pattern, replacement, "\n".join(block), count=1)
        return joined.split("\n")

    return change


def _prepend(*added: str) -> Callable[[list[str]], list[str]]:
    return lambda block: [*added, *block]


def _write_grant(block: list[str]) -> list[str]:
    joined = "\n".join(block)
    if re.search(r"\bcontents:\s*read\b", joined):
        return re.sub(r"\bcontents:\s*read\b", "contents: write", joined).split("\n")
    return ["    permissions:", "      contents: write", *block]


def _assistant_session(block: list[str]) -> list[str]:
    for i, line in enumerate(block):
        found = re.match(r"^(\s*)(- )?run:\s*(.*)$", line)
        if not found:
            continue
        if found.group(3).strip() in ("|", ">", "|-", ">-"):
            indent = re.match(r"^(\s*)", block[i + 1]).group(1)
            return [*block[: i + 1], f'{indent}claude -p "repair whatever broke"', *block[i + 1 :]]
        head = line[: found.start(3)]
        return [
            *block[:i],
            f'{head}claude -p "repair whatever broke" && {found.group(3)}',
            *block[i + 1 :],
        ]
    return block


def _limit_off_its_sized_line(block: list[str]) -> list[str]:
    return [
        re.sub(
            r"^(    timeout-minutes:\s*)(\d+)", lambda m: f"{m.group(1)}{int(m.group(2)) + 7}", line
        )
        for line in block
    ]


MUTATIONS: dict[str, Callable[[str, str], str]] = {
    "a write grant": _in_job(_write_grant),
    "a secret reached": _in_job(_prepend('    environment: "${{ secrets.STAND_IN_TOKEN }}"')),
    "an assistant session started": _in_job(_assistant_session),
    "an action unpinned": _in_job(_first_sub(r"@[0-9a-f]{40}\b", "@v7")),
    "a wait on another job": _in_job(_prepend("    needs: fast-probes")),
    "the time limit removed": _in_job(
        lambda b: [x for x in b if not x.startswith("    timeout-minutes:")]
    ),
    "the sized line a placeholder": _in_job(
        _first_sub(r"# sized:.*", "# sized: pending the measurement step")
    ),
    "the limit off its sized line": _in_job(_limit_off_its_sized_line),
}

PROPERTY_WORDS: dict[str, tuple[str, ...]] = {
    "a write grant": ("permission", "grant", "write", "read-only"),
    "a secret reached": ("secret", "token"),
    "an assistant session started": ("assistant", "session", "claude"),
    "an action unpinned": ("pin", "sha"),
    "a wait on another job": ("needs",),
    "the time limit removed": ("timeout", "time limit"),
    "the sized line a placeholder": ("pending", "placeholder", "sized"),
    "the limit off its sized line": ("sized", "timeout-minutes", "limit"),
}


@pytest.mark.parametrize("broken", sorted(MUTATIONS))
def test_breaking_one_property_of_the_check_job_fails_an_invariant_test_naming_it(tmp_path, broken):
    workflow = liveness_workflow()
    job_id = _check_job()
    copy = make_copy(tmp_path)
    mutated = MUTATIONS[broken](workflow.text, job_id)
    assert mutated != workflow.text, f"the check job holds nothing to break for {broken}"
    copy.write(workflow.relpath, mutated)

    run = run_tests(copy, [INVARIANT_TESTS])

    assert run.exit_code != 0, f"{INVARIANT_TESTS} still pass with {broken} in {job_id}"
    assert any(word in run.output.lower() for word in PROPERTY_WORDS[broken]), (
        f"the failure does not name {broken} (any of {PROPERTY_WORDS[broken]}):\n{run.output[-3000:]}"
    )
