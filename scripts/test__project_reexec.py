"""Tests for `_project_reexec.py`: which checkout a `praxion-project` run is handed to, and that the
hand-off happens once. The decision is judged from values and plain directories; the loop test runs
the real command under two scratch checkouts.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import _project_reexec as reexec

TOOL = Path(__file__).resolve().parent / "praxion-project"
OWN_CHECKOUT = TOOL.parent.parent
TIMEOUT_SECONDS = 120


def _checkout(root: Path, plugin_name: str = "praxion") -> Path:
    manifest = root / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"name": plugin_name}) + "\n", encoding="utf-8")
    return root


def test_a_run_started_in_its_own_checkout_stays_in_place(tmp_path):
    checkout = _checkout(tmp_path / "praxion")

    assert reexec.reexec_target(checkout, checkout, {}) is None


def test_a_run_started_outside_any_repository_stays_in_place():
    assert reexec.reexec_target(None, OWN_CHECKOUT, {}) is None


def test_a_run_started_in_a_checkout_of_another_plugin_stays_in_place(tmp_path):
    other = _checkout(tmp_path / "other", plugin_name="not-praxion")

    assert reexec.reexec_target(other, OWN_CHECKOUT, {}) is None


def test_a_run_started_in_another_praxion_checkout_goes_to_that_checkouts_command(tmp_path):
    other = _checkout(tmp_path / "praxion-wt")

    assert reexec.reexec_target(other, OWN_CHECKOUT, {}) == other / "scripts" / "praxion-project"


def test_a_handed_off_run_stays_in_place_whichever_checkout_it_is_started_in(tmp_path):
    other = _checkout(tmp_path / "praxion-wt")

    assert reexec.reexec_target(other, OWN_CHECKOUT, {reexec.HANDED_OFF_MARKER: "1"}) is None


def _scratch_environment(tmp_path: Path) -> dict[str, str]:
    return {**os.environ, "HOME": str(tmp_path / "home")}


def test_a_handed_off_run_reaches_the_other_copy_once(tmp_path):
    other = _checkout(tmp_path / "praxion-wt")
    subprocess.run(["git", "init", "-q", str(other)], check=True, capture_output=True)
    entries = tmp_path / "entries.log"
    other_tool = other / "scripts" / "praxion-project"
    other_tool.parent.mkdir(parents=True, exist_ok=True)
    other_tool.write_text(f'#!/bin/sh\necho entered >> "{entries}"\nexec "{TOOL}" "$@"\n')
    other_tool.chmod(0o755)

    subprocess.run(
        [str(TOOL), "status"],
        cwd=other,
        env=_scratch_environment(tmp_path),
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
        check=False,
    )

    assert entries.read_text(encoding="utf-8").splitlines() == ["entered"]
