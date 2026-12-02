"""The test-environment plugin gives a test its own home, locations and git configuration.

The plugin is not registered yet, so each scenario runs a probe module in a pytest subprocess that
loads it with `-p tests.support.hermetic`. The subprocess starts from a developer's shell built
under a scratch area (its own home, git configuration and outer-session variables) and the probe
only records what it sees; the tests here read the records.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from tests.support import hermetic

DEVELOPER = hermetic.Identity("Developer Marker", "developer-marker@example.invalid")
HOME_MARKER = "global-config-marker"
OUTER_MARKER = "outer-session-marker"
LOCATION_NAMES = ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME")
OUTER_VALUES = {
    "CLAUDECODE": "1",
    "CLAUDE_PROJECT_DIR": OUTER_MARKER,
    "GIT_AUTHOR_NAME": OUTER_MARKER,
    "GIT_AUTHOR_EMAIL": f"{OUTER_MARKER}@example.invalid",
    "PRAXION_OUTER_SETTING": OUTER_MARKER,
    "ANTHROPIC_API_KEY": OUTER_MARKER,
    "GH_TOKEN": OUTER_MARKER,
}
# Pinned by the shell itself, so a probe can tell a kept value from a rebuilt one.
UV_NAMES = ("UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR")
_PINNED_BY_SHELL = ("RUSTUP_HOME", "CARGO_HOME", *UV_NAMES)
_RUN_TIMEOUT_SECONDS = 300
# Writes whose redirect is the home itself, so the plugin leaves them unset.
NOT_SET_BY_PLUGIN = (
    "PRAXION_DISABLE_AUTO_COMPLETE",
    "PRAXION_DISABLE_SIDECAR_AUTOCOMMIT",
    "PRAXION_SIDECAR_ROOT",
)

PROBE_HEADER = """\
import json, os, pathlib, subprocess, sys, tempfile
import pytest

RESULTS = pathlib.Path({results!r})
_CHILD = (
    "import json, os, pathlib, subprocess, tempfile\\n"
    "origins = subprocess.run(['git', 'config', '--list', '--show-origin'],"
    " cwd=tempfile.gettempdir(), capture_output=True, text=True).stdout\\n"
    "print(json.dumps({{'env': dict(os.environ), 'home': str(pathlib.Path.home()),"
    " 'origins': origins}}))\\n"
)


def record(name, value):
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / (name + ".json")).write_text(json.dumps(value))


def own_view():
    return {{
        "env": dict(os.environ),
        "home": str(pathlib.Path.home()),
        "tempdir": os.path.realpath(tempfile.gettempdir()),
    }}


def child_view(**kwargs):
    done = subprocess.run([sys.executable, "-c", _CHILD], capture_output=True, text=True, **kwargs)
    return json.loads(done.stdout)

"""

MAIN_PROBE = """
@pytest.fixture(scope="module")
def module_view():
    return own_view()


def test_records_the_module_scoped_view(module_view):
    record("module", module_view)


def test_records_locations():
    record("first", own_view())


def test_records_locations_again():
    record("second", own_view())


def test_records_git(tmp_path):
    origins = subprocess.run(
        ["git", "config", "--list", "--show-origin"], cwd=tmp_path, capture_output=True, text=True
    ).stdout
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], capture_output=True)
    commit = subprocess.run(
        ["git", "commit", "-q", "--allow-empty", "-m", "probe"],
        cwd=repo, capture_output=True, text=True,
    )
    author = subprocess.run(
        ["git", "log", "-1", "--format=%an <%ae>"], cwd=repo, capture_output=True, text=True
    ).stdout.strip()
    record("git", {"origins": origins, "exit": commit.returncode, "author": author})


def test_records_children():
    record("children", {
        "own": own_view(),
        "bare": child_view(),
        "copied": child_view(env=dict(os.environ)),
    })


def test_records_the_developer_identity(developer_identity):
    record("identity", {"name": developer_identity.name, "email": developer_identity.email})


def test_records_uv_locations():
    uv = {uv!r}
    asked = lambda *args: subprocess.run([uv, *args], capture_output=True, text=True).stdout.strip()
    record("uv", {"cache": asked("cache", "dir"), "pythons": asked("python", "dir")})
