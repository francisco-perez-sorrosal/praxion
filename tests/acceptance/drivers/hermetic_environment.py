"""Driver for the suite's test environment, observed from inside a test of each Python pocket.

A scenario describes the shell a developer starts the suite from (a home, per-user locations,
git configuration and the variables an outer Claude session or git hook carries) and the body of
a probe: test functions that only observe and record what they see, never assert. This driver
writes the probe as a module inside the pocket's own test tree, so the pocket's runner
configuration and fixtures apply to it as they apply to every other test there, runs the pocket's
default test command on that one module, and hands back what each probe test recorded. The
probe module is removed again whatever the run did.

Bound here, because the base commit fixes it:

* the pockets and their default commands: the root (`python -m pytest`, rootdir the checkout),
  `eval` and `task-chronograph-mcp` (`uv run --project <pocket> pytest`, rootdir the pocket);
* a probe module is named `probe_env_<id>.py`, a name no default run collects, and is run with
  `-o python_files=probe_env_*.py`;
* every host tool a scenario could reach by name (`brew`, `npm`, `launchctl`, `pipx`, `uv`,
  `scc`, `go`, and `claude`) is a stand-in on the developer shell's search path that records the
  call in a log and changes nothing; `uv` itself is run by its absolute path.

Unbound, raising until a binding step names the interface: how a test declares an opt-out, the
opt-out count check, and the canary of each pocket.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
LIFECYCLE_TOOL = REPO_ROOT / "scripts" / "praxion-project"
PLUGIN_KEY = "praxion@bit-agora"
PROBE_PREFIX = "probe_env_"
HOST_TOOLS = ("brew", "npm", "launchctl", "pipx", "uv", "scc", "go")
LOCATION_NAMES = ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME")
DEVELOPER_NAME = "Developer Marker"
DEVELOPER_EMAIL = "developer-marker@example.invalid"
GLOBAL_CONFIG_MARKER = "global-config-marker"
XDG_CONFIG_MARKER = "xdg-config-marker"
OUTER_VALUE_MARKER = "outer-session-marker"
AMBIENT_PREFIXES = ("CLAUDE", "GIT_", "PRAXION_")
_RUN_TIMEOUT = 600


@dataclass(frozen=True)
class Pocket:
    label: str
    root: Path
    tests_dir: Path
    uses_uv: bool


ROOT_TESTS = Pocket("root/tests", REPO_ROOT, REPO_ROOT / "tests", uses_uv=False)
ROOT_SCRIPTS = Pocket("root/scripts", REPO_ROOT, REPO_ROOT / "scripts", uses_uv=False)
EVAL = Pocket("eval", REPO_ROOT / "eval", REPO_ROOT / "eval" / "tests", uses_uv=True)
CHRONOGRAPH = Pocket(
    "task-chronograph-mcp",
    REPO_ROOT / "task-chronograph-mcp",
    REPO_ROOT / "task-chronograph-mcp" / "tests",
    uses_uv=True,
)
EVERY_POCKET_SITE = (ROOT_TESTS, ROOT_SCRIPTS, EVAL, CHRONOGRAPH)
EVERY_POCKET = (ROOT_TESTS, EVAL, CHRONOGRAPH)


def real_uv() -> str | None:
    """The machine's `uv`, by absolute path; None when it has none."""
    return shutil.which("uv")


# -- The developer's shell ------------------------------------------------------------------------


@dataclass(frozen=True)
class Shell:
    """The shell a developer starts the suite from, built inside the scenario's scratch area."""

    env: dict[str, str] = field(repr=False)  # never printed: it carries the machine's variables
    dev_home: Path
    host_log: Path
    outer_values: dict[str, str] = field(
        repr=False
    )  # the CLAUDE*, GIT_* and PRAXION_* values the shell carries
    hook_repo: Path | None = (
        None  # the repository a git hook's GIT_DIR points at, when inside a hook
    )

    def host_calls(self) -> list[str]:
        return self.host_log.read_text().splitlines() if self.host_log.exists() else []


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _stand_ins(scratch: Path, host_log: Path) -> Path:
    bin_dir = scratch / "host-bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    for name in (*HOST_TOOLS, "claude"):
        status = 1 if name == "claude" else 0
        script = _write(
            bin_dir / name,
            f'#!/bin/sh\necho "{name} $*" >> "{host_log}"\necho "host {name} reached"\n'
            f"exit {status}\n",
        )
        script.chmod(0o755)
    return bin_dir


