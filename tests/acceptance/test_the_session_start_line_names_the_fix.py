"""A session start in a managed project that needs a fix shows the user one short line naming the
cause and the command that fixes it, gives the model one line, and writes nothing; a session that
needs nothing gets nothing at all."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc
from tests.acceptance.drivers import session_start_line as starts

LINE_CEILING = 200
MODEL_LINE_CEILING = 280


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


@pytest.fixture
def origin(sb, tmp_path) -> Path:
    repo = lc.new_repository(sb, tmp_path / "proj-origin")
    lc.apply(sb, repo)
    lc.commit_all(sb, repo, "chore: set up Praxion")
    return repo


@pytest.fixture
def fresh_clone(sb, origin, tmp_path) -> Path:
    return lc.clone(sb, origin, tmp_path / "proj-clone")


@pytest.fixture
def behind_project(sb, tmp_path) -> Path:
    """A project an earlier release onboarded, which the installed plugin would change."""
    return lc.past_release_project(sb, "version-only stamp", tmp_path / "proj-old").root


def test_a_fresh_clone_shows_the_user_exactly_one_short_line(sb, fresh_clone):
    added = starts.added_lines(sb, fresh_clone)

    assert len(added.user_lines) == 1, f"user lines: {added.user_lines}"
    assert len(added.user_lines[0]) <= LINE_CEILING, added.user_lines[0]


def test_a_fresh_clones_line_names_a_command_that_installs_the_local_machinery(sb, fresh_clone):
    added = starts.added_lines(sb, fresh_clone)

    assert any("onboard-project" in line or "apply" in line for line in added.user_lines), added


def test_a_fresh_clone_gives_the_model_one_short_line_naming_the_same_fix(sb, fresh_clone):
    added = starts.added_lines(sb, fresh_clone)

    assert len(added.model_lines) == 1, f"model lines: {added.model_lines}"
    assert len(added.model_lines[0]) <= MODEL_LINE_CEILING, added.model_lines[0]
    assert "onboard-project" in added.model_lines[0], added.model_lines[0]


def test_a_project_the_plugin_would_change_names_the_upgrade_skill(sb, behind_project):
    added = starts.added_lines(sb, behind_project)

    assert len(added.user_lines) == 1, f"user lines: {added.user_lines}"
    assert "upgrade-project" in added.user_lines[0]
    assert any("upgrade-project" in line for line in added.model_lines), added.model_lines


def test_the_line_returns_in_every_session_until_the_cause_is_fixed(sb, fresh_clone):
    first = starts.added_lines(sb, fresh_clone)

    second = starts.added_lines(sb, fresh_clone, source="resume")

    assert first.user_lines
    assert second.user_lines == first.user_lines


def test_the_session_start_writes_nothing(sb, fresh_clone):
    before = lc.repo_state(sb, fresh_clone)
    registry = lc.registered_roots(sb)

    starts.session_start(sb, fresh_clone)

    assert lc.porcelain(sb, fresh_clone) == ""
    assert lc.repo_state(sb, fresh_clone).hooks == before.hooks
    assert lc.repo_state(sb, fresh_clone).config == before.config
    assert lc.registered_roots(sb) == registry


def test_a_current_project_gets_no_line_at_all(sb, origin):
    added = starts.added_lines(sb, origin)

    assert added == starts.Start((), ())


def test_a_fixed_clone_gets_no_line_at_all(sb, fresh_clone):
    lc.apply(sb, fresh_clone)

    added = starts.added_lines(sb, fresh_clone)

    assert added == starts.Start((), ())


def test_a_linked_worktree_of_a_current_clone_gets_no_line_at_all(sb, origin, tmp_path):
    worktree = tmp_path / "proj-origin-wt"
    lc.git(sb, origin, "worktree", "add", "-q", str(worktree), "-b", "side")

    added = starts.added_lines(sb, worktree)

    assert added == starts.Start((), ())


def test_a_directory_praxion_does_not_manage_gets_no_line_at_all(sb, tmp_path):
    plain = lc.new_repository(sb, tmp_path / "proj-plain")

    added = starts.added_lines(sb, plain)

    assert added == starts.Start((), ())
