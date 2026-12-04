#!/usr/bin/env python3
"""Gate liveness: does each gate still bite on known input, in production shape?

    check_gates_bite.py [--gate ID]... [--json] [--json-report PATH] [--repo-root DIR]

`check_gate_liveness.py` reads the repository for gates that cannot fire; this command fires them,
on known input, the way a pipeline runs them.

Runs one probe per selected gate (`mutation-sensor`, `observation-hooks`,
`spawn-count`, `selection-audit`; all four when no `--gate` is given), always in
that fixed order, and prints one verdict per gate. A probe is a module under
`scripts/gate_probes/` exposing `run(repo_root, env) -> Verdict`; this command
holds no probe logic, only the registry, containment and rendering.

What each probe does, in that order:

- `mutation-sensor`: the sensor run on a seeded fixture inside the checkout's tree, so it
  inherits the project's pytest configuration, must report the planted survivors and kill the rest.
- `observation-hooks`: a spawn replayed through the registered hooks from a subdirectory of a
  scratch checkout must land in that checkout's log.
- `spawn-count`: `spawn_count.py`'s tally over rows those hooks wrote, never hand-written ones,
  must match the known spawns and resumes.
- `selection-audit`: the default suite traced once; every tracked file a test read, in its own
  process or a child, must select that test when it changes, asked of
  `resolve_test_scope.py --per-path`.

Time limits are 300/60/120 s for the first three, and for the selection audit 360 s plus the
audit's own declared bound (`[tool.praxion.gate-liveness] selection-audit-timeout-seconds` in
`pyproject.toml`, read by `gate_probes/suite_bound.py`, never the step loop's
`gate-timeout-seconds`; an undeclared bound fails the audit naming the key).

Nothing passes by default. A probe module that does not exist, raises, returns
something other than its own gate's verdict, or outlives its time limit becomes
a failed verdict whose reason reads `expected ...; observed ...`, and the
remaining probes still run. Each probe runs in its own process group, so a
timeout kills the probe and the children that stay in its group. A probe that
starts children in their own sessions (the selection audit does, to kill its
own traced runs) is outside that reach and must finish within its own limits,
which sit below the CLI's.

Probes see a scrubbed environment: no session, credential or git-plumbing
variables (`CLAUDE*`, `PRAXION_*`, `GIT_*`, `ANTHROPIC_*`, `GH_TOKEN`,
`GITHUB_TOKEN`; the list is in `_scratch_environment.py`), so a run on a developer machine
reads the same as a scheduled one with no secret. Probes leave no trace in the checkout.

The report is the schema-1 JSON of `gate_probes/verdict.py` (`--json`) or one
`PASS`/`FAIL` line per gate; `--json-report PATH` also writes the JSON to PATH once the
verdicts are in, whatever the stdout form, and exits 2 on a PATH whose directory is missing,
or that is itself a directory, before any probe runs; a write that fails after the run exits 2
naming why. Exit codes: 0 every selected gate passes, 1 any
fails, 2 usage error, a report that could not be written, or no usable repository
root. The root is `--repo-root`, else
the git toplevel of the working directory; it is never derived from this file's
location (managed projects run scripts through a symlink into the plugin), and a
plugin-cache root is refused.

Run it with the project's interpreter (`.venv/bin/python scripts/check_gates_bite.py ...`): under
an ambient `python3` that lacks the plugins the suite's options need, the selection probe fails
within seconds with pytest's exit code 4. A plain run waits for the audit's longer bound, so do
not wait on it as a pre-merge check; `--gate` picks the fast probes.

Praxion-only, so deliberately not executable: its probes audit this repository's own gates, and on
a user's `PATH` it would report every gate dead in a project that has none of them.

Runs weekly and on dispatch in `.github/workflows/gate-liveness.yml` (`Gate liveness`, read-only,
no secret): the three fast probes in one job (`--gate mutation-sensor --gate observation-hooks
--gate spawn-count`), the selection audit alone in another, and beside them the
`liveness`-marked scenarios (deselected by default) in `tests/acceptance` and, split across two
jobs, `tests/e2e`; each job's limit is at least 10 minutes and carries the `# sized:` reading it
came from.

Stdlib-only; the weekly run starts it with the project's `.venv/bin/python`.
Tests: `scripts/test_check_gates_bite.py`.
"""

from __future__ import annotations

import argparse
import dataclasses
import os
import signal
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import _scratch_environment as scratch  # noqa: E402
from _repo_root import git_toplevel_from_cwd, is_plugin_cache_path  # noqa: E402
from gate_probes.suite_bound import Declared, read_audit_bound  # noqa: E402
from gate_probes.verdict import GateId, Verdict, parse_json, render_json  # noqa: E402

