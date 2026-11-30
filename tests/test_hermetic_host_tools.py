"""The host-tool stand-ins refuse by name, for a test and its children, and leave the host alone.

The stand-ins are real `sh` scripts, so most scenarios run them directly under a search path built
here. One scenario runs a probe in a pytest subprocess that loads the plugin, to show the fixture
puts the directory first.
"""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tests.support import hermetic

SYSTEM_PATH = "/usr/bin:/bin"
REFUSING_COMMANDS = (
    *((tool,) for tool in hermetic.REFUSED_TOOLS),
    ("uv", hermetic.REFUSED_UV_SUBCOMMAND),
)
_RUN_TIMEOUT_SECONDS = 300


def _logging_tool(directory: Path, name: str) -> Path:
    """A stand-in for the host's `name` that records every call in `<directory>/host.log`."""
    log = directory / "host.log"
    script = directory / name
    script.write_text(f'#!/bin/sh\necho "{name} $*" >> {log}\n', encoding="utf-8")
    script.chmod(0o755)
    return script


def _run(argv: list[str], path: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv,
        env={"PATH": path},
        capture_output=True,
        text=True,
        timeout=_RUN_TIMEOUT_SECONDS,
    )


@pytest.fixture
def host(tmp_path: Path) -> Path:
    """A directory standing for the host's own tools, each logging its calls."""
    directory = tmp_path / "host"
    directory.mkdir()
    for tool in (*hermetic.REFUSED_TOOLS, "uv"):
        _logging_tool(directory, tool)
    return directory


@pytest.fixture
def stand_ins(tmp_path: Path, host: Path) -> Path:
    return hermetic.write_host_tool_bin(tmp_path / "base", str(host / "uv"))


def _path(*directories: Path) -> str:
    return os.pathsep.join([*map(str, directories), SYSTEM_PATH])


def _host_log(host: Path) -> str:
    log = host / "host.log"
    return log.read_text() if log.exists() else ""


@pytest.mark.parametrize("command", REFUSING_COMMANDS, ids=" ".join)
def test_a_host_tool_refuses_by_name_and_leaves_the_host_alone(stand_ins, host, command):
    done = _run([*command], _path(stand_ins, host))

    assert done.returncode == hermetic.REFUSAL_EXIT_CODE
    assert " ".join(command) in done.stderr
    assert "refused by the test environment" in done.stderr
    assert hermetic.HOST_TOOL_OPT_OUT in done.stderr
    assert _host_log(host) == ""


def test_another_uv_subcommand_reaches_the_real_uv(stand_ins, host):
    done = _run(["uv", "cache", "dir"], _path(stand_ins))

    assert done.returncode == 0
    assert _host_log(host).strip() == "uv cache dir"


def test_the_real_uv_is_found_by_path_not_by_search(stand_ins, host):
    done = _run(["uv", "tool"], _path(stand_ins, host))

    assert done.returncode != 0
    assert _host_log(host) == ""


def test_a_stand_in_the_test_puts_first_wins(stand_ins, host, tmp_path):
    own = tmp_path / "own"
    own.mkdir()
    _logging_tool(own, "brew")

    done = _run(["brew", "list"], _path(own, stand_ins, host))

    assert done.returncode == 0
    assert (own / "host.log").read_text().strip() == "brew list"


def test_a_child_of_the_test_refuses_too(stand_ins, host):
    code = "import subprocess; raise SystemExit(subprocess.run(['npm', 'install']).returncode)"

    done = _run([sys.executable, "-c", code], _path(stand_ins, host))

    assert done.returncode == hermetic.REFUSAL_EXIT_CODE
    assert "npm" in done.stderr
    assert _host_log(host) == ""


def test_the_directory_and_its_scripts_are_read_only(stand_ins):
    paths = (stand_ins, *stand_ins.iterdir())

    writable = [
        str(p) for p in paths if p.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
    ]

    assert writable == []


def test_without_a_uv_no_uv_stand_in_is_written(tmp_path):
    directory = hermetic.write_host_tool_bin(tmp_path, None)

    assert sorted(p.name for p in directory.iterdir()) == sorted(hermetic.REFUSED_TOOLS)


def test_the_refusal_and_the_redirect_lift_separately(tmp_path, stand_ins):
    identity = hermetic.Identity("Scratch", "scratch@example.invalid")

    def environ(**lifted: bool):
        return hermetic.starting_environment(
            tmp_path / "area", identity, stand_ins, "/base", **lifted
        )

    assert environ()["PATH"] == f"{stand_ins}{os.pathsep}/base"
    assert "HOME" in environ()
    assert "PATH" not in environ(refuse=False)
    assert "HOME" in environ(refuse=False)
    assert environ(redirect=False) == {"PATH": f"{stand_ins}{os.pathsep}/base"}


PROBE = """
import subprocess

def test_brew_refuses_for_the_test_and_its_child():
    own = subprocess.run(["brew"], capture_output=True, text=True)
    child = subprocess.run(
        ["python3", "-c", "import subprocess; print(subprocess.run(['launchctl']).returncode)"],
        capture_output=True, text=True,
    )
    assert own.returncode == {code} and "brew" in own.stderr
    assert child.stdout.strip() == "{code}"
"""


def test_the_fixture_puts_the_stand_ins_first_for_a_test(tmp_path):
    probe = tmp_path / "test_probe.py"
    probe.write_text(PROBE.format(code=hermetic.REFUSAL_EXIT_CODE), encoding="utf-8")
    shell = {
        **hermetic.scrubbed(os.environ),
        "HOME": str(tmp_path / "home"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }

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
            "--tb=short",
        ],
        cwd=hermetic.REPO_ROOT,
        env=shell,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=_RUN_TIMEOUT_SECONDS,
    )

    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-1000:]
