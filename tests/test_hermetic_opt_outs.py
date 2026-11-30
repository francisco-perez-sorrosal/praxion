"""The two opt-out markers lift one protection each, for the marked test only, and the run says so.

The reason check is a plain function, tested directly. The rest runs probe modules in a pytest
subprocess that loads the plugin, from a developer shell built here: its home and its `brew` are
scratch ones, so nothing a probe does reaches the machine.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.support import hermetic

_RUN_TIMEOUT_SECONDS = 300
SYSTEM_PATH = "/usr/bin:/bin"
LEAKED_NAME = "CLAUDE_OPT_OUT_PROBE"
HOST_REASON = "it reaches the host brew through a stand-in of its own"
HOME_REASON = "it reads the home the installer resolves"
REFUSED = hermetic.REFUSAL_EXIT_CODE


@pytest.mark.parametrize(
    "text", ["", "   ", "\t\n", "TODO", "todo ", "n/a", "N/A", "TBD", "...", "…"]
)
def test_a_reason_that_says_nothing_is_rejected(text):
    with pytest.raises(ValueError, match="says nothing"):
        hermetic.validate_reason(text)


@pytest.mark.parametrize("value", [None, 3, ["why"]])
def test_a_reason_that_is_not_text_is_rejected(value):
    with pytest.raises(ValueError, match="text"):
        hermetic.validate_reason(value)


def test_a_real_reason_comes_back_stripped():
    assert hermetic.validate_reason("  it needs the real brew \n") == "it needs the real brew"


PROBE = f'''
import os
import subprocess

import pytest

DEVELOPER_HOME = os.environ["PROBE_DEVELOPER_HOME"]


def brew_exit():
    return subprocess.run(["brew"], capture_output=True, text=True).returncode


def assert_home_redirected():
    assert os.environ["HOME"] != DEVELOPER_HOME
    assert "GIT_CONFIG_GLOBAL" in os.environ


def assert_stand_ins_first():
    assert brew_exit() == {REFUSED}


def assert_scrubbed():
    assert "{LEAKED_NAME}" not in os.environ


@pytest.mark.uses_real_host_tools(reason={HOST_REASON!r})
def test_host_tools_opted_out():
    assert brew_exit() == 0
    assert_home_redirected()
    assert_scrubbed()


@pytest.mark.uses_real_home(reason={HOME_REASON!r})
def test_home_opted_out():
    assert os.environ["HOME"] == DEVELOPER_HOME
    assert "GIT_CONFIG_GLOBAL" not in os.environ
    assert_stand_ins_first()
    assert_scrubbed()


@pytest.mark.uses_real_host_tools(reason={HOST_REASON!r})
@pytest.mark.uses_real_home(reason={HOME_REASON!r})
def test_both_opted_out():
    assert brew_exit() == 0
    assert os.environ["HOME"] == DEVELOPER_HOME


def test_not_opted_out():
    assert_stand_ins_first()
    assert_home_redirected()
    assert_scrubbed()
'''


def _shell(tmp_path: Path) -> dict[str, str]:
    """A developer shell: a home and a logging `brew` of its own, and a name the scrub must drop."""
    home = tmp_path / "developer-home"
    host = tmp_path / "host"
    home.mkdir()
    host.mkdir()
    brew = host / "brew"
    brew.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    brew.chmod(0o755)
    return {
        **hermetic.scrubbed(os.environ),
        "HOME": str(home),
        "PATH": os.pathsep.join([str(host), SYSTEM_PATH]),
        "PROBE_DEVELOPER_HOME": str(home),
        LEAKED_NAME: "leaked",
        "PYTHONPATH": str(hermetic.REPO_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _run_probe(tmp_path: Path, source: str, *options: str) -> subprocess.CompletedProcess[str]:
    probe_dir = tmp_path / "probe"
    probe_dir.mkdir()
    (probe_dir / "test_probe.py").write_text(source, encoding="utf-8")
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(probe_dir),
            f"--rootdir={probe_dir}",
            "-p",
            "tests.support.hermetic",
            "-o",
            "addopts=",
            "--strict-markers",
            "-p",
            "no:cacheprovider",
            "-q",
            "-rA",
            "--tb=short",
            *options,
        ],
        cwd=hermetic.REPO_ROOT,
        env=_shell(tmp_path),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=_RUN_TIMEOUT_SECONDS,
    )


def _passed(done: subprocess.CompletedProcess[str], test: str) -> bool:
    return re.search(rf"^PASSED \S*test_probe\.py::{test}$", done.stdout, re.MULTILINE) is not None


def _summary_lines(done: subprocess.CompletedProcess[str]) -> list[str]:
    """The indented lines that follow the opted-out title."""
    lines = done.stdout.split(hermetic.OPT_OUT_SUMMARY_TITLE, 1)[1].splitlines()[1:]
    listed = []
    for line in lines:
        if not line.startswith("  "):
            break
        listed.append(line.strip())
    return listed


@pytest.fixture(scope="module", params=["serial", "two workers"])
def probe_run(request, tmp_path_factory):
    workers = ("-n", "0") if request.param == "serial" else ("-n", "2")
    return _run_probe(tmp_path_factory.mktemp("probe-run"), PROBE, *workers)


@pytest.mark.parametrize(
    "test",
    [
        "test_host_tools_opted_out",
        "test_home_opted_out",
        "test_both_opted_out",
        "test_not_opted_out",
    ],
)
def test_each_marker_lifts_only_its_own_protection_and_only_for_its_test(probe_run, test):
    assert _passed(probe_run, test), probe_run.stdout[-3000:] + probe_run.stderr[-1000:]


def test_the_markers_are_accepted_under_strict_markers(probe_run):
    assert probe_run.returncode == 0, probe_run.stdout[-3000:] + probe_run.stderr[-1000:]
    assert "PytestUnknownMarkWarning" not in probe_run.stdout


def test_the_summary_names_each_opted_out_test_with_its_protection_and_reason(probe_run):
    summary = "\n".join(_summary_lines(probe_run))

    assert "test_probe.py::test_host_tools_opted_out" in summary
    assert f"[host-tool refusal]  {HOST_REASON}" in summary
    assert "test_probe.py::test_home_opted_out" in summary
    assert f"[home and configuration redirect]  {HOME_REASON}" in summary
    assert "test_not_opted_out" not in summary


def test_a_test_with_both_markers_is_listed_for_each_protection(probe_run):
    both = [line for line in _summary_lines(probe_run) if "test_both_opted_out" in line]

    assert len(both) == len(hermetic.OPT_OUTS)


NO_REASON_PROBE = """
import pytest


