"""`praxion-project` registers the project it sets up. Run in-process over throwaway repositories
built under `tmp_path`, each with a home of its own; the registry's own behavior is tested in
`test__project_registry.py`, which reads nothing of the checkout and so can be mutated.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest
from _project_cli import main
from _project_registry import registry_file

TOOL = Path(__file__).resolve().parent / "praxion-project"


def _roots(registry: Path) -> list[str]:
    return [entry["root"] for entry in json.loads(registry.read_text())["projects"]]


def _run(home: Path, cwd: Path, *argv: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(
        argv, tool_path=TOOL, cwd=cwd, environ={"HOME": str(home)}, stdout=out, stderr=err
    )
    return status, err.getvalue()


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    path = tmp_path / "my-app"
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


def test_apply_registers_the_project_in_the_registry_of_the_home_it_runs_under(
    repository, tmp_path
):
    home = tmp_path / "home"

    _run(home, repository, "apply", "--profile", "minimal")

    assert _roots(registry_file(home)) == [str(repository.resolve())]


def test_a_subdirectory_of_the_project_registers_the_project_root(repository, tmp_path):
    home, inside = tmp_path / "home", repository / "src"
    inside.mkdir()

    _run(home, inside, "apply", "--profile", "minimal")

    assert _roots(registry_file(home)) == [str(repository.resolve())]


def test_a_preview_registers_nothing(repository, tmp_path):
    home = tmp_path / "home"

    _run(home, repository, "apply", "--dry-run")

    assert not registry_file(home).exists()


def test_a_registry_that_cannot_be_read_is_a_warning_and_the_setup_still_completes(
    repository, tmp_path
):
    home = tmp_path / "home"
    registry = registry_file(home)
    registry.parent.mkdir(parents=True)
    registry.write_text("{ not json")

    status, stderr = _run(home, repository, "apply", "--profile", "minimal")

    assert status == 0
    assert "projects.json" in stderr
    assert registry.read_text() == "{ not json"
    assert (repository / ".ai-state" / ".praxion-onboard.json").is_file()
