"""The two opt-out markers lift one protection each, for the tests the declaration covers (on a
module, the home marker also covers its module-scoped fixtures), and the run says so.

The reason check is a plain function, tested directly. The rest runs probe modules in a pytest
subprocess that loads the plugin, from a developer shell built here: its home and its `brew` are
scratch ones, so nothing a probe does reaches the machine.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

from tests.support import hermetic

_RUN_TIMEOUT_SECONDS = 300
SYSTEM_PATH = "/usr/bin:/bin"
LEAKED_NAME = "CLAUDE_OPT_OUT_PROBE"
HOST_REASON = "it reaches the host brew through a stand-in of its own"
HOME_REASON = "it reads the home the installer resolves"
XDG_KINDS = ("config", "data", "state")
RECORD_NAME = "module-fixture-ran"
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
        **{f"XDG_{kind.upper()}_HOME": str(home / "xdg" / kind) for kind in XDG_KINDS},
        "PROBE_RECORD": str(tmp_path / RECORD_NAME),
        "PATH": os.pathsep.join([str(host), SYSTEM_PATH]),
        "PROBE_DEVELOPER_HOME": str(home),
        LEAKED_NAME: "leaked",
        "PYTHONPATH": str(hermetic.REPO_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _run_probe(
    tmp_path: Path, source: str | Mapping[str, str], *options: str
) -> subprocess.CompletedProcess[str]:
    """Run the probe: one module (`test_probe.py`) or each of `source`'s modules by file name."""
    modules = {"test_probe.py": source} if isinstance(source, str) else source
    probe_dir = tmp_path / "probe"
    probe_dir.mkdir()
    for file_name, text in modules.items():
        (probe_dir / file_name).write_text(text, encoding="utf-8")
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


def _passed(done: subprocess.CompletedProcess[str], test: str, module: str = "test_probe") -> bool:
    return re.search(rf"^PASSED \S*{module}\.py::{test}$", done.stdout, re.MULTILINE) is not None


def _errored(done: subprocess.CompletedProcess[str], test: str, module: str) -> bool:
    return re.search(rf"^ERROR \S*{module}\.py::{test}", done.stdout, re.MULTILINE) is not None


def _detail(done: subprocess.CompletedProcess[str]) -> str:
    return done.stdout[-3000:] + done.stderr[-1000:]


# One worker runs the whole collection in order, so a module after an opted-out one meets the same
# process; with two, xdist can hand it to a worker that never entered the opted-out module.
WORKER_COUNTS = {"serial": "0", "one worker": "1", "two workers": "2"}


def _workers(label: str) -> tuple[str, str]:
    return ("-n", WORKER_COUNTS[label])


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
    return _run_probe(tmp_path_factory.mktemp("probe-run"), PROBE, *_workers(request.param))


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


# -- A module's own declaration reaches its module-scoped fixtures --------------------------------

MODULE_PROBE_HEADER = """
import os
from pathlib import Path

import pytest

DEVELOPER_HOME = os.environ["PROBE_DEVELOPER_HOME"]
KINDS = ("config", "data", "state")
DEVELOPER = (DEVELOPER_HOME, tuple(os.path.join(DEVELOPER_HOME, "xdg", k) for k in KINDS), False)


def seen():
    locations = tuple(os.environ.get("XDG_" + kind.upper() + "_HOME") for kind in KINDS)
    return (os.environ["HOME"], locations, "GIT_CONFIG_GLOBAL" in os.environ)


def assert_floor(environment):
    home, locations, git_cut_off = environment
    assert home != DEVELOPER_HOME
    assert git_cut_off
    assert set(locations).isdisjoint(DEVELOPER[1])


@pytest.fixture(scope="module")
def seen_by_module_fixture():
    return seen()
"""
MODULE_REASON_LINE = f"REASON = {HOME_REASON!r}\n"

OPTED_OUT_MODULE = (
    MODULE_PROBE_HEADER
    + MODULE_REASON_LINE
    + """
pytestmark = pytest.mark.uses_real_home(reason=REASON)


def test_module_fixture_sees_the_developer_home(seen_by_module_fixture):
    assert seen_by_module_fixture == DEVELOPER


def test_a_test_in_the_module_sees_the_developer_home():
    assert seen() == DEVELOPER
"""
)