EXIT_PASS = 0
EXIT_FAILED = 1
EXIT_USAGE = 2

# Gate id -> "module:function", imported lazily so an absent probe is a failed
# verdict ("not implemented"), not an import error that hides the other gates.
PROBE_ENTRYPOINTS: dict[GateId, str] = {
    GateId.MUTATION_SENSOR: "gate_probes.mutation:run",
    GateId.OBSERVATION_HOOKS: "gate_probes.observation:run",
    GateId.SPAWN_COUNT: "gate_probes.spawn_count:run",
    GateId.SELECTION_AUDIT: "gate_probes.selection:run",
}

# Each probe's own allowance, in seconds. The selection audit also runs the default suite, which
# it bounds itself (`selection-audit-timeout-seconds`), so its limit is its allowance plus that
# bound, read as the probe reads it (`time_limit_s`).
TIME_LIMITS_S: dict[GateId, float] = {
    GateId.MUTATION_SENSOR: 300.0,
    GateId.OBSERVATION_HOOKS: 60.0,
    GateId.SPAWN_COUNT: 120.0,
    GateId.SELECTION_AUDIT: 360.0,
}

_TAIL_CHARS = 300

# Child exit codes; the bootstrap below hard-codes the same numbers.
_EXIT_ERROR = 3
_EXIT_UNIMPLEMENTED = 4

# The probe process: a fresh interpreter that inherits the parent's import path
# (made absolute, so a changed working directory cannot break it), loads the
# probe, and prints its verdict as a one-entry schema-1 report on the real
# stdout. Anything the probe prints goes to stderr instead.
_PROBE_CHILD = """
import os, sys
from pathlib import Path
entrypoint, repo_root, search_path = sys.argv[1:4]
sys.path[:0] = [entry for entry in search_path.split(os.pathsep) if entry]
real_stdout, sys.stdout = sys.stdout, sys.stderr
module_name, _, function_name = entrypoint.partition(":")
try:
    import importlib
    probe = getattr(importlib.import_module(module_name), function_name)
except ModuleNotFoundError as exc:
    print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
    sys.exit(4 if exc.name == module_name else 3)
except Exception as exc:
    print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
    sys.exit(3)
try:
    from gate_probes.verdict import Verdict, render_json
    verdict = probe(Path(repo_root), dict(os.environ))
    if not isinstance(verdict, Verdict):
        raise TypeError(f"the probe returned {verdict!r}, not a Verdict")
    real_stdout.write(render_json((verdict,)))
except BaseException as exc:
    print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
    sys.exit(3)
"""


class RootError(RuntimeError):
    """No usable repository root: the run cannot say anything about a checkout."""


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = _build_parser().parse_args(argv)
    except SystemExit as exc:  # argparse exits on usage errors; keep the int contract
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    if args.json_report and not args.json_report.parent.is_dir():
        print(
            f"error: the directory of --json-report {args.json_report} does not exist",
            file=sys.stderr,
        )
        return EXIT_USAGE
    if args.json_report and args.json_report.is_dir():  # refused now, not after the probes ran
        print(f"error: --json-report {args.json_report} is a directory", file=sys.stderr)
        return EXIT_USAGE
    try:
        repo_root = _resolve_root(args.repo_root)
    except RootError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    verdicts = run_gates(_selected(args.gate), repo_root, _scrubbed_env(os.environ))
    report = render_json(verdicts)
    print(report if args.json else _render_text(verdicts))
    if args.json_report and not _write_report(args.json_report, report):
        return EXIT_USAGE
    return EXIT_PASS if all(verdict.passed for verdict in verdicts) else EXIT_FAILED


def _write_report(path: Path, report: str) -> bool:
    """Write the report to PATH; False, with the reason on stderr, when it cannot be written."""
    try:
        path.write_text(report + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"error: --json-report {path} could not be written: {exc}", file=sys.stderr)
        return False
    return True


def run_gates(gates: Sequence[GateId], repo_root: Path, env: Mapping[str, str]) -> list[Verdict]:
    return [run_probe(gate, repo_root, env) for gate in gates]


def run_probe(gate: GateId, repo_root: Path, env: Mapping[str, str]) -> Verdict:
    """One probe in its own process group, contained: always returns a verdict for `gate`."""
    limit = time_limit_s(gate, repo_root)
    command = [
        sys.executable,
        "-c",
        _PROBE_CHILD,
        PROBE_ENTRYPOINTS[gate],
        str(repo_root),
        os.pathsep.join(os.path.abspath(entry or ".") for entry in sys.path),
    ]
    started = time.monotonic()
    outcome = _run_child(command, repo_root, env, limit)
    return _judge(gate, outcome, limit, time.monotonic() - started)


