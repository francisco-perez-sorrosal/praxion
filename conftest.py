"""Session isolation shared by every root test tree (tests, scripts, hooks, skills).

The test environment is one plugin, `tests/support/hermetic.py`, registered here as
`praxion_hermetic` so `-p no:praxion_hermetic` takes it away. Its `pytest_configure` scrubs the
session's own variables (the plugin root a Claude Code session exports, which for a clone install
is this checkout) before collection, in the controller and in every xdist worker, and gives every
test a home, per-user locations and git configuration of its own.

The plugin is loaded by path, not imported by name: `tests/` here is a namespace package, so an
interpreter whose `site-packages` holds a regular `tests` package would win the name and break
every root test at conftest import.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

PLUGIN_NAME = "praxion_hermetic"
HERMETIC_MODULE = "_praxion_hermetic_plugin"
BY_NAME_MODULE = "tests.support.hermetic"
SUPPORT_DIR = Path(__file__).resolve().parent / "tests" / "support"
HERMETIC_PATH = SUPPORT_DIR / "hermetic.py"


def _importable_from_this_checkout(name: str) -> bool:
    """Whether ``name`` resolves to this checkout's directory, not a stray package of that name."""
    try:
        spec = importlib.util.find_spec(name)
    except ModuleNotFoundError:
        return False
    locations = list(spec.submodule_search_locations or ()) if spec else []
    return any(Path(location).resolve() == SUPPORT_DIR for location in locations)


def _load_hermetic():
    """The test environment: one module, one state, loaded once per process.

    Where ``tests.support.hermetic`` resolves into this checkout, the same module object is made
    reachable under that name too, so a test importing it by name and the plugin share one
    per-run token, developer identity and worker hand-off rather than two copies.
    """
    if HERMETIC_MODULE in sys.modules:
        return sys.modules[HERMETIC_MODULE]
    spec = importlib.util.spec_from_file_location(HERMETIC_MODULE, HERMETIC_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[HERMETIC_MODULE] = module
    spec.loader.exec_module(module)
    if _importable_from_this_checkout("tests.support"):
        sys.modules[BY_NAME_MODULE] = module
    return module


def pytest_configure(config: pytest.Config) -> None:
    config.pluginmanager.register(_load_hermetic(), PLUGIN_NAME)
