"""Driver for the journey in which an agent of a driven step runs a hook-writing verb live.

The step runs in a linked worktree of a scratch main checkout (built by the shared-state driver,
`tests/acceptance/drivers/shared_state.py`), so the git common directory the verb writes is the
fixture's, never this checkout's. The agent's live run is `praxion-project apply` from this
checkout, in the worktree, under the fixture's scratch home, with every host tool and `claude` a
stand-in that records its call and changes nothing.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from tests.acceptance.drivers import shared_state as ss

LIFECYCLE_TOOL = ss.REPO_ROOT / "scripts" / "praxion-project"
STAND_INS = ("brew", "npm", "launchctl", "pipx", "scc", "go", "claude")
_IDENTITY = {
    "GIT_AUTHOR_NAME": "Journey",
    "GIT_AUTHOR_EMAIL": "journey@example.invalid",
    "GIT_COMMITTER_NAME": "Journey",
    "GIT_COMMITTER_EMAIL": "journey@example.invalid",
}
# The lifecycle tool's own switches for side channels a scratch run must not reach.
_QUIET = {
    "PRAXION_DISABLE_EVENT_POSTING": "1",
    "PRAXION_DISABLE_AUTO_COMPLETE": "1",
    "PRAXION_DISABLE_SIDECAR_AUTOCOMMIT": "1",
}


def _stand_in_bin(watched: ss.Watched) -> Path:
    bin_dir = watched.home.parent / "journey-bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    log = watched.home.parent / "journey-host-calls.log"
    for name in STAND_INS:
        script = bin_dir / name
        script.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\nexit 1\n', encoding="utf-8")
        script.chmod(0o755)
    return bin_dir


def live_onboarding_in_the_worktree(watched: ss.Watched) -> None:
    """The agent runs `praxion-project apply` live in the pipeline's worktree."""
    env = {
        **watched.task.env,
        **_IDENTITY,
        **_QUIET,
        "PATH": f"{_stand_in_bin(watched)}{os.pathsep}{watched.task.env.get('PATH', '')}",
    }
    done = subprocess.run(
        [str(LIFECYCLE_TOOL), "apply"],
        cwd=watched.task.root,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=600,
    )
    if done.returncode != 0:
        raise AssertionError(f"the live onboarding run did not finish:\n{done.stdout}{done.stderr}")
