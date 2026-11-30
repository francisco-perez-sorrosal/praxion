"""This pocket's canary: a test sees the environment the shared test plugin builds for it.

Run with `-p no:praxion_hermetic` it fails (the fixture is gone), which is how a pocket learns the
plugin is not registered.
"""

from __future__ import annotations


def test_the_environment_is_sound(environment_canary):
    assert environment_canary == []