"""

UV_PIN_PROBE = """
def test_records_the_uv_a_test_reaches():
    try:
        output = subprocess.run(["uv", "--version"], capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        output = None
    record("uv-pin", {"pinned": os.environ.get("UV"), "output": output})
"""

TEARDOWN_PROBE = """
def test_a_plain_test():
    pass


def test_a_test_that_changes_its_environment():
    os.environ["PROBE_ADDED"] = "1"
    os.environ["HOME"] = "/nowhere"
"""

TEARDOWN_CONFTEST = """
import json, os, pathlib

def pytest_runtest_logfinish(nodeid, location):
    name = nodeid.rsplit("::", 1)[-1]
    (pathlib.Path({results!r}) / (name + ".json")).write_text(json.dumps(dict(os.environ)))
"""

WORKER_PROBE = """
def test_records_the_developer_identity_per_worker(developer_identity):
    worker = os.environ["PYTEST_XDIST_WORKER"]
    record("identity-" + worker, {"name": developer_identity.name, "email": developer_identity.email})
"""

SCRATCH_PROBE = """
def test_records_the_test_identity_per_worker():
    worker = os.environ["PYTEST_XDIST_WORKER"]
    email = subprocess.run(
        ["git", "config", "--get", "user.email"], capture_output=True, text=True
    ).stdout.strip()
    record("scratch-" + worker, email)
"""


# -- The developer's shell and the probe runs -----------------------------------------------------


@dataclass(frozen=True)
class Shell:
    env: dict[str, str]
    dev_home: Path
    dev_cache: Path


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def developer_shell(scratch: Path) -> Shell:
    """A shell whose home, git configuration, caches and outer-session values are `scratch`'s own."""
    dev_home = scratch / "dev-home"
    _write(
        dev_home / ".gitconfig",
        f"[user]\n\tname = {DEVELOPER.name}\n\temail = {DEVELOPER.email}\n"
        f"[probe]\n\torigin = {HOME_MARKER}\n",
    )
    inherited = {
        name: value
        for name, value in hermetic.scrubbed(os.environ).items()
        if not name.startswith(("XDG_", "PYTEST_")) and name not in _PINNED_BY_SHELL
    }
    env = {
        **inherited,
        "HOME": str(dev_home),
        "XDG_CONFIG_HOME": str(dev_home / ".config"),
        "XDG_DATA_HOME": str(scratch / "dev-data"),
        "XDG_STATE_HOME": str(dev_home / ".local" / "state"),
        "XDG_CACHE_HOME": str(scratch / "dev-cache"),
        "RUSTUP_HOME": str(scratch / "dev-rustup"),
        "CARGO_HOME": str(scratch / "dev-cargo"),
        "PYTHONDONTWRITEBYTECODE": "1",
        **OUTER_VALUES,
    }
    return Shell(env, dev_home, scratch / "dev-cache")


@dataclass(frozen=True)
class ProbeRun:
    exit_code: int
    output: str
    results: Path

    def result(self, name: str):
        path = self.results / f"{name}.json"
        assert path.exists(), (
            f"the probe recorded no {name!r} (exit {self.exit_code}):\n{self.output[-3000:]}"
        )
        return json.loads(path.read_text())


def run_probe(
    scratch: Path, body: str, shell: Shell, *options: str, conftest: str | None = None
) -> ProbeRun:
    """Run the probe `body` in a pytest subprocess that loads the plugin, started from `shell`."""
    results = scratch / "results"
    probe_dir = scratch / "probe"
    results.mkdir(parents=True, exist_ok=True)
    if conftest is not None:
        _write(probe_dir / "conftest.py", conftest.format(results=str(results)))
    probe = _write(probe_dir / "test_probe.py", PROBE_HEADER.format(results=str(results)) + body)
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(probe),
            "-p",
            "tests.support.hermetic",
            "-o",
            "addopts=",
            "-p",
            "no:cacheprovider",
            "-q",
            *options,
        ],
        cwd=hermetic.REPO_ROOT,
        env=shell.env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=_RUN_TIMEOUT_SECONDS,
    )
    return ProbeRun(done.returncode, done.stdout + done.stderr, results)


def is_inside(path: str | None, root: str | Path) -> bool:
    if not path:
        return False
    resolved, base = Path(os.path.realpath(path)), Path(os.path.realpath(root))
    return resolved == base or base in resolved.parents


def git_origin_files(origins: str) -> list[str]:
    """The configuration files `git config --list --show-origin` read from."""
    lines = (line.split("\t", 1)[0] for line in origins.splitlines())
    return [line.removeprefix("file:") for line in lines if line.startswith("file:")]


@pytest.fixture(scope="module")
def shell(tmp_path_factory) -> Shell:
    return developer_shell(tmp_path_factory.mktemp("developer"))


@pytest.fixture(scope="module")
def main_run(tmp_path_factory, shell) -> ProbeRun:
    uv = shutil.which("uv") or ""
    body = MAIN_PROBE.replace("{uv!r}", repr(uv))
    return run_probe(tmp_path_factory.mktemp("main"), body, shell)


def _area_of(view: dict) -> str:
    return str(Path(view["env"]["HOME"]).parent)


# -- A test's own home and configuration ----------------------------------------------------------


