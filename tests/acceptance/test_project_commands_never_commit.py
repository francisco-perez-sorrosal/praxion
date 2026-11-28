"""Every `praxion-project` verb leaves its changes as plain working-tree changes, never staged or
committed, and runs under a stock Python 3.9 with nothing beyond its standard library."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


def test_a_setup_stages_nothing_and_creates_no_commit(sb, tmp_path):
    repo = lc.new_repository(sb, tmp_path / "proj-a")
    head = lc.git(sb, repo, "rev-parse", "HEAD")

    lc.apply(sb, repo)

    assert lc.git(sb, repo, "rev-parse", "HEAD") == head
    assert lc.git(sb, repo, "diff", "--cached", "--name-only") == ""
    assert lc.porcelain(sb, repo) != "", "the setup left no working-tree change to review"


def test_a_removal_stages_nothing_and_creates_no_commit(sb, tmp_path):
    repo = lc.new_repository(sb, tmp_path / "proj-a")
    lc.apply(sb, repo)
    lc.commit_all(sb, repo, "chore: set up Praxion")
    head = lc.git(sb, repo, "rev-parse", "HEAD")

    result = lc.remove(sb, repo)

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert lc.git(sb, repo, "rev-parse", "HEAD") == head
    assert lc.git(sb, repo, "diff", "--cached", "--name-only") == ""


def _stock_python_39() -> str | None:
    return shutil.which("python3.9")


@pytest.mark.skipif(
    _stock_python_39() is None,
    reason="no python3.9 on PATH; install one (e.g. `uv python install 3.9`) to check the floor",
)
def test_the_command_sets_up_and_reports_a_project_under_a_stock_python_39(sb, tmp_path):
    shims = tmp_path / "py39"
    shims.mkdir()
    for name in ("python3", "python"):
        shim = shims / name
        shim.write_text(f'#!/bin/sh\nexec "{_stock_python_39()}" -S "$@"\n')
        shim.chmod(0o755)
    py39 = sb.with_env(PATH=f"{shims}:{sb.env['PATH']}")
    repo = lc.new_repository(py39, tmp_path / "proj-a")
    lc.apply(py39, repo)

    result = lc.praxion_project(py39, repo, "status")

    assert result.exit_code == lc.EXIT_OK, str(result)