def _uv_location(subcommand: str, env: dict[str, str]) -> str | None:
    uv = real_uv()
    if uv is None:
        return None
    done = subprocess.run(
        [uv, *subcommand.split()], capture_output=True, text=True, env=env, timeout=60
    )
    return done.stdout.strip() if done.returncode == 0 else None


def _keep_uv_reachable(env: dict[str, str]) -> None:
    """Point the shell's cache and data roots where this machine's uv keeps its cache and the
    interpreters it installed, so a pocket run under the scratch home downloads nothing."""
    cache = _uv_location("cache dir", dict(os.environ))
    pythons = _uv_location("python dir", dict(os.environ))
    if cache and Path(cache).name == "uv":
        env["XDG_CACHE_HOME"] = str(Path(cache).parent)
    elif cache:
        env["UV_CACHE_DIR"] = cache
    if pythons and Path(pythons).parts[-2:] == ("uv", "python"):
        env["XDG_DATA_HOME"] = str(Path(pythons).parent.parent)
    elif pythons:
        env["UV_PYTHON_INSTALL_DIR"] = pythons


def _seed_developer_home(home: Path) -> None:
    _write(
        home / ".gitconfig",
        f"[user]\n\tname = {DEVELOPER_NAME}\n\temail = {DEVELOPER_EMAIL}\n"
        f"[praxionprobe]\n\torigin = {GLOBAL_CONFIG_MARKER}\n[commit]\n\tgpgsign = false\n",
    )
    _write(home / ".config" / "git" / "config", f"[praxionprobe]\n\txdg = {XDG_CONFIG_MARKER}\n")
    _write(home / ".praxion" / "projects.json", '{"projects": []}\n')
    _write(home / ".claude" / "settings.json", "{}\n")
    registry = {"plugins": {PLUGIN_KEY: [{"scope": "user", "installPath": str(REPO_ROOT)}]}}
    _write(home / ".claude" / "plugins" / "installed_plugins.json", json.dumps(registry))


def developer_shell(scratch: Path, *, inside_session: bool = False) -> Shell:
    """A developer's shell whose home is `scratch/dev-home`, with a Praxion plugin registered.

    `inside_session` adds what an outer Claude session and a git hook export: CLAUDE*, GIT_* and
    PRAXION_* variables, every value one this driver can recognise again.
    """
    dev_home = scratch / "dev-home"
    host_log = scratch / "host-calls.log"
    _seed_developer_home(dev_home)
    env = {k: v for k, v in os.environ.items() if not k.startswith(AMBIENT_PREFIXES)}
    env.pop("PYTEST_ADDOPTS", None)
    env.update(
        HOME=str(dev_home),
        XDG_CONFIG_HOME=str(dev_home / ".config"),
        XDG_STATE_HOME=str(dev_home / ".local" / "state"),
        XDG_DATA_HOME=str(dev_home / ".local" / "share"),
        PATH=f"{_stand_ins(scratch, host_log)}{os.pathsep}{env.get('PATH', '')}",
        PYTHONDONTWRITEBYTECODE="1",
    )
    _keep_uv_reachable(env)
    outer: dict[str, str] = {}
    hook_repo = None
    if inside_session:
        hook_repo = scratch / "hook-repo"
        subprocess.run(["git", "init", "-q", str(hook_repo)], check=True, env=env, timeout=60)
        outer = {
            "CLAUDECODE": "1",
            "CLAUDE_CODE_ENTRYPOINT": OUTER_VALUE_MARKER,
            "CLAUDE_PROJECT_DIR": str(dev_home / OUTER_VALUE_MARKER),
            "CLAUDE_CONFIG_DIR": str(dev_home / ".claude"),
            "GIT_DIR": str(hook_repo / ".git"),
            "GIT_WORK_TREE": str(hook_repo),
            "GIT_INDEX_FILE": str(hook_repo / ".git" / "index"),
            "GIT_CONFIG_GLOBAL": str(dev_home / ".gitconfig"),
            "GIT_AUTHOR_NAME": OUTER_VALUE_MARKER,
            "PRAXION_HOME": str(dev_home / ".praxion"),
            "PRAXION_OUTER_SETTING": OUTER_VALUE_MARKER,
        }
        env.update(outer)
    return Shell(env, dev_home, host_log, outer, hook_repo)


