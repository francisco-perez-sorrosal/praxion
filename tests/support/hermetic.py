"""A pytest plugin that gives every test a home, per-user locations and git configuration of its own.

The root `conftest.py` registers it as `praxion_hermetic`; elsewhere load it with
`-p tests.support.hermetic`. Two layers share one builder:

* a per-process floor, set in `pytest_configure` (the controller and every xdist worker), so code
  that runs outside a test function (module-, package- and session-scoped fixtures, import-time
  constants) never sees the outer session's home;
* a function-scoped autouse fixture that lays a fresh area over the floor for each test and puts
  `os.environ` back exactly afterwards, with a read-only directory of refusing stand-ins for the
  host's package managers and service launcher first on its search path.

The environment is `os.environ` itself, not patched lookups, so every child process inherits it
whether or not the test passes an `env`. A declared keep-list pins the few tool locations that must
stay the developer's real ones, so the redirect costs no download or rebuild.

The run's `uv` comes from `UV` when it names an executable (`uv run` exports it), else from the
first `uv` on the search path the run started with, else there is none. The floor pins it as `UV`
for every test, child and nested run, so what a test reaches by name and what a child run launched
from it uses are the one executable. The declared limit: a bare run from a shell whose first `uv`
is a stand-in takes that stand-in, so set `UV` to the real one.

The fixture `environment_canary` reports what is wrong with the environment a test runs in, so each
pocket can hold one test that fails where the plugin is absent.

Two markers, `uses_real_host_tools(reason=...)` and `uses_real_home(reason=...)`, lift one protection
each; the run's summary lists every opted-out test with its reason. A marker reaches what its
declaration site covers: on a module, each test and, for the home marker, the module's module-scoped
fixtures (a module-scoped autouse fixture lifts the floor around them and puts it back); on a class
or a function, each covered test only. The declared limit: a session- or package-scoped fixture first
created lazily inside an opted-out module is built under the lifted home and outlives it.
"""

from __future__ import annotations

import importlib.util
import json
import os
import secrets
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOOR_PREFIX = "praxion-hermetic-"
WORKER_INPUT_KEY = "praxion_developer_identity"
WORKER_LOCATIONS_KEY = "praxion_developer_locations"
WORKER_SCRATCH_KEY = "praxion_scratch_identity"
# Only the one write no home redirect contains: a hook a test spawns would post to the developer's
# live event server. The other Praxion writes land under the test's own home.
DISABLED_SIDE_EFFECTS = ("PRAXION_DISABLE_EVENT_POSTING",)
_QUERY_TIMEOUT_SECONDS = 30
UV_VARIABLE = "UV"
REFUSED_TOOLS = ("brew", "npm", "launchctl", "pipx")
REFUSED_UV_SUBCOMMAND = "tool"
REFUSAL_EXIT_CODE = 126
HOST_TOOL_BIN_NAME = "host-tool-bin"
HOST_TOOL_OPT_OUT = "uses_real_host_tools"
HOME_OPT_OUT = "uses_real_home"
OPT_OUTS = {
    HOST_TOOL_OPT_OUT: "host-tool refusal",
    HOME_OPT_OUT: "home and configuration redirect",
}
OPT_OUT_SUMMARY_TITLE = "opted-out tests:"
PLACEHOLDER_REASONS = frozenset({"todo", "tbd", "n/a", "na", "none"})
_READ_ONLY_DIRECTORY = 0o555


def _load_scratch_environment():
    """The scrub leaf, loaded by path so a pocket outside the root can use it too."""
    name = "_scratch_environment"
    if name in sys.modules:
        return sys.modules[name]
    path = REPO_ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_leaf = _load_scratch_environment()
scrubbed = _leaf.scrubbed
git_isolation = _leaf.git_isolation
REDIRECTED_LOCATIONS = ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME")
GIT_CONFIG_REDIRECT = tuple(git_isolation(Path()))


# -- What stays the developer's own ---------------------------------------------------------------


@dataclass(frozen=True)
class Kept:
    """A name pinned to the developer's real location, and why.

    `home_default` is the directory under the real home the tool falls back to when the name is
    unset; `uv_subcommand` is what `uv` is asked when the name is unset.
    """

    name: str
    reason: str
    home_default: str | None = None
    uv_subcommand: str | None = None


