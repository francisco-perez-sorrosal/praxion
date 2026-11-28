"""Running `praxion-project` in-process over a scratch repository.

A test that drives the tool builds its repository under `tmp_path`, hands `run` that repository as
the working directory and the machine's own home and git configuration stay unread: the
`isolated_machine` fixture stands them in under `tmp_path` too. Import the fixture into the test
module; it is autouse, so the import alone applies it.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from _project_cli import main  # noqa: E402

TOOL = REPO_ROOT / "scripts" / "praxion-project"


@pytest.fixture(autouse=True)
def isolated_machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No home directory or git configuration of the machine is read."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def run(repo: Path, *argv: str) -> tuple[int, str, str]:
    """The tool's exit status, standard output and standard error for `argv` run inside `repo`."""
    out, err = io.StringIO(), io.StringIO()
    status = main(
        argv, tool_path=TOOL, cwd=repo, environ={"HOME": os.environ["HOME"]}, stdout=out, stderr=err
    )
    return status, out.getvalue(), err.getvalue()
