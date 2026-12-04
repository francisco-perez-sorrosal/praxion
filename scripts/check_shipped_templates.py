#!/usr/bin/env python3
"""Check that the files onboarding ships still pass the tools a managed project installs.

Loads the inventory (`shipped_inventory.toml`), renders each stack through this tree's own
onboarding (`praxion-project apply --profile all`) into a scratch directory outside the checkout,
installs every reader the inventory runs with uv, npm or rustup at its latest release (the release
a no-version install resolves; Rust toolchains are cached under
`${XDG_CACHE_HOME:-~/.cache}/praxion-shipped-check`), runs each in checking mode over the files it
reads, and runs the canary: the starter import-linter contract with one option renamed, which
import-linter must reject. The scratch directory, with a home of its own, is removed when the run
ends; `--keep` leaves it and prints its path.

Output is the human lines (among them one per pair, with the tool's exact version, and one per
deprecation a tool printed, reported and never red), then exactly one machine line, the last line
of stdout: `shipped-template-report: {...}` (schema 1; `tests/acceptance/drivers/shipped_check.py`
documents and reads it). Exit 0 only when every pair passed, no placeholder was left and the canary
was rejected; 1 when the verdict is red; 2 when the inventory is missing or broken, naming the
entry.

The command reads no secret and starts no assistant session: each stack is rendered, and each
reader installed and run, in an environment without `CLAUDE*`, `PRAXION_*`, `GIT_*` and
`ANTHROPIC_*` names (the Node version probe alone runs in the inherited one). Stdlib-only, Python
3.11 or later; Praxion-only, so not executable.

It runs weekly and on dispatch as the `shipped-templates` job of
`.github/workflows/gate-liveness.yml` (the "Gate liveness" workflow), whose red is news and never a
block.

Modules behind it, each with its own docstring as its specification: `_shipped_inventory.py` (the
inventory's typed model and its one parser, which refuses a bad inventory naming the entry and key),
`_shipped_render.py` (renders each stack, fills the placeholders the inventory declares, reports
leftovers), `_shipped_outcome.py` (the pure core: outcomes, version readers, deprecations, the
canary's verdict, green) and `_shipped_run.py` (installs and runs each reader).

Tests: `scripts/test__shipped_inventory.py`, `scripts/test_shipped_inventory.py`,
`scripts/test__shipped_render.py`, `scripts/test__shipped_outcome.py`,
`scripts/test__shipped_run.py`, `scripts/test_check_shipped_templates.py`; end to end in
`tests/e2e/test_shipped_template_outcomes_on_stand_in_releases.py` and
`tests/e2e/test_shipped_templates_pass_on_current_upstream.py`.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

# The check runs inside the tree it checks and must leave it as it found it, so its own imports
# write no bytecode either; `_run_process` carries the same ask to every process it starts.
sys.dont_write_bytecode = True

import _shipped_inventory as inv  # noqa: E402
import _shipped_outcome as outcome  # noqa: E402
import _shipped_render as render  # noqa: E402
import _shipped_run as shell  # noqa: E402

TREE = Path(__file__).resolve().parent.parent
INVENTORY = Path(__file__).resolve().parent / "shipped_inventory.toml"

EXIT_GREEN, EXIT_RED, EXIT_BROKEN_INVENTORY = 0, 1, 2
TIMEOUT_EXIT_CODE = 124  # the shell convention for a command that was cut off
NO_BYTECODE = {"PYTHONDONTWRITEBYTECODE": "1"}
REPORT_SCHEMA = 1
REPORT_PREFIX = "shipped-template-report: "
SCRATCH_PREFIX = "praxion-shipped-check-"
INDENT = "    "
NODE_INSTALLER = "npm"


def main(argv: Sequence[str] | None = None) -> int:
    keep = _parse(argv).keep
    try:
        inventory = inv.load_inventory(INVENTORY)
    except inv.InventoryError as error:
        print(f"shipped-template check: {error}", file=sys.stderr)
        return EXIT_BROKEN_INVENTORY
    scratch = Path(tempfile.mkdtemp(prefix=SCRATCH_PREFIX))
    try:
        run = _run(inventory, scratch)
        green = outcome.is_green(run.execution.pairs, run.leftovers, run.execution.canary)
        print("\n".join(_human_lines(inventory, run, green)))
        if keep:
            print(f"kept the scratch directory: {scratch}")
        print(REPORT_PREFIX + json.dumps(_report(run, green)))
        return EXIT_GREEN if green else EXIT_RED
    finally:
        if not keep:
            # A leftover temporary directory is the operating system's to sweep, not a failure.
            shutil.rmtree(scratch, ignore_errors=True)


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--keep", action="store_true", help="leave the scratch directory and print its path"
    )
    return parser.parse_args(argv)


@dataclass(frozen=True)
class _Run:
    execution: shell.Execution
    leftovers: tuple[render.Leftover, ...]
    runtimes: tuple[tuple[str, str], ...]


def _run(inventory: inv.Inventory, scratch: Path) -> _Run:
    """Render every stack under `scratch`, then install and run; the machine is read only here."""
    home = scratch / "home"
    home.mkdir()
    renders = render.render_stacks(
        inventory,
        TREE,
        scratch / "projects",
        render.render_environment(os.environ, home),
        _run_process,
    )
    execution = shell.execute(
        inventory,
        renders,
        render.scrubbed_environment(os.environ),
        scratch / "canary",
        _run_process,
    )
    leftovers = tuple(
        leftover
        for rendered in renders
        if isinstance(rendered, render.Rendered)
        for leftover in rendered.leftovers
    )
    return _Run(execution, leftovers, _runtimes(inventory))


def _runtimes(inventory: inv.Inventory) -> tuple[tuple[str, str], ...]:
    """Node's version when a reader needs it and it answers; a runtime that is absent is no entry."""
    if not any(invocation.installer == NODE_INSTALLER for invocation in inventory.invocations):
        return ()
    try:
        done = _run_process(("node", "--version"), TREE, os.environ)
    except OSError:
        return ()
    return (("node", done.output.strip().removeprefix("v")),) if done.returncode == 0 else ()


