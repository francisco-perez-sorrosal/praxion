"""The root pocket's canary: a test sees the environment the test plugin builds for it.

Run with `-p no:praxion_hermetic` it fails (the fixture is gone), which is how a pocket learns the
plugin is not registered.
"""

from __future__ import annotations

from pathlib import Path

from tests.support import hermetic


def test_the_environment_is_sound(environment_canary):
    assert environment_canary == []


def test_the_canary_names_a_home_outside_the_tests_area(
    hermetic_environment, host_tool_bin, monkeypatch, tmp_path_factory
):
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    monkeypatch.setenv("HOME", str(elsewhere))
    problems = hermetic.canary_problems(Path(hermetic_environment), host_tool_bin)
    assert any("HOME" in problem for problem in problems)
