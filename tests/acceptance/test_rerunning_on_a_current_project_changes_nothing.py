"""Re-running Praxion on a current project changes zero bytes and says it is up to date; an
interrupted setup converges on re-run; re-running keeps every chosen capability's surfaces."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


@pytest.fixture
def current_project(sb, tmp_path) -> Path:
    repo = lc.new_repository(sb, tmp_path / "proj-a")
    lc.apply(sb, repo)
    lc.commit_all(sb, repo, "chore: set up Praxion")
    return repo


@pytest.mark.parametrize("verb", ["apply", "upgrade"])
def test_a_second_run_changes_zero_bytes_stamp_hooks_and_config_included(sb, current_project, verb):
    before = lc.repo_state(sb, current_project)

    result = lc.praxion_project(sb, current_project, verb)

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert lc.differences(before, lc.repo_state(sb, current_project)) == {}


@pytest.mark.parametrize("verb", ["apply", "upgrade"])
def test_a_second_run_says_the_project_is_up_to_date(sb, current_project, verb):
    result = lc.praxion_project(sb, current_project, verb)

    assert result.says("up to date"), str(result)


def test_an_interrupted_setup_ends_where_an_uninterrupted_one_does(sb, tmp_path, current_project):
    interrupted = lc.new_repository(sb, tmp_path / "proj-b")
    lc.apply(sb, interrupted)
    _undo_part_of_the_setup(sb, interrupted)

    lc.apply(sb, interrupted)

    skip = (lc.STAMP,)
    whole = lc.normalized(lc.repo_state(sb, current_project, skip=skip), current_project, sb)
    resumed = lc.normalized(lc.repo_state(sb, interrupted, skip=skip), interrupted, sb)
    assert lc.differences(whole, resumed) == {}


def _undo_part_of_the_setup(sb: lc.Sandbox, repo: Path) -> None:
    """Take away every other file the setup wrote whole, and the local hooks, as a stop would."""
    report = lc.status(sb, repo).report
    for surface in lc.surfaces(report)[::2]:
        path = Path(surface.get("path", ""))
        if (
            path.is_file()
            and surface.get("scope") in ("committed", "local")
            and path.name != "CLAUDE.md"
        ):
            path.unlink()


def test_re_applying_keeps_every_surface_of_a_chosen_capability(sb, tmp_path):
    repo = lc.new_repository(sb, tmp_path / "proj-arch")
    lc.apply(sb, repo, "--with", "arch")
    lc.commit_all(sb, repo, "chore: set up Praxion with arch")
    before = {
        s["id"] for s in lc.surfaces(lc.status(sb, repo).report) if s.get("capability") == "arch"
    }

    lc.apply(sb, repo)

    after = lc.status(sb, repo)
    assert before, "choosing arch added no surface of its own"
    assert {s["id"] for s in lc.surfaces(after.report) if s.get("capability") == "arch"} == before
    assert after.exit_code == lc.EXIT_OK, str(after)
