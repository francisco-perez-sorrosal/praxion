"""The root conftest loads the test environment by path, so a stray `tests` package cannot break it.

`tests/` in this checkout is a namespace package; an interpreter whose `site-packages` holds a
regular `tests` package resolves the name there instead. Each subprocess test below puts such a
package first on `PYTHONPATH`, the situation that made every root test fail at conftest import.
"""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CANARY_TEST = "tests/test_environment_canary.py::test_the_environment_is_sound"
PLUGIN_NAME = "praxion_hermetic"
RUN_TIMEOUT_SECONDS = 300


@pytest.fixture
def stray_tests_package(tmp_path: Path) -> Path:
    """A directory holding a regular `tests` package, as an installed distribution leaves one."""
    package = tmp_path / "stray" / "tests"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    return package.parent


def _pytest_run(stray: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        "-m",
        "pytest",
        CANARY_TEST,
        "-n",
        "0",
        "-q",
        "-p",
        "no:cacheprovider",
    ]
    return subprocess.run(
        [*command, *arguments],
        cwd=REPO_ROOT,
        env={**os.environ, "PYTHONPATH": str(stray)},
        capture_output=True,
        text=True,
        timeout=RUN_TIMEOUT_SECONDS,
    )


def test_a_root_test_runs_under_the_environment_despite_a_stray_tests_package(stray_tests_package):
    run = _pytest_run(stray_tests_package)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "1 passed" in run.stdout


def test_the_plugin_is_still_removed_by_its_name(stray_tests_package):
    run = _pytest_run(stray_tests_package, "-p", f"no:{PLUGIN_NAME}")
    output = run.stdout + run.stderr
    assert run.returncode != 0
    assert "environment_canary" in output
    assert "ModuleNotFoundError" not in output


def test_the_plugin_and_the_module_imported_by_name_are_one_module(request):
    plugin = request.config.pluginmanager.get_plugin(PLUGIN_NAME)
    try:
        by_name = importlib.import_module("tests.support.hermetic")
    except ModuleNotFoundError:
        pytest.skip("`tests.support` does not resolve in this interpreter: nothing to share")
    assert by_name is plugin
