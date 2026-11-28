"""Driver that sets up a new project the way onboarding does, in a sandbox.

Runs `praxion-project init <target>/<name>` through the project lifecycle driver: its own HOME,
no inherited `CLAUDE*`, `PRAXION_*` or `GIT_*` variable, stdin closed (so the default answers
apply) and a stand-in `claude` that no setup may need. The result is the new project directory.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from tests.acceptance.drivers import project_lifecycle as lc


def scaffold_new_project(sandbox: Path, name: str = "onboarded-app") -> Path:
    sb = lc.sandbox(sandbox)
    target = sandbox / "target"
    target.mkdir(parents=True, exist_ok=True)
    project = target / name
    result = lc.praxion_project(sb, target, "init", str(project))
    assert result.exit_code == lc.EXIT_OK, f"onboarding failed:\n{result}"
    assert project.is_dir(), f"onboarding did not create {project}:\n{result}"
    return project


def untracked_files(project: Path) -> list[str]:
    """Untracked, unignored files, relative to the project root."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    result = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=project,
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=True,
    )
    return [line[3:] for line in result.stdout.splitlines() if line.startswith("?? ")]
