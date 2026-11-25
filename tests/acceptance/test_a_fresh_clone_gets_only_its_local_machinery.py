"""In a clone of a managed repository, status reports the committed surfaces current and the local
machinery missing, and `praxion-project apply` installs it without changing any committed file."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


@pytest.fixture
def fresh_clone(sb, tmp_path) -> Path:
    origin = lc.new_repository(sb, tmp_path / "proj-origin")
    lc.apply(sb, origin)
    lc.commit_all(sb, origin, "chore: set up Praxion")
    return lc.clone(sb, origin, tmp_path / "proj-clone")


def test_status_in_a_fresh_clone_reports_committed_surfaces_current_and_local_ones_missing(
    sb, fresh_clone
):
    result = lc.status(sb, fresh_clone)

    by_scope = {}
    for surface in lc.surfaces(result.report):
        by_scope.setdefault(surface.get("scope"), set()).add(surface["state"])
    assert result.exit_code == lc.EXIT_ACTIONABLE, str(result)
    assert by_scope.get("committed") == {"ok"}, f"committed states: {by_scope.get('committed')}"
    assert "absent" in by_scope.get("local", set()), f"local states: {by_scope.get('local')}"


def test_apply_in_a_fresh_clone_changes_no_committed_file(sb, fresh_clone):
    before = lc.repo_state(sb, fresh_clone)

    lc.apply(sb, fresh_clone)

    assert lc.porcelain(sb, fresh_clone) == ""
    assert lc.repo_state(sb, fresh_clone).files == before.files


def test_apply_in_a_fresh_clone_leaves_every_surface_current(sb, fresh_clone):
    lc.apply(sb, fresh_clone)

    result = lc.status(sb, fresh_clone)

    assert result.exit_code == lc.EXIT_OK, str(result)
