"""Each `install.sh` target hands over to its own installer script and to no other.

The scenario runs a scratch copy of `install.sh` and its `lib/` under `tmp_path`, beside
stand-in installers that only record their name and arguments, with a scratch `HOME` and
recording stand-ins for `claude`, `brew`, `npm`, `launchctl` and `scc` first on `PATH`. Nothing
here touches a real home or checkout.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALLERS = ("install_claude.sh", "install_cursor.sh", "install_codex.sh")
TOOL_STAND_INS = ("claude", "brew", "npm", "launchctl", "scc")
CALLS_LOG = "calls.log"

# `--relink` delegates and does nothing else for the Claude and Cursor targets; the Codex target
# drops it with a warning, so its installer is called with no arguments.
TARGET_CALLS = [
    pytest.param("code", "install_claude.sh code --relink", id="code"),
    pytest.param("desktop", "install_claude.sh desktop --relink", id="desktop"),
    pytest.param("cursor", "install_cursor.sh --relink", id="cursor"),
    pytest.param("codex", "install_codex.sh", id="codex"),
]


def _stand_in(path: Path, body: str) -> None:
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


@pytest.fixture
def scratch(tmp_path: Path) -> Path:
    """A scratch copy of the entry point and its library, with recording installers beside it."""
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    shutil.copy2(REPO_ROOT / "install.sh", checkout / "install.sh")
    shutil.copytree(
        REPO_ROOT / "lib", checkout / "lib", ignore=shutil.ignore_patterns("__pycache__")
    )
    for installer in INSTALLERS:
        _stand_in(checkout / installer, f'echo "{installer} $*" >> "{tmp_path / CALLS_LOG}"')
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for tool in TOOL_STAND_INS:
        _stand_in(stubs / tool, "exit 1")
    (tmp_path / "home").mkdir()
    return tmp_path


def _scratch_env(scratch: Path) -> dict[str, str]:
    kept = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GIT_", "PRAXION_", "CLAUDE")) and key != "XDG_CONFIG_HOME"
    }
    home = scratch / "home"
    path = f"{scratch / 'stubs'}{os.pathsep}{kept['PATH']}"
    return {**kept, "HOME": str(home), "PATH": path}


@pytest.mark.parametrize(("target", "expected_call"), TARGET_CALLS)
def test_a_target_reaches_only_its_own_installer(
    scratch: Path, target: str, expected_call: str
) -> None:
    env = _scratch_env(scratch)
    assert Path(env["HOME"]).is_relative_to(scratch), "the run must get a scratch home"

    subprocess.run(
        ["bash", str(scratch / "checkout" / "install.sh"), target, "--relink"],
        env=env,
        cwd=scratch,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    calls = [line.strip() for line in (scratch / CALLS_LOG).read_text().splitlines()]
    assert calls == [expected_call]