def _run_process(
    argv: Sequence[str],
    cwd: Path,
    env: Mapping[str, str],
    timeout: int = shell.TIMEOUT_SECONDS,
) -> render.CommandResult:
    """One command's exit code and its stdout and stderr together; a timeout is a non-zero result."""
    try:
        done = subprocess.run(
            list(argv),
            cwd=cwd,
            env={**env, **NO_BYTECODE},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return render.CommandResult(
            TIMEOUT_EXIT_CODE, f"{argv[0]} timed out after {timeout} seconds"
        )
    return render.CommandResult(done.returncode, done.stdout)


# -- What is printed -----------------------------------------------------------------------------


def _human_lines(inventory: inv.Inventory, run: _Run, green: bool) -> list[str]:
    execution = run.execution
    lines = [f"tool {tool} {version}" for tool, version in execution.versions]
    lines += [f"runtime {name} {version}" for name, version in run.runtimes]
    for pair in execution.pairs:
        lines += _pair_lines(pair)
    lines += [
        f"deprecation {d.file} {d.tool} {d.version} {d.text}"
        for d in outcome.deprecations_of(execution.pairs)
    ]
    lines += [
        f"leftover placeholder {leftover.placeholder} in {leftover.destination} "
        f"(from {leftover.shipped})"
        for leftover in run.leftovers
    ]
    lines.append(_canary_line(inventory.canary.invocation, execution.canary))
    lines.append(_verdict_line(run, green))
    return lines


def _pair_lines(pair: outcome.Pair) -> list[str]:
    status, version, message = _pair_fields(pair.outcome)
    tool = f"{pair.tool} {version}" if version else pair.tool
    head = f"{status}  {pair.file}  {tool}"
    return [head, textwrap.indent(message, INDENT)] if message else [head]


def _canary_line(tool: str, canary: outcome.CanaryOutcome) -> str:
    match canary:
        case outcome.Rejected(version):
            return f"canary rejected by {tool} {version}"
        case outcome.Accepted(version):
            return f"canary accepted by {tool} {version}: the canary no longer bites"
        case outcome.CanaryNotRun(reason):
            return f"canary not run: {reason}"


def _verdict_line(run: _Run, green: bool) -> str:
    pairs = run.execution.pairs
    if green:
        return f"verdict green: all {len(pairs)} pairs passed and the canary was rejected"
    failed = sum(isinstance(pair.outcome, outcome.Failed) for pair in pairs)
    not_run = sum(isinstance(pair.outcome, outcome.NotRun) for pair in pairs)
    reasons = [
        *([f"{failed} pairs failed"] if failed else []),
        *([f"{not_run} pairs not run"] if not_run else []),
        *([f"{len(run.leftovers)} placeholders left unfilled"] if run.leftovers else []),
        *(
            []
            if isinstance(run.execution.canary, outcome.Rejected)
            else ["the canary was not rejected"]
        ),
        *([] if pairs else ["no file was read by any tool"]),
    ]
    return f"verdict red: {', '.join(reasons)}"


# -- The machine line ----------------------------------------------------------------------------


def _report(run: _Run, green: bool) -> dict[str, object]:
    execution = run.execution
    return {
        "schema": REPORT_SCHEMA,
        "tools": dict(execution.versions),
        "runtimes": dict(run.runtimes),
        "pairs": [_pair_record(pair) for pair in execution.pairs],
        "deprecations": [asdict(d) for d in outcome.deprecations_of(execution.pairs)],
        "leftovers": [
            {
                "file": leftover.destination,
                "placeholder": leftover.placeholder,
                "shipped": leftover.shipped,
            }
            for leftover in run.leftovers
        ],
        "canary": _canary_record(execution.canary),
        "verdict": "green" if green else "red",
    }


def _pair_record(pair: outcome.Pair) -> dict[str, str | None]:
    status, version, message = _pair_fields(pair.outcome)
    return {
        "file": pair.file,
        "tool": pair.tool,
        "outcome": status,
        "version": version,
        "message": message,
    }


def _pair_fields(result: outcome.Outcome) -> tuple[str, str | None, str]:
    """The report's outcome word, the version the tool ran at, and its message or reason."""
    match result:
        case outcome.Passed(version):
            return "passed", version, ""
        case outcome.Failed(version, message):
            return "failed", version, message
        case outcome.NotRun(reason):
            return "not run", None, reason


def _canary_record(canary: outcome.CanaryOutcome) -> dict[str, str | None]:
    match canary:
        case outcome.Rejected(version):
            return {"outcome": "rejected", "version": version}
        case outcome.Accepted(version):
            return {"outcome": "accepted", "version": version}
        case outcome.CanaryNotRun():
            return {"outcome": "not run", "version": None}


if __name__ == "__main__":
    sys.exit(main())