KEEP_LIST = (
    Kept(
        "XDG_CACHE_HOME",
        "tools keep their downloads and build caches here; a fresh one per test downloads again",
        home_default=".cache",
    ),
    Kept(
        "UV_CACHE_DIR",
        "uv's package cache, as the real uv reports it; a fresh one rebuilds every environment",
        uv_subcommand="cache dir",
    ),
    Kept(
        "UV_PYTHON_INSTALL_DIR",
        "the interpreters uv installed, as the real uv reports it; a fresh one downloads them",
        uv_subcommand="python dir",
    ),
    Kept(
        "RUSTUP_HOME",
        "rustup's installed toolchains; the default lives under the home the test no longer has",
        home_default=".rustup",
    ),
    Kept(
        "CARGO_HOME",
        "cargo's registry and installed binaries; the default lives under the home the test "
        "no longer has",
        home_default=".cargo",
    ),
)


def ask_uv(uv: str | None, environ: Mapping[str, str]) -> dict[str, str]:
    """What the real `uv` (by absolute path) reports for each kept name `environ` leaves unset.

    A `uv` that is absent, slow or failing reports nothing, and that name is simply not pinned.
    """
    if uv is None:
        return {}
    reports = {}
    for kept in KEEP_LIST:
        if kept.uv_subcommand is None or kept.name in environ:
            continue
        try:
            done = subprocess.run(
                [uv, *kept.uv_subcommand.split()],
                env=dict(environ),
                capture_output=True,
                text=True,
                timeout=_QUERY_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if done.returncode == 0 and done.stdout.strip():
            reports[kept.name] = done.stdout.strip()
    return reports


def kept_values(
    environ: Mapping[str, str], home: Path, uv_reports: Mapping[str, str]
) -> dict[str, str]:
    """The real value of each kept name that has one: what is set, else what `uv` reported, else
    the default directory under `home` when it exists."""
    values = {}
    for kept in KEEP_LIST:
        default = home / kept.home_default if kept.home_default else None
        if kept.name in environ:
            values[kept.name] = environ[kept.name]
        elif kept.name in uv_reports:
            values[kept.name] = uv_reports[kept.name]
        elif default is not None and default.is_dir():
            values[kept.name] = str(default)
    return values


# -- The area a process or a test lives in --------------------------------------------------------


@dataclass(frozen=True)
class Identity:
    name: str
    email: str


def scratch_identity() -> Identity:
    """A git identity no committed line holds: its token is new for every call."""
    token = secrets.token_hex(4)
    return Identity(f"Scratch Tester {token}", f"scratch-{token}@example.invalid")


def build_area(area: Path, identity: Identity) -> dict[str, str]:
    """Create the home, per-user locations and git configuration under `area`; return the
    variables that point a process at them."""
    home = area / "home"
    locations = {
        "XDG_CONFIG_HOME": area / "xdg" / "config",
        "XDG_DATA_HOME": area / "xdg" / "data",
        "XDG_STATE_HOME": area / "xdg" / "state",
    }
    for directory in (home, *locations.values()):
        directory.mkdir(parents=True, exist_ok=True)
    gitconfig = area / ".gitconfig"
    gitconfig.write_text(
        f"[user]\n\tname = {identity.name}\n\temail = {identity.email}\n", encoding="utf-8"
    )
    return {
        "HOME": str(home),
        **{name: str(path) for name, path in locations.items()},
        **git_isolation(gitconfig),
        "GIT_TERMINAL_PROMPT": "0",
        **dict.fromkeys(DISABLED_SIDE_EFFECTS, "1"),
    }


def replace_environment(environ: Mapping[str, str]) -> None:
    """Make `os.environ` hold exactly `environ`."""
    os.environ.clear()
    os.environ.update(environ)


# -- Host tools that refuse -----------------------------------------------------------------------


def _refusal(tool: str) -> str:
    """The shell lines that refuse `tool`: its name, who refused it, and the way out."""
    message = (
        f"{tool}: refused by the test environment, which keeps tests off the host's package "
        f"managers and service launcher. To opt out and use the real {tool}, mark the test with "
        f"@pytest.mark.{HOST_TOOL_OPT_OUT}(reason=...)."
    )
    return f"echo {shlex.quote(message)} >&2\nexit {REFUSAL_EXIT_CODE}\n"


def _uv_stand_in(real_uv: str) -> str:
    """Refuses `uv tool`; every other subcommand is the real `uv`, found by absolute path."""
    return (
        f'if [ "$1" = {REFUSED_UV_SUBCOMMAND} ]; then\n{_refusal("uv " + REFUSED_UV_SUBCOMMAND)}fi\n'
        f'exec {shlex.quote(real_uv)} "$@"\n'
    )


def write_host_tool_bin(base: Path, real_uv: str | None) -> Path:
    """Create the read-only directory of stand-ins under `base`; return it.

    `real_uv` is resolved before any search path changes, so the stand-in never finds itself.
    Without a `uv` there is nothing for a `uv tool` call to reach, so no stand-in is written.
    """
    directory = base / HOST_TOOL_BIN_NAME
    directory.mkdir(parents=True)
    bodies = {tool: _refusal(tool) for tool in REFUSED_TOOLS}
    if real_uv is not None:
        bodies["uv"] = _uv_stand_in(real_uv)
    for tool, body in bodies.items():
        script = directory / tool
        script.write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
        script.chmod(stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP)
    directory.chmod(_READ_ONLY_DIRECTORY)
    return directory


def starting_environment(
    area: Path,
    identity: Identity,
    host_tool_bin: Path,
    base_path: str,
    *,
    redirect: bool = True,
    refuse: bool = True,
) -> dict[str, str]:
    """The variables a test starts with. `redirect` lifts or keeps the home, per-user locations
    and git configuration; `refuse` lifts or keeps the host-tool stand-ins. Each stands alone."""
    environ = build_area(area, identity) if redirect else {}
    if refuse:
        environ["PATH"] = os.pathsep.join(filter(None, (str(host_tool_bin), base_path)))
    return environ


# -- Opt-outs -------------------------------------------------------------------------------------


def validate_reason(text: object) -> str:
    """The reason, stripped; `ValueError` when it says nothing.

    Empty, whitespace-only and punctuation-only text (`...`) and the placeholders `TODO`, `n/a` and
    their kin are not reasons. The one check for every declaration: the fixture and the census.
    """
    if not isinstance(text, str):
        raise ValueError(f"a reason is text saying why the test needs the real thing, not {text!r}")
    reason = text.strip()
    if not any(c.isalnum() for c in reason) or reason.lower() in PLACEHOLDER_REASONS:
        raise ValueError(
            f"the reason {text!r} says nothing about why the test needs the real thing"
        )
    return reason


def declared_opt_outs(node: pytest.Node) -> dict[str, str]:
    """Each opt-out marker on `node` with its validated reason; `ValueError` names a bad one."""
    declared = {}
    for name in OPT_OUTS:
        marker = node.get_closest_marker(name)
        if marker is None:
            continue
        try:
            declared[name] = validate_reason(marker.kwargs.get("reason"))
        except ValueError as problem:
            raise ValueError(
                f"@pytest.mark.{name}(reason=...) on {node.nodeid}: {problem}"
            ) from None
    return declared


def lift_home_redirect(outer: Mapping[str, str]) -> None:
    """Give `os.environ` the developer's home and per-user locations back, and drop the git
    variables that cut git off from the machine's configuration. The scrub stays as it is."""
    for name in REDIRECTED_LOCATIONS:
        if name in outer:
            os.environ[name] = outer[name]
        else:
            os.environ.pop(name, None)
    for name in GIT_CONFIG_REDIRECT:
        os.environ.pop(name, None)


def pytest_terminal_summary(terminalreporter) -> None:
    """On the controller: every opted-out test that ran, with its protection and reason.

    The declarations travel as properties on each worker's reports, so the stats hold them
    whichever worker ran the test.
    """
    opted = {}
    for reports in terminalreporter.stats.values():
        for report in reports:
            for key, reason in getattr(report, "user_properties", ()):
                if key in OPT_OUTS:
                    opted[(report.nodeid, key)] = reason
    if not opted:
        return
    terminalreporter.write_line(OPT_OUT_SUMMARY_TITLE)
    for (nodeid, key), reason in sorted(opted.items()):
        terminalreporter.write_line(f"  {nodeid}  [{OPT_OUTS[key]}]  {reason}")


# -- The per-process floor ------------------------------------------------------------------------


@dataclass(frozen=True)
class Floor:
    scratch: Path
    developer: Identity
    scratch_identity: Identity
    outer_environ: Mapping[str, str]
    uv: str | None
    real_locations: Mapping[str, str]


_FLOOR = pytest.StashKey[Floor]()


def _git_config(key: str, cwd: Path, environ: Mapping[str, str]) -> str:
    """What `git config --get <key>` reports from `cwd`; empty when it is unset or git is absent."""
    try:
        done = subprocess.run(
            ["git", "config", "--get", key],
            cwd=cwd,
            env=dict(environ),
            capture_output=True,
            text=True,
            timeout=_QUERY_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def _developer_identity(config: pytest.Config, outer: Mapping[str, str]) -> Identity:
    """The identity git reports from the root directory before the floor hides it.

    An xdist worker starts inside the controller's floor, so the controller hands it the value.
    """
    handed = getattr(config, "workerinput", {}).get(WORKER_INPUT_KEY)
    if handed is not None:
        return Identity(**handed)
    return Identity(
        _git_config("user.name", config.rootpath, outer),
        _git_config("user.email", config.rootpath, outer),
    )


def _scratch_identity(config: pytest.Config) -> Identity:
    """The run's test identity: drawn once in the controller and handed to every xdist worker, so
    the floor and the per-test identities agree across workers (a run that pins the digest of
    user instructions carrying the identity needs one token per run)."""
    handed = getattr(config, "workerinput", {}).get(WORKER_SCRATCH_KEY)
    return Identity(**handed) if handed is not None else scratch_identity()


def _real_locations(config: pytest.Config, outer: Mapping[str, str]) -> dict[str, str]:
    """The developer's home and per-user locations, for a test that opts out of the redirect.

    Handed to an xdist worker for the same reason as the identity: its own `outer` is the floor.
    """
    handed = getattr(config, "workerinput", {}).get(WORKER_LOCATIONS_KEY)
    if handed is not None:
        return dict(handed)
    return {name: outer[name] for name in REDIRECTED_LOCATIONS if name in outer}


def _real_uv(outer: Mapping[str, str]) -> str | None:
    """The absolute path of the `uv` this run uses: `UV` when it names an executable file (`uv run`
    exports it), else the first `uv` on the search path the run started with, else none."""
    launcher = outer.get(UV_VARIABLE)
    if launcher and os.path.isfile(launcher) and os.access(launcher, os.X_OK):
        return os.path.abspath(launcher)
    found = shutil.which("uv", path=outer.get("PATH"))
    return os.path.abspath(found) if found else None


_OPT_OUT_REACH = (
    " for each test the declaration covers (a module's tests, a class's tests, or one function), and"
    " the run lists each; on a module, the home marker also covers its module-scoped fixtures. A"
    " session- or package-scoped fixture first created lazily inside an opted-out module is built under the"
    " real home and outlives it"
)


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    outer = dict(os.environ)
    developer = _developer_identity(config, outer)
    uv = _real_uv(outer)
    kept = kept_values(outer, Path.home(), ask_uv(uv, outer))
    scratch = Path(tempfile.mkdtemp(prefix=FLOOR_PREFIX)).resolve()
    identity = _scratch_identity(config)
    floor_uv = {UV_VARIABLE: uv} if uv is not None else {}
    replace_environment(
        {
            **scrubbed(outer, (*_leaf.SCRUBBED_NAMES, UV_VARIABLE)),
            **kept,
            **floor_uv,
            **build_area(scratch, identity),
        }
    )
    locations = _real_locations(config, outer)
    config.stash[_FLOOR] = Floor(scratch, developer, identity, outer, uv, locations)
    for name, protection in OPT_OUTS.items():
        config.addinivalue_line(
            "markers", f"{name}(reason): lifts the {protection}{_OPT_OUT_REACH}"
        )


def pytest_unconfigure(config: pytest.Config) -> None:
    floor = config.stash.get(_FLOOR, None)
    if floor is None:
        return
    replace_environment(floor.outer_environ)
    shutil.rmtree(floor.scratch, ignore_errors=True)


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node) -> None:
    floor = node.config.stash[_FLOOR]
    node.workerinput[WORKER_INPUT_KEY] = {
        "name": floor.developer.name,
        "email": floor.developer.email,
    }
    node.workerinput[WORKER_SCRATCH_KEY] = {
        "name": floor.scratch_identity.name,
        "email": floor.scratch_identity.email,
    }
    node.workerinput[WORKER_LOCATIONS_KEY] = dict(floor.real_locations)


# -- Fixtures -------------------------------------------------------------------------------------


@pytest.fixture(scope="session")
def developer_identity(request: pytest.FixtureRequest) -> Identity:
    """The git name and email the developer's own configuration reports; empty when unset.

    Read once before the floor, kept in memory only.
    """
    return request.config.stash[_FLOOR].developer


@pytest.fixture(scope="session")
def host_tool_bin(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The read-only stand-ins for the host tools, one directory per worker."""
    return write_host_tool_bin(tmp_path_factory.getbasetemp(), request.config.stash[_FLOOR].uv)


@pytest.fixture(scope="module", autouse=True)
def opted_out_module_home(request: pytest.FixtureRequest) -> Iterator[None]:
    """Lifts the home redirect around a module that declares `uses_real_home`, so its
    module-scoped fixtures see the developer's home too; the environment is put back afterwards.

    The one validating read of the module's declarations comes first: a reason that says nothing
    errors the module's tests here, before the environment changes.
    """
    if HOME_OPT_OUT not in declared_opt_outs(request.node):
        yield
        return
    before = dict(os.environ)
    lift_home_redirect(request.config.stash[_FLOOR].real_locations)
    yield
    replace_environment(before)


@pytest.fixture(autouse=True)
def hermetic_environment(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory, host_tool_bin: Path
) -> Iterator[Path]:
    """A home, per-user locations, git configuration and refusing host tools of the test's own,
    over the floor; each opt-out marker lifts its one protection and is recorded for the summary.

    A marker without a real reason errors the test here, before the environment changes.
    """
    opted = declared_opt_outs(request.node)
    area = tmp_path_factory.mktemp("environment")
    floor = dict(os.environ)
    stash = request.config.stash[_FLOOR]
    os.environ.update(
        starting_environment(
            area,
            stash.scratch_identity,
            host_tool_bin,
            floor.get("PATH", ""),
            redirect=HOME_OPT_OUT not in opted,
            refuse=HOST_TOOL_OPT_OUT not in opted,
        )
    )
    if HOME_OPT_OUT in opted:
        lift_home_redirect(stash.real_locations)
    request.node.user_properties.extend(opted.items())
    yield area
    replace_environment(floor)


# -- The canary -----------------------------------------------------------------------------------

_CHILD_LOCATIONS = (
    "import json, os, sys; print(json.dumps({n: os.environ.get(n) for n in sys.argv[1:]}))"
)
_CANARY_TIMEOUT_SECONDS = 60


def _under(path: str | None, area: Path) -> bool:
    return bool(path) and Path(path).resolve().is_relative_to(area.resolve())


def _location_problems(where: str, values: Mapping[str, str | None], area: Path) -> list[str]:
    return [
        f"{where}: {name} is {values.get(name)!r}, not under the test's area {area}"
        for name in REDIRECTED_LOCATIONS
        if not _under(values.get(name), area)
    ]


def _run_child(command: list[str], cwd: Path) -> subprocess.CompletedProcess | OSError:
    """The finished child, inheriting `os.environ`; the `OSError` or timeout when it cannot run."""
    try:
        return subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, timeout=_CANARY_TIMEOUT_SECONDS
        )
    except (OSError, subprocess.TimeoutExpired) as problem:
        return problem if isinstance(problem, OSError) else OSError(str(problem))


def _child_location_problems(area: Path) -> list[str]:
    done = _run_child([sys.executable, "-c", _CHILD_LOCATIONS, *REDIRECTED_LOCATIONS], area)
    if isinstance(done, OSError) or done.returncode != 0:
        return [f"child process: could not read its locations ({done})"]
    return _location_problems("child process", json.loads(done.stdout), area)


def _git_problems(area: Path) -> list[str]:
    """Every configuration value git reports must come from a file under the test's area."""
    done = _run_child(["git", "config", "--list", "--show-origin"], area)
    if isinstance(done, OSError) or done.returncode != 0:
        return [f"git: could not list its configuration ({done})"]
    origins = {line.split("\t", 1)[0] for line in done.stdout.splitlines() if line}
    return [
        f"git: configuration read from {origin!r}, outside the test's area {area}"
        for origin in sorted(origins)
        if not (origin.startswith("file:") and _under(origin.removeprefix("file:"), area))
    ]


def _refusal_problems(area: Path, host_tool_bin: Path) -> list[str]:
    calls = [[tool] for tool in REFUSED_TOOLS]
    if (host_tool_bin / "uv").exists():
        calls.append(["uv", REFUSED_UV_SUBCOMMAND])
    problems = []
    for call in calls:
        done = _run_child(call, area)
        if isinstance(done, OSError) or done.returncode != REFUSAL_EXIT_CODE:
            problems.append(f"host tool: `{' '.join(call)}` did not refuse ({done})")
    return problems


def canary_problems(area: Path, host_tool_bin: Path) -> list[str]:
    """What is wrong with the environment of the calling test; empty means sound."""
    return [
        *_location_problems("test", {**os.environ, "HOME": str(Path.home())}, area),
        *_child_location_problems(area),
        *_git_problems(area),
        *_refusal_problems(area, host_tool_bin),
    ]


@pytest.fixture
def environment_canary(hermetic_environment: Path, host_tool_bin: Path) -> list[str]:
    """The problems with this test's environment: its home, per-user locations and git
    configuration in the test and in a child, and whether each refused host tool refuses."""
    return canary_problems(hermetic_environment, host_tool_bin)