def test_the_four_locations_sit_under_the_tests_area(main_run, shell):
    view = main_run.result("first")

    area = _area_of(view)
    assert {n: is_inside(view["env"].get(n), area) for n in LOCATION_NAMES} == dict.fromkeys(
        LOCATION_NAMES, True
    )
    assert is_inside(area, view["tempdir"])
    assert not is_inside(area, shell.dev_home)


def test_two_tests_never_share_a_home(main_run):
    first, second = main_run.result("first"), main_run.result("second")

    assert first["env"]["HOME"] != second["env"]["HOME"]
    assert not is_inside(first["env"]["HOME"], _area_of(second))


def test_the_home_lookup_agrees_with_the_home_variable(main_run):
    view = main_run.result("first")

    assert view["home"] == view["env"]["HOME"]


def test_git_reads_none_of_the_developers_configuration(main_run):
    seen = main_run.result("git")

    outside = [
        f
        for f in git_origin_files(seen["origins"])
        if not is_inside(f, main_run.result("first")["tempdir"])
    ]
    assert outside == []
    assert HOME_MARKER not in seen["origins"]


def test_a_commit_succeeds_under_a_test_identity(main_run):
    seen = main_run.result("git")

    assert seen["exit"] == 0
    assert DEVELOPER.name not in seen["author"]
    assert seen["author"].endswith("@example.invalid>")


def test_only_event_posting_is_disabled_and_no_sidecar_root_is_set(main_run):
    env = main_run.result("first")["env"]

    assert hermetic.DISABLED_SIDE_EFFECTS == ("PRAXION_DISABLE_EVENT_POSTING",)
    assert env["PRAXION_DISABLE_EVENT_POSTING"] == "1"
    assert {n: env.get(n) for n in NOT_SET_BY_PLUGIN} == dict.fromkeys(NOT_SET_BY_PLUGIN)


# -- No outer session variable reaches a test; the keep-list does -------------------------------


def test_no_outer_session_value_reaches_a_test(main_run):
    env = main_run.result("first")["env"]

    leaked = {n: v for n, v in OUTER_VALUES.items() if env.get(n) == v}
    assert leaked == {}


def test_the_keep_list_survives(main_run, shell):
    env = main_run.result("first")["env"]

    kept = ("XDG_CACHE_HOME", "RUSTUP_HOME", "CARGO_HOME")
    assert {n: env.get(n) for n in kept} == {n: shell.env[n] for n in kept}


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed on this machine")
def test_uv_keeps_the_developers_cache_and_interpreters(main_run, shell):
    asked = lambda *args: subprocess.run(  # noqa: E731
        [shutil.which("uv"), *args], env=shell.env, capture_output=True, text=True
    ).stdout.strip()

    seen = main_run.result("uv")

    assert seen == {"cache": asked("cache", "dir"), "pythons": asked("python", "dir")}


def test_a_module_scoped_fixture_sees_a_home_inside_the_process_scratch(main_run, shell):
    view = main_run.result("module")

    home = Path(view["env"]["HOME"])
    assert home.parent.name.startswith(hermetic.FLOOR_PREFIX)
    assert not is_inside(home, shell.dev_home)


# -- A child process sees the test's environment --------------------------------------------------


@pytest.mark.parametrize("child", ["bare", "copied"])
def test_a_child_sees_the_values_the_test_sees(main_run, child):
    seen = main_run.result("children")

    names = (*LOCATION_NAMES, "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")
    assert {n: seen[child]["env"].get(n) for n in names} == {
        n: seen["own"]["env"].get(n) for n in names
    }
    assert seen[child]["home"] == seen["own"]["home"]
    assert HOME_MARKER not in seen[child]["origins"]


# -- The developer's identity, read once, never written -------------------------------------------


def test_the_developer_identity_is_what_git_reported_before_the_floor(main_run, shell):
    reported = subprocess.run(
        ["git", "config", "--get", "user.email"],
        cwd=shell.dev_home,
        env=shell.env,
        capture_output=True,
        text=True,
    ).stdout.strip()

    seen = main_run.result("identity")

    assert seen == {"name": DEVELOPER.name, "email": reported}


def test_the_developer_identity_reaches_every_xdist_worker(tmp_path, shell):
    run = run_probe(tmp_path, WORKER_PROBE, shell, "-n", "2", "--dist", "each")

    assert run.result("identity-gw0") == run.result("identity-gw1")
    assert run.result("identity-gw0")["email"] == DEVELOPER.email


def test_the_test_identity_token_is_one_across_xdist_workers(tmp_path, shell):
    run = run_probe(tmp_path, SCRATCH_PROBE, shell, "-n", "2", "--dist", "each")

    assert run.result("scratch-gw0") == run.result("scratch-gw1")
    assert run.result("scratch-gw0").endswith("@example.invalid")


