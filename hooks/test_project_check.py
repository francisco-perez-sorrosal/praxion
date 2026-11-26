"""Tests for `hooks/project_check.py`, the SessionStart check of where a project stands.

The standing is a pure function of the stamp's text and the plugin's contract version, so it
is tested over literal stamps; the command is run as the gate starts it (`python3 -S`, the
top-level as the argument) over directories built under `tmp_path`.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest
from project_check import STAMP_PATH, Standing, plugin_contract, standing_of, version_key

CHECK = Path(__file__).resolve().parent / "project_check.py"
PLUGIN_SCRIPT_IMPORT = "_contract_version"
LEGACY_FLOOR = (3, 9)


def stamp(contract: str, schema: int = 2) -> str:
    return json.dumps({"schema": schema, "contract": contract, "surfaces": {}})


@pytest.mark.parametrize(
    ("stamp_text", "current", "expected"),
    [
        (None, "0.70.0", Standing.BEHIND),
        (json.dumps({"version": "0.60.0"}), "0.70.0", Standing.BEHIND),
        (stamp("0.70.0"), "0.70.0", Standing.CURRENT),
        (stamp("0.69.0"), "0.70.0", Standing.BEHIND),
        (stamp("0.9.0"), "0.10.0", Standing.BEHIND),
        (stamp("0.10.0"), "0.9.0", Standing.CURRENT),
        (stamp("0.71.0"), "0.70.0", Standing.CURRENT),
        (stamp("0.70.0", schema=3), "0.70.0", Standing.CURRENT),
    ],
    ids=[
        "no-stamp",
        "version-1-stamp",
        "same-contract",
        "older-contract",
        "older-by-number-not-by-text",
        "newer-by-number-not-by-text",
        "newer-contract",
        "newer-schema",
    ],
)
def test_standing_follows_the_recorded_contract(stamp_text, current, expected) -> None:
    assert standing_of(stamp_text, current) is expected


@pytest.mark.parametrize(
    ("stamp_text", "reason"),
    [
        ("not json", "Expecting value"),
        ("[]", "JSON object"),
        (json.dumps({"schema": 2}), "dotted integers"),
        (json.dumps({"schema": 2, "contract": 70}), "dotted integers"),
        (json.dumps({"schema": 2, "contract": "latest"}), "dotted integers"),
    ],
    ids=["not-json", "not-an-object", "no-contract", "number-contract", "word-contract"],
)
def test_standing_refuses_a_stamp_it_cannot_read(stamp_text, reason) -> None:
    with pytest.raises(ValueError, match=reason):
        standing_of(stamp_text, "0.70.0")


def test_version_key_orders_numbers_not_text() -> None:
    assert version_key("0.9.0") < version_key("0.10.0")


def run_check(*arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-S", str(CHECK), *arguments],
        input='{"hook_event_name": "SessionStart", "source": "startup"}',
        capture_output=True,
        text=True,
        check=False,
    )


def project_with(root: Path, stamp_text) -> Path:
    (root / ".ai-state").mkdir(parents=True)
    if stamp_text is not None:
        (root / STAMP_PATH).write_text(stamp_text)
    return root


@pytest.mark.parametrize(
    "stamp_text",
    [lambda: stamp(plugin_contract()), lambda: stamp("0.0.1"), lambda: None, lambda: "{"],
    ids=["current", "behind", "no-stamp", "unreadable-stamp"],
)
def test_check_prints_nothing_on_every_path(tmp_path, stamp_text) -> None:
    root = project_with(tmp_path / "project", stamp_text())

    result = run_check(str(root))

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_check_prints_nothing_without_a_top_level() -> None:
    result = run_check()

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_check_runs_under_the_oldest_supported_python() -> None:
    ast.parse(CHECK.read_text(), feature_version=LEGACY_FLOOR)


def test_check_imports_nothing_of_praxion_but_the_contract_version() -> None:
    tree = ast.parse(CHECK.read_text())
    imported = {
        (node.module if isinstance(node, ast.ImportFrom) else alias.name).split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in (node.names if isinstance(node, ast.Import) else [None])
    }

    assert imported - set(sys.stdlib_module_names) == {PLUGIN_SCRIPT_IMPORT}
