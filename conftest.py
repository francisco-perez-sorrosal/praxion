"""Session isolation shared by every root test tree (tests, scripts, hooks, skills).

The test environment is one plugin, `tests/support/hermetic.py`, registered here as
`praxion_hermetic` so `-p no:praxion_hermetic` takes it away. Its `pytest_configure` scrubs the
session's own variables (the plugin root a Claude Code session exports, which for a clone install
is this checkout) before collection, in the controller and in every xdist worker, and gives every
test a home, per-user locations and git configuration of its own.
"""

from __future__ import annotations

import pytest

from tests.support import hermetic

PLUGIN_NAME = "praxion_hermetic"


def pytest_configure(config: pytest.Config) -> None:
    config.pluginmanager.register(hermetic, PLUGIN_NAME)
