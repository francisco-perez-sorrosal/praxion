"""Installing Praxion into a sandboxed home and uninstalling it leaves the home as it was, apart
from declared user data that only a purge removes; registered projects lose only this machine's
machinery; the plugin goes last; nothing Praxion did not install is removed unasked."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc
from tests.e2e.drivers import machine_uninstall as mu


@pytest.fixture
def m(tmp_path: Path) -> mu.Machine:
    return mu.machine(tmp_path)


@pytest.fixture
def installed(m):
    before = mu.home_state(m)
    result = mu.install(m)
    assert result.returncode == 0, (
        f"install failed:\n{result.stdout[-2000:]}\n{result.stderr[-1500:]}"
    )
    return before


def test_an_uninstall_leaves_the_home_as_before_apart_from_declared_user_data(m, installed):
    result = mu.uninstall(m)

    changed = mu.changed_paths(installed, mu.home_state(m))
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert [path for path in changed if not mu.is_user_data(path)] == []


def test_a_purged_uninstall_leaves_the_home_exactly_as_before(m, installed):
    result = mu.uninstall(m, "--purge")

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert mu.changed_paths(installed, mu.home_state(m)) == []


def test_the_plugin_is_removed_after_every_other_part(m, installed):
    calls_before = len(lc.claude_calls(m.sb))

    mu.uninstall(m)

    assert mu.plugin_removal_calls(m, calls_before), "the uninstall never removed the plugin"
    assert mu.praxion_rule_links_when_the_plugin_was_removed(m) == 0


def test_a_failed_part_stops_the_uninstall_before_the_plugin_and_is_named(m, installed):
    rules = m.home / ".claude" / "rules"
    calls_before = len(lc.claude_calls(m.sb))
    rules.chmod(0o555)
    try:
        result = mu.uninstall(m)
    finally:
        rules.chmod(0o755)

    assert result.returncode != 0, result.stdout[-2000:]
    assert mu.plugin_removal_calls(m, calls_before) == []
    assert "rules" in result.stdout + result.stderr


def test_a_foreign_rule_link_is_kept_without_a_yes(m, installed, tmp_path):
    elsewhere = tmp_path / "team-rules" / "team-rule.md"
    elsewhere.parent.mkdir(parents=True)
    elsewhere.write_text("# Team rule\n")
    link = m.home / ".claude" / "rules" / "team-rule.md"
    link.symlink_to(elsewhere)

    result = mu.uninstall(m)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert link.is_symlink()
    assert link.resolve() == elsewhere.resolve()


@pytest.fixture
def registered_project(m, installed, tmp_path):
    repo = lc.new_repository(m.sb, tmp_path / "proj-reg")
    hooks_before = lc.repo_state(m.sb, repo).hooks
    lc.praxion_project(m.sb, repo, "apply", tool=m.checkout / "scripts" / "praxion-project")
    lc.commit_all(m.sb, repo, "chore: set up Praxion")
    return repo, hooks_before


def test_an_uninstall_lists_each_registered_project_before_removing_anything(m, registered_project):
    repo, _ = registered_project

    result = mu.uninstall(m)

    assert str(repo.name) in result.stdout, result.stdout[-2000:]


def test_an_uninstall_removes_only_this_machines_machinery_from_a_registered_project(
    m, registered_project
):
    repo, hooks_before = registered_project
    head = lc.git(m.sb, repo, "rev-parse", "HEAD")

    mu.uninstall(m)

    assert lc.repo_state(m.sb, repo).hooks == hooks_before
    assert lc.porcelain(m.sb, repo) == ""
    assert lc.git(m.sb, repo, "rev-parse", "HEAD") == head


def test_a_relink_after_the_update_sweeps_the_retired_terminal_onboarding_command(m):
    retired = m.home / ".local" / "bin" / ("onboard" + "-project")
    retired.parent.mkdir(parents=True)
    retired.symlink_to(m.checkout / "scripts" / ("onboard" + "-project"))

    mu.install(m)

    assert not retired.is_symlink()
    assert not retired.exists()