# -- The probe ------------------------------------------------------------------------------------

_PROBE_HEADER = '''\
"""A probe written by the acceptance suite: it records what a test of this pocket sees."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

RESULTS = pathlib.Path({results!r})
REAL_UV = {real_uv!r}
LIFECYCLE_TOOL = {tool!r}
LOCATION_NAMES = {locations!r}
AMBIENT_PREFIXES = {prefixes!r}
HOST_TOOLS = {host_tools!r}

_CHILD = (
    "import json, os, pathlib, shutil, subprocess, tempfile\\n"
    "origins = subprocess.run(['git', 'config', '--list', '--show-origin'],"
    " cwd=tempfile.gettempdir(), capture_output=True, text=True).stdout\\n"
    "print(json.dumps({{'env': dict(os.environ), 'home': str(pathlib.Path.home()),"
    " 'tools': {{t: shutil.which(t) for t in {host_tools!r}}}, 'git_origins': origins}}))\\n"
)


def record(name, value):
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / (name + ".json")).write_text(json.dumps(value))


def own_view():
    """What this test's own process sees."""
    return {{
        "env": dict(os.environ),
        "home": str(pathlib.Path.home()),
        "tools": {{t: shutil.which(t) for t in HOST_TOOLS}},
        "tempdir": os.path.realpath(tempfile.gettempdir()),
    }}


def child_view(**kwargs):
    """What a child process started from this test sees."""
    done = subprocess.run([sys.executable, "-c", _CHILD], capture_output=True, text=True, **kwargs)
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {{"error": done.stdout + done.stderr}}


def run_named(argv, **kwargs):
    """Run a command by name from the search path; never raises."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=120, **kwargs)
    except OSError as error:
        return {{"exit": None, "out": str(error)}}
    return {{"exit": done.returncode, "out": done.stdout + done.stderr}}

'''


@dataclass(frozen=True)
class ProbeRun:
    pocket: Pocket
    exit_code: int
    output: str
    results_dir: Path

    def result(self, name: str) -> Any:
        """What the probe test that records `name` saw; fails with the run's output if it saw
        nothing (it did not run, or errored before recording)."""
        path = self.results_dir / f"{name}.json"
        if not path.exists():
            raise AssertionError(
                f"the probe recorded no {name!r} in the {self.pocket.label} pocket "
                f"(exit {self.exit_code}):\n{self.output[-4000:]}"
            )
        return json.loads(path.read_text())


def _probe_source(body: str, results: Path) -> str:
    header = _PROBE_HEADER.format(
        results=str(results),
        real_uv=real_uv(),
        tool=str(LIFECYCLE_TOOL),
        locations=LOCATION_NAMES,
        prefixes=AMBIENT_PREFIXES,
        host_tools=HOST_TOOLS,
    )
    return header + "\n" + textwrap.dedent(body)


def _command(pocket: Pocket, probe: Path) -> list[str]:
    options = ["-o", f"python_files={PROBE_PREFIX}*.py", "-p", "no:cacheprovider", "-q"]
    if not pocket.uses_uv:
        # Two workers: the run goes through xdist the way the root's default run does.
        return [sys.executable, "-m", "pytest", str(probe), *options, "-n", "2"]
    uv = real_uv()
    if uv is None:
        raise AssertionError("uv is not installed; the pocket's default command cannot run")
    return [uv, "run", "--project", str(pocket.root), "pytest", str(probe), *options]


