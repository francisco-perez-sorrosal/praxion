"""`praxion-project init` makes a nonexistent or empty directory a git repository whose every
surface is current, ends with a short list of first steps and starts no demonstration."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc

FIRST_STEPS_CEILING = 10


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


def _target(tmp_path: Path, kind: str) -> Path:
    target = tmp_path / "new-app"
    if kind == "empty":
        target.mkdir()
    return target


@pytest.mark.parametrize("kind", ["nonexistent", "empty"])
def test_init_ends_with_a_git_repository_whose_every_surface_is_current(sb, tmp_path, kind):
    target = _target(tmp_path, kind)

    created = lc.praxion_project(sb, tmp_path, "init", str(target))

    assert created.exit_code == lc.EXIT_OK, str(created)
    assert (target / ".git").is_dir(), "init did not make the directory a git repository"
    report = lc.status(sb, target)
    assert report.exit_code == lc.EXIT_OK, str(report)
    assert lc.surfaces_not_current(report.report) == []


def test_init_without_a_terminal_asks_nothing_and_takes_the_default_answers(sb, tmp_path):
    created = lc.praxion_project(sb, tmp_path, "init", str(tmp_path / "new-app"))

    assert created.exit_code == lc.EXIT_OK, str(created)
    assert lc.status(sb, tmp_path / "new-app").report["answers"]["mode"] == "full"


def test_init_ends_with_at_most_ten_lines_of_first_steps(sb, tmp_path):
    created = lc.praxion_project(sb, tmp_path, "init", str(tmp_path / "new-app"))

    last_paragraph = created.stdout.rstrip().split("\n\n")[-1].splitlines()

    assert created.exit_code == lc.EXIT_OK, str(created)
    assert 0 < len(last_paragraph) <= FIRST_STEPS_CEILING, str(created)


def test_init_starts_no_demonstration_pipeline(sb, tmp_path):
    created = lc.praxion_project(sb, tmp_path, "init", str(tmp_path / "new-app"))

    assert created.exit_code == lc.EXIT_OK, str(created)
    assert lc.claude_calls(sb) == [], "init started a Claude Code session"


def test_init_refuses_a_directory_that_holds_files_and_names_the_onboarding_entries(sb, tmp_path):
    occupied = tmp_path / "occupied"
    lc.write(occupied, "main.py", "print('hello')\n")

    result = lc.praxion_project(sb, tmp_path, "init", str(occupied))

    assert result.exit_code == lc.EXIT_REFUSED, str(result)
    assert result.says("apply"), f"the refusal names no entry for an existing repository:\n{result}"
    assert sorted(p.name for p in occupied.iterdir()) == ["main.py"]
