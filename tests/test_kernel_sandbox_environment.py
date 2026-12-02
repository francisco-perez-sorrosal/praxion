"""The environment a kernel-sandbox process gets: what it inherits, what it drops, what it sets.

`isolated_env` builds the environment of every process the kernel acceptance scenarios run. It
inherits the machine's environment minus what would let a gated process speak for the developer's
assistant session or reach their git configuration, then pins the home, the search path and the
git and opt-out variables to the sandbox. Each case plants one probe name in `os.environ` and
asserts only on that name, never on the machine's whole environment, so the pin holds on any host.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.acceptance.drivers.kernel_sandbox import isolated_env

DROPPED = (
    "CLAUDE_PROBE",
    "CLAUDECODE",
    "PRAXION_PROBE",
    "GIT_DIR",
    "GIT_PROBE",
    "ANTHROPIC_API_KEY",
    "XDG_CONFIG_HOME",
)
KEPT = (
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "XDG_CACHE_HOME",
    "XDG_DATA_HOME",
    "XDG_STATE_HOME",
    "NOT_GIT_DIR",
    "MY_CLAUDE",
    "MY_PRAXION_PROBE",
    "UNRELATED_PROBE",
)
SET_BY_THE_DRIVER = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_TERMINAL_PROMPT": "0",
    "PRAXION_DISABLE_EVENT_POSTING": "1",
    "PRAXION_DISABLE_AUTO_COMPLETE": "1",
    "PRAXION_DISABLE_SIDECAR_AUTOCOMMIT": "1",
}
PROBE_VALUE = "the-machines-value"


@pytest.mark.parametrize("name", DROPPED)
def test_a_name_that_could_speak_for_the_session_is_not_inherited(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv(name, PROBE_VALUE)

    env = isolated_env(tmp_path)

    assert name not in env, f"{name} reached the sandboxed process with {env.get(name)!r}"


@pytest.mark.parametrize("name", KEPT)
def test_a_name_the_sandbox_needs_or_does_not_scrub_is_inherited(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv(name, PROBE_VALUE)

    env = isolated_env(tmp_path)

    assert env.get(name) == PROBE_VALUE, f"{name} was not inherited: {env.get(name)!r}"


@pytest.mark.parametrize(("name", "value"), SET_BY_THE_DRIVER.items())
def test_the_driver_sets_its_own_variables_over_the_machines(
    name: str, value: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv(name, "the-machines-setting")

    env = isolated_env(tmp_path)

    assert env[name] == value


def test_the_home_and_git_global_config_live_under_the_scratch_directory(tmp_path: Path):
    env = isolated_env(tmp_path)

    assert env["HOME"] == str(tmp_path / "home")
    assert env["GIT_CONFIG_GLOBAL"] == str(tmp_path / "home" / ".gitconfig")


def test_the_search_path_starts_with_the_shim_directory_then_the_inherited_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("PATH", "/an/inherited/dir")

    env = isolated_env(tmp_path)

    assert env["PATH"] == f"{tmp_path / 'bin'}{os.pathsep}/an/inherited/dir"


def test_a_keyword_override_wins_over_what_the_driver_sets(tmp_path: Path):
    env = isolated_env(tmp_path, HOME="/elsewhere", PRAXION_DISABLE_EVENT_POSTING="0")

    assert (env["HOME"], env["PRAXION_DISABLE_EVENT_POSTING"]) == ("/elsewhere", "0")