# -- Teardown ---------------------------------------------------------------------------------------


def test_teardown_puts_the_environment_back_exactly(tmp_path, shell):
    run = run_probe(tmp_path, TEARDOWN_PROBE, shell, conftest=TEARDOWN_CONFTEST)

    before = run.result("test_a_plain_test")
    after = run.result("test_a_test_that_changes_its_environment")
    assert after == before
    assert "PROBE_ADDED" not in after


# -- The keep-list and the builders, in process ---------------------------------------------------


def test_every_keep_list_entry_carries_a_reason():
    assert [k.name for k in hermetic.KEEP_LIST if not k.reason.strip()] == []


def test_a_kept_value_the_environment_sets_wins_over_uv_and_the_default(tmp_path):
    (tmp_path / ".cache").mkdir()

    values = hermetic.kept_values(
        {"XDG_CACHE_HOME": "/set", "UV_CACHE_DIR": "/set-uv"}, tmp_path, {"UV_CACHE_DIR": "/asked"}
    )

    assert (values["XDG_CACHE_HOME"], values["UV_CACHE_DIR"]) == ("/set", "/set-uv")


def test_an_unset_kept_value_takes_uvs_report_then_an_existing_home_default(tmp_path):
    (tmp_path / ".rustup").mkdir()

    values = hermetic.kept_values({}, tmp_path, {"UV_PYTHON_INSTALL_DIR": "/asked"})

    assert values == {"UV_PYTHON_INSTALL_DIR": "/asked", "RUSTUP_HOME": str(tmp_path / ".rustup")}


def test_a_scratch_identity_lives_under_the_invalid_domain_with_a_fresh_token():
    first, second = hermetic.scratch_identity(), hermetic.scratch_identity()

    assert first.email.endswith("@example.invalid")
    assert first != second


# -- The run's real uv, pinned as UV --------------------------------------------------------------


def _uv_stand_in(directory: Path, name: str) -> Path:
    """An executable `uv` that logs each call beside itself and prints `name`."""
    log = directory / "calls.log"
    stand_in = _write(directory / "uv", f'#!/bin/sh\necho "$*" >> {log}\necho {name}\n')
    stand_in.chmod(0o755)
    return stand_in


def _uv_pin_run(scratch: Path, shell: Shell, search_path: list[Path], uv: Path | None) -> ProbeRun:
    """The pin probe, run from `shell` without its own `UV` and with only `search_path` to search;
    `uv` is the `UV` the run starts with, when there is one."""
    env = {name: value for name, value in shell.env.items() if name != "UV"}
    env["PATH"] = os.pathsep.join(map(str, search_path))
    if uv is not None:
        env["UV"] = str(uv)
    return run_probe(scratch, UV_PIN_PROBE, replace(shell, env=env))


def test_a_test_sees_the_first_uv_on_the_starting_search_path_as_uv(tmp_path, shell):
    first = _uv_stand_in(tmp_path / "first", "first-uv")
    second = _uv_stand_in(tmp_path / "second", "second-uv")

    seen = _uv_pin_run(tmp_path, shell, [first.parent, second.parent], None).result("uv-pin")

    assert seen == {"pinned": str(first), "output": "first-uv"}


def test_a_uv_the_run_starts_with_wins_over_an_earlier_uv_on_the_search_path(tmp_path, shell):
    decoy = _uv_stand_in(tmp_path / "decoy", "decoy-uv")
    real = _uv_stand_in(tmp_path / "real", "real-uv")

    seen = _uv_pin_run(tmp_path, shell, [decoy.parent], real).result("uv-pin")

    assert seen == {"pinned": str(real), "output": "real-uv"}
    assert not (decoy.parent / "calls.log").exists()


def test_a_uv_that_names_no_executable_is_not_passed_on(tmp_path, shell):
    on_path = _uv_stand_in(tmp_path / "on-path", "path-uv")

    seen = _uv_pin_run(tmp_path, shell, [on_path.parent], tmp_path / "gone" / "uv").result("uv-pin")

    assert seen == {"pinned": str(on_path), "output": "path-uv"}


def test_a_uv_that_names_a_directory_is_not_passed_on(tmp_path, shell):
    on_path = _uv_stand_in(tmp_path / "on-path", "path-uv")
    directory = tmp_path / "a-directory"
    directory.mkdir()

    seen = _uv_pin_run(tmp_path, shell, [on_path.parent], directory).result("uv-pin")

    assert seen == {"pinned": str(on_path), "output": "path-uv"}


def test_a_test_carries_no_uv_when_the_run_has_none(tmp_path, shell):
    empty = tmp_path / "empty"
    empty.mkdir()

    seen = _uv_pin_run(tmp_path, shell, [empty], None).result("uv-pin")

    assert seen == {"pinned": None, "output": None}