FUNCTION_OPT_OUT_MODULE = (
    MODULE_PROBE_HEADER
    + MODULE_REASON_LINE
    + """
@pytest.mark.uses_real_home(reason=REASON)
def test_function_opt_out_leaves_the_module_fixture_under_the_floor(seen_by_module_fixture):
    assert_floor(seen_by_module_fixture)
    assert seen() == DEVELOPER
"""
)

AFTER_MODULE = (
    MODULE_PROBE_HEADER
    + """
def test_module_fixture_after_an_opted_out_module_sees_the_floor(seen_by_module_fixture):
    assert_floor(seen_by_module_fixture)


def test_a_test_after_an_opted_out_module_sees_the_floor():
    assert_floor(seen())
"""
)

PLACEHOLDER_MODULE = (
    MODULE_PROBE_HEADER
    + """
pytestmark = pytest.mark.uses_real_home(reason="TODO")


@pytest.fixture(scope="module")
def records_that_it_ran():
    Path(os.environ["PROBE_RECORD"]).write_text("ran", encoding="utf-8")


def test_first_in_the_placeholder_module(records_that_it_ran):
    pass


def test_second_in_the_placeholder_module(records_that_it_ran):
    pass
"""
)

OPT_OUT_MODULES = {
    "test_1_module_opt_out.py": OPTED_OUT_MODULE,
    "test_2_function_opt_out.py": FUNCTION_OPT_OUT_MODULE,
    "test_3_after_opt_outs.py": AFTER_MODULE,
}
PLACEHOLDER_MODULES = {
    "test_1_placeholder_module.py": PLACEHOLDER_MODULE,
    "test_2_after_placeholder.py": AFTER_MODULE,
}


@pytest.fixture(scope="module", params=["serial", "one worker"])
def module_probe_run(request, tmp_path_factory):
    probe = tmp_path_factory.mktemp("module-probe-run")
    return _run_probe(probe, OPT_OUT_MODULES, *_workers(request.param))


@pytest.fixture(scope="module", params=["serial", "one worker"])
def placeholder_probe_run(request, tmp_path_factory):
    probe = tmp_path_factory.mktemp("placeholder-probe-run")
    return _run_probe(probe, PLACEHOLDER_MODULES, *_workers(request.param)), probe / RECORD_NAME


@pytest.mark.parametrize(
    "test",
    [
        "test_module_fixture_sees_the_developer_home",
        "test_a_test_in_the_module_sees_the_developer_home",
    ],
)
def test_a_module_opt_out_gives_its_module_fixtures_and_tests_the_developer_home(
    module_probe_run, test
):
    assert _passed(module_probe_run, test, "test_1_module_opt_out"), _detail(module_probe_run)


def test_a_function_level_opt_out_leaves_the_module_fixtures_under_the_floor(module_probe_run):
    test = "test_function_opt_out_leaves_the_module_fixture_under_the_floor"

    assert _passed(module_probe_run, test, "test_2_function_opt_out"), _detail(module_probe_run)


@pytest.mark.parametrize(
    "test",
    [
        "test_module_fixture_after_an_opted_out_module_sees_the_floor",
        "test_a_test_after_an_opted_out_module_sees_the_floor",
    ],
)
def test_the_module_after_an_opted_out_one_is_back_under_the_floor(module_probe_run, test):
    assert _passed(module_probe_run, test, "test_3_after_opt_outs"), _detail(module_probe_run)


@pytest.mark.parametrize(
    "test", ["test_first_in_the_placeholder_module", "test_second_in_the_placeholder_module"]
)
def test_a_module_opt_out_with_a_placeholder_reason_errors_the_module_at_setup(
    placeholder_probe_run, test
):
    done, _ = placeholder_probe_run

    assert _errored(done, test, "test_1_placeholder_module"), _detail(done)
    assert "says nothing about why" in done.stdout


def test_a_placeholder_module_opt_out_leaves_the_environment_and_its_fixtures_alone(
    placeholder_probe_run,
):
    done, record = placeholder_probe_run

    assert not record.exists(), "a module fixture ran although the opt-out was refused"
    # Only the next module's own fixture can see a leaked lift: each test's fixture rebuilds
    # the home, so a test-level check would pass over a leak.
    assert _passed(
        done,
        "test_module_fixture_after_an_opted_out_module_sees_the_floor",
        "test_2_after_placeholder",
    ), _detail(done)
