"""Praxion's own checkout is the plugin source under the contract it ships: status reports its
committed surfaces current, continuous integration checks them on every push, and inside a
Praxion checkout both `praxion-project` and `praxion-claude-dev` use that checkout's code."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from tests.acceptance.drivers import project_lifecycle as lc

LAUNCHER = lc.REPO_ROOT / "scripts" / "praxion-claude-dev"
WORKFLOWS = lc.REPO_ROOT / ".github" / "workflows"


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


def test_status_on_praxions_own_checkout_reports_every_committed_surface_current(sb):
    result = lc.status(sb, lc.REPO_ROOT, "--committed-only")

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert result.report["project"]["kind"] == "plugin-source", str(result)


def _push_workflow_steps() -> list[str]:
    commands = []
    for workflow in sorted(WORKFLOWS.glob("*.y*ml")):
        document = yaml.safe_load(workflow.read_text()) or {}
        triggers = document.get("on", document.get(True, {}))
        if "push" not in (triggers if isinstance(triggers, (dict, list)) else [triggers]):
            continue
        for job in (document.get("jobs") or {}).values():
            commands += [str(step.get("run", "")) for step in job.get("steps", [])]
    return commands


def test_continuous_integration_checks_praxions_committed_surfaces_on_every_push():
    checks = [c for c in _push_workflow_steps() if "praxion-project" in c and "status" in c]

    assert any("--committed-only" in c for c in checks), f"push-triggered status runs: {checks}"


def _fake_checkout(root: Path, sb: lc.Sandbox) -> Path:
    """A directory that identifies as a Praxion checkout, with its own `praxion-project`."""
    lc.write(root, ".claude-plugin/plugin.json", json.dumps({"name": "praxion"}) + "\n")
    tool = lc.write(
        root, "scripts/praxion-project", '#!/bin/sh\necho "this checkout\'s tool: $*"\n'
    )
    tool.chmod(0o755)
    lc.git(sb, root.parent, "init", "-q", str(root))
    return root


def test_inside_another_praxion_checkout_the_command_runs_that_checkouts_code(sb, tmp_path):
    checkout = _fake_checkout(tmp_path / "praxion-wt", sb)

    result = lc.praxion_project(sb, checkout, "status")

    assert "this checkout's tool: status" in result.stdout, str(result)


def _launch(sb: lc.Sandbox, cwd: Path) -> tuple[str, str]:
    """Start the launcher with a recording `claude`; return claude's argv and the launcher's stderr."""
    assert LAUNCHER.exists(), f"the dev launcher is not shipped at {LAUNCHER}"
    proc = subprocess.run(
        [str(LAUNCHER)],
        cwd=cwd,
        env=sb.env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return " ".join(lc.claude_calls(sb)), proc.stderr


def _spellings(path: Path) -> tuple[str, ...]:
    return (str(path), str(path.resolve()))


def test_the_dev_launcher_started_in_a_praxion_worktree_subdirectory_loads_that_worktree(
    sb, tmp_path
):
    checkout = _fake_checkout(tmp_path / "praxion-wt", sb)
    (checkout / "src" / "deep").mkdir(parents=True)

    argv, stderr = _launch(sb, checkout / "src" / "deep")

    assert any(spelling in argv for spelling in _spellings(checkout)), f"claude argv: {argv}"
    assert any(spelling in stderr for spelling in _spellings(checkout)), f"stderr: {stderr}"


def test_the_dev_launcher_started_elsewhere_loads_the_checkout_it_was_installed_from(sb, tmp_path):
    elsewhere = tmp_path / "somewhere"
    elsewhere.mkdir()

    argv, _ = _launch(sb, elsewhere)

    assert any(spelling in argv for spelling in _spellings(lc.REPO_ROOT)), f"claude argv: {argv}"