@pytest.mark.uses_real_home
def test_without_a_reason():
    pass


@pytest.mark.uses_real_host_tools(reason="TODO")
def test_with_a_placeholder_reason():
    pass


@pytest.mark.uses_real_home(reason="   ")
def test_with_a_blank_reason():
    pass


def test_undeclared():
    pass
"""


def test_a_marker_without_a_real_reason_errors_the_test_at_setup(tmp_path):
    done = _run_probe(tmp_path, NO_REASON_PROBE, "-n", "0")

    assert done.returncode != 0
    assert re.search(r"^ERROR \S*test_probe\.py::test_without_a_reason", done.stdout, re.M)
    assert re.search(r"^ERROR \S*test_probe\.py::test_with_a_placeholder_reason", done.stdout, re.M)
    assert re.search(r"^ERROR \S*test_probe\.py::test_with_a_blank_reason", done.stdout, re.M)
    assert _passed(done, "test_undeclared")
    assert "says nothing about why" in done.stdout
    assert hermetic.OPT_OUT_SUMMARY_TITLE not in done.stdout


def test_a_run_without_an_opt_out_prints_no_summary(tmp_path):
    done = _run_probe(tmp_path, "def test_plain():\n    pass\n", "-n", "0")

    assert done.returncode == 0, done.stdout[-3000:]
    assert hermetic.OPT_OUT_SUMMARY_TITLE not in done.stdout
