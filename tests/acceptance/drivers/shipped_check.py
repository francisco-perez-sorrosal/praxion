"""Driver for the shipped-template check, run the way the weekly job runs it, and for its job.

The check renders the files onboarding ships into a fresh scratch project, installs every reader
the inventory marks run at its latest release, runs each one, and prints a report: each tool with
the version it ran, each file-and-reader pair with its outcome (passed; failed, with the version
and the tool's own message; or not run, with the reason), each deprecation a tool reported while
passing, and the canary's outcome (the starter contract with its citation in an option named
description, which import-linter at its latest release must reject). It exits 0 only when every
pair passed and the canary was rejected.

A scenario never runs the check in this checkout: it runs it at the root of a scratch copy
(`gate_liveness.make_copy`), so the "tree being checked" is the copy and a scenario may change one
shipped file there first. A scenario may also hand the check a directory of stand-in releases,
newer than every upstream release, so a known tool behaviour (a deprecation, a fix-only pass, an
install that cannot succeed) is the one the check meets.

The command is `python3 scripts/check_shipped_templates.py`, run with cwd at the root of the tree
checked. Its last printed line is the machine report:

    shipped-template-report: {"schema": 1, "tools": ..., "runtimes": ..., "pairs": ...,
                              "deprecations": ..., "leftovers": ..., "canary": ..., "verdict": ...}

Sub-shape of that JSON, which the dataclasses below mirror field for field:

- `schema` is `1`; `verdict` is `"green"` or `"red"`.
- `tools` maps a canonical tool name to the exact version installed; `runtimes` maps a runtime
  name (`node`) to its version.
- each `pairs` element has `file` (destination in the rendered project), `tool`, `outcome`
  (`passed`, `failed` or `not run`), `version` (a string, or `null` when the tool never ran) and
  `message` (the tool's own message on a failure, the reason when not run).
- each `deprecations` element has `file`, `tool`, `version`, `text`.
- each `leftovers` element has `file`, `placeholder`, `shipped`.
- `canary` has `outcome` (`rejected`, `accepted` or `not run`) and `version`.

A run is handed a directory of stand-in releases through `UV_FIND_LINKS`.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from tests.acceptance.drivers.gate_liveness import RepoCopy, isolated_env

Outcome = Literal["passed", "failed", "not run"]
CHECK_TIMEOUT_SECONDS = 2400

CHECK_SCRIPT = "scripts/check_shipped_templates.py"
REPORT_PREFIX = "shipped-template-report: "


@dataclass(frozen=True)
class Pair:
    file: str  # destination inside the rendered project, e.g. "fitness/import-linter.cfg"
    tool: str  # canonical lower-case name, as in `shipped_inventory.TOOL_NAMES`
    outcome: Outcome
    version: str | None  # the exact version the tool ran at; None when it never ran
    message: str  # the tool's own message on a failure, the reason when not run


@dataclass(frozen=True)
class Deprecation:
    file: str
    tool: str
    version: str
    text: str


@dataclass(frozen=True)
class Canary:
    outcome: Literal["rejected", "accepted", "not run"]
    version: str | None  # the import-linter version that judged it


@dataclass(frozen=True)
class Report:
    tools: dict[str, str]  # tool -> exact version installed
    pairs: tuple[Pair, ...]
    deprecations: tuple[Deprecation, ...]
    canary: Canary


@dataclass(frozen=True)
class CheckRun:
    exit_code: int
    output: str  # stdout and stderr, as a reader of the job's log sees them

    @property
    def report(self) -> Report:
        return read_report(self.output)

    def pair(self, file: str, tool: str) -> Pair:
        found = [p for p in self.report.pairs if (p.file, p.tool) == (file, tool)]
        assert len(found) == 1, f"expected one outcome for {tool} on {file}:\n{self.tail()}"
        return found[0]

    def tail(self, chars: int = 4000) -> str:
        return self.output[-chars:]


def check_command() -> list[str]:
    """The argv that runs the check from a checkout's root."""
    return ["python3", CHECK_SCRIPT]


def check_command_marker() -> str:
    """A text fragment a workflow step's `run:` carries exactly when it runs the check."""
    return CHECK_SCRIPT


def read_report(output: str) -> Report:
    """The run's report: the JSON after the last `shipped-template-report: ` line of `output`."""
    machine_lines = [line for line in output.splitlines() if line.startswith(REPORT_PREFIX)]
    assert machine_lines, (
        f"the run printed no report line; the output ended with:\n{output[-2000:]}"
    )
    data = json.loads(machine_lines[-1][len(REPORT_PREFIX) :])
    return Report(
        tools=dict(data["tools"]),
        pairs=tuple(Pair(**pair) for pair in data["pairs"]),
        deprecations=tuple(Deprecation(**deprecation) for deprecation in data["deprecations"]),
        canary=Canary(**data["canary"]),
    )


def stand_in_environment(packages: Path) -> dict[str, str]:
    """Environment that points a run at `packages`, a flat directory of wheels."""
    return {"UV_FIND_LINKS": str(packages)}


# -- Bound: running it in a copy, and what a copy looks like around a run --------------------


def run_check(
    copy: RepoCopy, *, stand_ins: Path | None = None, extra_env: dict[str, str] | None = None
) -> CheckRun:
    """Run the check at the root of `copy`, with no secret and no assistant session."""
    extra = stand_in_environment(stand_ins) if stand_ins is not None else {}
    extra = {**extra, **(extra_env or {})}
    done = subprocess.run(
        check_command(),
        cwd=copy.root,
        capture_output=True,
        text=True,
        timeout=CHECK_TIMEOUT_SECONDS,
        env=isolated_env(extra),
    )
    return CheckRun(done.returncode, (done.stdout or "") + (done.stderr or ""))


def own_home(home: Path) -> dict[str, str]:
    """Variables that give a run a home of its own, so this machine's own records stay out of it."""
    names = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")
    paths = {"HOME": home, **{name: home / name.lower() for name in names}}
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return {name: str(path) for name, path in paths.items()}


def managed_projects(copy: RepoCopy, home: dict[str, str]) -> str:
    """What `praxion-project list` prints from the copy under `home`: the record of managed projects."""
    done = subprocess.run(
        [sys.executable, str(copy.path("scripts/praxion-project")), "list"],
        cwd=copy.root,
        capture_output=True,
        text=True,
        timeout=120,
        env=isolated_env(home),
    )
    return f"exit={done.returncode}\n{done.stdout}{done.stderr}"


def full_status(copy: RepoCopy) -> str:
    """Tracked changes, untracked files and ignored files alike, so nothing written hides."""
    return subprocess.run(
        ["git", "status", "--porcelain", "--ignored", "--untracked-files=all"],
        cwd=copy.root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def jobs_running_the_check(workflow) -> list[str]:
    """Job ids of `workflow` (a `liveness_workflow.Workflow`) with a step that runs the check."""
    marker = check_command_marker()
    return [
        job_id
        for job_id, job in workflow.jobs.items()
        if any(marker in str(step.get("run", "")) for step in job.get("steps", []))
    ]