def time_limit_s(gate: GateId, repo_root: Path) -> float:
    """The time `gate`'s probe may take: its allowance, plus the audit's declared bound if it has one.

    An undeclared bound adds nothing, so the probe reports the missing key instead of being killed.
    """
    allowance = TIME_LIMITS_S[gate]
    if gate is not GateId.SELECTION_AUDIT:
        return allowance
    match read_audit_bound(repo_root):
        case Declared(seconds):
            return allowance + seconds
        case _:
            return allowance


def _run_child(
    command: list[str], cwd: Path, env: Mapping[str, str], limit: float
) -> subprocess.CompletedProcess[str] | None:
    """The finished child, or None when it outlived `limit` (killed with its whole group)."""
    try:
        child = subprocess.Popen(
            command,
            cwd=cwd,
            env=dict(env),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
    except OSError as exc:
        return subprocess.CompletedProcess(command, _EXIT_ERROR, "", f"{type(exc).__name__}: {exc}")
    try:
        stdout, stderr = child.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        child.communicate()
        return None
    return subprocess.CompletedProcess(command, child.returncode, stdout, stderr)


def _judge(
    gate: GateId, outcome: subprocess.CompletedProcess[str] | None, limit: float, elapsed: float
) -> Verdict:
    """Turn what the probe process did into the verdict for `gate`."""
    if outcome is None:
        return _failed(
            gate, f"the probe to finish within {limit:g} s", "it was still running", elapsed
        )
    if outcome.returncode == _EXIT_UNIMPLEMENTED:
        module = PROBE_ENTRYPOINTS[gate].partition(":")[0]
        observed = f"probe not implemented ({_tail(outcome.stderr)})"
        return _failed(gate, f"a probe module {module}", observed, elapsed)
    if outcome.returncode != 0:
        observed = f"it failed with exit {outcome.returncode}: {_tail(outcome.stderr)}"
        return _failed(gate, "the probe to return a verdict", observed, elapsed)
    try:
        (verdict,) = parse_json(outcome.stdout)
    except (ValueError, KeyError, TypeError) as exc:
        return _failed(gate, "a readable verdict", f"{type(exc).__name__}: {exc}", elapsed)
    if verdict.gate != gate:
        return _failed(
            gate, f"a verdict for {gate.value}", f"one for {verdict.gate.value}", elapsed
        )
    return dataclasses.replace(verdict, elapsed_s=elapsed)


def _tail(text: str) -> str:
    """The last of a child's stderr, on one line: the exception line, not the traceback."""
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return lines[-1][:_TAIL_CHARS] if lines else "no output"


def _failed(gate: GateId, expected: str, observed: str, elapsed: float) -> Verdict:
    return Verdict(
        gate=gate,
        passed=False,
        reason=f"expected {expected}; observed {observed}",
        elapsed_s=elapsed,
    )


def _resolve_root(cli_root: str | None) -> Path:
    root = Path(cli_root).resolve() if cli_root else git_toplevel_from_cwd()
    if root is None:
        raise RootError("not inside a git repository; pass --repo-root")
    root = root.resolve()
    if is_plugin_cache_path(root):
        raise RootError(f"{root} is a plugin cache, not a checkout")
    return root


def _scrubbed_env(environ: Mapping[str, str]) -> dict[str, str]:
    return scratch.scrubbed(environ)


def _selected(requested: Sequence[str] | None) -> list[GateId]:
    chosen = {GateId(value) for value in requested} if requested else set(GateId)
    return [gate for gate in GateId if gate in chosen]


def _render_text(verdicts: Sequence[Verdict]) -> str:
    lines = []
    for verdict in verdicts:
        state = "PASS" if verdict.passed else "FAIL"
        lines.append(f"{state} {verdict.gate.value} ({verdict.elapsed_s:.1f}s)")
        if verdict.reason:
            lines.append(f"  {verdict.reason}")
        lines.extend(f"  unselected read: {test} reads {read}" for test, read in verdict.unselected)
        lines.extend(f"  note: {note}" for note in verdict.notes)
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prove each gate still bites on known input.")
    parser.add_argument(
        "--gate",
        action="append",
        choices=[gate.value for gate in GateId],
        help="run only this gate (repeatable); default all four",
    )
    parser.add_argument("--json", action="store_true", help="emit the schema-1 JSON report")
    parser.add_argument(
        "--json-report",
        type=Path,
        metavar="PATH",
        help="also write the schema-1 JSON report to PATH (its directory must exist)",
    )
    parser.add_argument("--repo-root", help="repo root override (default: git toplevel of cwd)")
    return parser


if __name__ == "__main__":
    sys.exit(main())