def run_probe(scratch: Path, body: str, shell: Shell, pocket: Pocket = ROOT_TESTS) -> ProbeRun:
    """Run the probe `body` as a test module of `pocket`, started from `shell`."""
    token = uuid.uuid4().hex[:12]
    results = scratch / f"probe-results-{token}"
    probe_dir = pocket.tests_dir / f"_{PROBE_PREFIX}{token}"
    probe = probe_dir / f"{PROBE_PREFIX}{token}.py"
    try:
        _write(probe, _probe_source(body, results))
        done = subprocess.run(
            _command(pocket, probe),
            cwd=pocket.root,
            env=shell.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=_RUN_TIMEOUT,
        )
    finally:
        shutil.rmtree(probe_dir, ignore_errors=True)
    return ProbeRun(pocket, done.returncode, done.stdout + done.stderr, results)


# -- Readings over what a probe saw ---------------------------------------------------------------


def is_inside(path: str | None, root: str | Path) -> bool:
    if not path:
        return False
    resolved, base = Path(os.path.realpath(path)), Path(os.path.realpath(root))
    return resolved == base or base in resolved.parents


def git_origin_files(origins: str) -> list[str]:
    """The configuration files `git config --list --show-origin` read from."""
    files = []
    for line in origins.splitlines():
        origin = line.split("\t", 1)[0]
        if origin.startswith("file:"):
            files.append(origin.removeprefix("file:"))
    return files


def uv_answer(shell: Shell, subcommand: str) -> str | None:
    """What this machine's uv answers to `subcommand` in the developer's shell itself."""
    return _uv_location(subcommand, shell.env)


def run_named_in(shell: Shell, argv: list[str], cwd: Path | None) -> str:
    """Run `argv` in the developer's shell (outside any test) and return its stdout."""
    env = {k: v for k, v in shell.env.items() if not k.startswith("GIT_")}
    done = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
    return done.stdout.strip()


def refusal_problems(call: dict[str, Any], tool: str) -> list[str]:
    """Why a recorded call is not a refusal that names the tool, says the test environment
    refused it and says how to opt out; empty when it is one."""
    text = (call.get("out") or "").lower()
    problems = []
    if call.get("exit") in (0, None):
        problems.append(f"exit {call.get('exit')}, not a failure")
    if tool not in text:
        problems.append("does not name the tool")
    if "refus" not in text:
        problems.append("does not say it was refused")
    if "opt" not in text:
        problems.append("does not say how to opt out")
    return problems


# -- Unbound: opt-outs and canaries ---------------------------------------------------------------


class UnboundDriverError(NotImplementedError):
    """A boundary the scenarios rely on that no step has bound to the designed interface yet."""


HOST_TOOL_REFUSAL = "host-tool refusal"
HOME_REDIRECT = "home and configuration redirect"


def opt_out_declaration(protection: str, reason: str) -> str:
    """The source line(s) that, placed directly above a test function, declare an opt-out of
    `protection` with `reason`."""
    raise UnboundDriverError(
        "A test declares an opt-out that names the one protection it lifts (the host-tool "
        "refusal, or the home and configuration redirect) and a reason; no binding to the "
        "declaration's designed form exists yet."
    )


@dataclass(frozen=True)
class CheckRun:
    exit_code: int
    output: str


def run_opt_out_count_check(scratch: Path, declarations: list[tuple[str, str]]) -> CheckRun:
    """Run the opt-out count check over the suite with `declarations` (protection, reason)
    added, one probe test each."""
    raise UnboundDriverError(
        "The opt-out count check runs in the root pocket's default run over every Python "
        "pocket and lists each opt-out with its protection, reason and covered tests; no "
        "binding to how it is selected and fed extra declarations exists yet."
    )


def run_pocket_canary(pocket: Pocket, *, environment_present: bool) -> CheckRun:
    """Run `pocket`'s canary through its default command, with the test environment present or
    absent."""
    raise UnboundDriverError(
        "Each Python pocket's default run carries a canary that passes only under the test "
        "environment; no binding to the canary's selection, or to running the pocket with the "
        "environment taken away, exists yet."
    )
