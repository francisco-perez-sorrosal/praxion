"""The root pocket's canary: a test sees the environment the test plugin builds for it.

Run with `-p no:praxion_hermetic` it fails (the fixture is gone), which is how a pocket learns the
plugin is not registered.
"""

from __future__ import annotations

from pathlib import Path


def test_the_environment_is_sound(environment_canary):
    assert environment_canary == []


def test_the_canary_names_a_home_outside_the_tests_area(
    hermetic_environment, host_tool_bin, monkeypatch, tmp_path_factory, request
):
    # The plugin itself, not an import by name: a stray installed `tests` package would hide it.
    hermetic = request.config.pluginmanager.get_plugin("praxion_hermetic")
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    monkeypatch.setenv("HOME", str(elsewhere))
    problems = hermetic.canary_problems(Path(hermetic_environment), host_tool_bin)
    assert any("HOME" in problem for problem in problems)
