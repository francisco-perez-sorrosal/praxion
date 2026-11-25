"""`~/.praxion/projects.json` lists the projects this machine manages: a setup adds one, a removal
drops it, `praxion-project list` shows each with its state, `--scan` registers stamped projects
under a named folder and nothing scans on its own; `upgrade --all` reaches the whole fleet."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


def _set_up(sb: lc.Sandbox, path: Path) -> Path:
    repo = lc.new_repository(sb, path)
    lc.apply(sb, repo)
    lc.commit_all(sb, repo, "chore: set up Praxion")
    return repo


def test_a_setup_registers_the_project(sb, tmp_path):
    repo = _set_up(sb, tmp_path / "proj-a")

    assert lc.registered_roots(sb) == [str(repo.resolve())]


def test_list_shows_each_registered_project_with_its_contract_version_and_state(sb, tmp_path):
    repo = _set_up(sb, tmp_path / "proj-a")
    contract = lc.contract_current(sb, repo)

    result = lc.praxion_project(sb, tmp_path, "list")

    row = [line for line in result.stdout.splitlines() if repo.name in line]
    assert result.exit_code == lc.EXIT_OK, str(result)
    assert len(row) == 1, str(result)
    assert contract in row[0], row[0]
    assert "current" in row[0], row[0]


def test_list_behind_leaves_out_projects_the_plugin_would_not_change(sb, tmp_path):
    repo = _set_up(sb, tmp_path / "proj-a")

    result = lc.praxion_project(sb, tmp_path, "list", "--behind")

    assert repo.name not in result.stdout, str(result)
    assert result.exit_code == lc.EXIT_OK, str(result)


def test_list_behind_shows_a_project_an_earlier_release_onboarded(sb, tmp_path):
    past = lc.past_release_project(sb, "version-only stamp", tmp_path / "proj-old")
    lc.praxion_project(sb, tmp_path, "list", "--scan", str(tmp_path))

    result = lc.praxion_project(sb, tmp_path, "list", "--behind")

    assert past.root.name in result.stdout, str(result)
    assert result.exit_code == lc.EXIT_ACTIONABLE, str(result)


def test_an_entry_whose_directory_is_gone_is_dropped_when_the_registry_is_read(sb, tmp_path):
    kept = _set_up(sb, tmp_path / "proj-a")
    gone = _set_up(sb, tmp_path / "proj-gone")
    shutil.rmtree(gone)

    lc.praxion_project(sb, tmp_path, "list")

    assert lc.registered_roots(sb) == [str(kept.resolve())]


def test_an_unreadable_registry_is_named_and_never_replaced(sb, tmp_path):
    _set_up(sb, tmp_path / "proj-a")
    registry = sb.home / lc.REGISTRY
    registry.write_text("{ not json")

    result = lc.praxion_project(sb, tmp_path, "list")

    assert result.exit_code != lc.EXIT_OK, str(result)
    assert "projects.json" in result.stderr, str(result)
    assert registry.read_text() == "{ not json"


def test_a_scan_registers_every_stamped_project_under_the_named_folder(sb, tmp_path):
    folder = tmp_path / "dev"
    stamped = [_set_up(sb, folder / name) for name in ("proj-a", "team/proj-b")]
    lc.new_repository(sb, folder / "proj-plain")
    (sb.home / lc.REGISTRY).unlink()

    result = lc.praxion_project(sb, tmp_path, "list", "--scan", str(folder))

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert sorted(lc.registered_roots(sb)) == sorted(str(p.resolve()) for p in stamped)


@pytest.mark.parametrize("verb", [("status",), ("list",)])
def test_nothing_registers_a_stamped_project_without_a_scan_or_a_setup(sb, tmp_path, verb):
    repo = _set_up(sb, tmp_path / "proj-a")
    (sb.home / lc.REGISTRY).unlink()

    lc.praxion_project(sb, repo, *verb)

    assert lc.registered_roots(sb) == []


def test_upgrade_all_upgrades_each_behind_project_and_continues_past_a_refusal(sb, tmp_path):
    upgradable = lc.past_release_project(sb, "version-only stamp", tmp_path / "dev" / "proj-old")
    refusing = lc.past_release_project(sb, "version-only stamp", tmp_path / "dev" / "proj-dirty")
    claude_md = refusing.root / "CLAUDE.md"
    claude_md.write_text(claude_md.read_text() + "\nUncommitted notes.\n")
    lc.praxion_project(sb, tmp_path, "list", "--scan", str(tmp_path / "dev"))
    heads = {p.root: lc.git(sb, p.root, "rev-parse", "HEAD") for p in (upgradable, refusing)}

    result = lc.praxion_project(sb, tmp_path, "upgrade", "--all")

    assert result.exit_code == lc.EXIT_REFUSED, str(result)
    assert upgradable.root.name in result.stdout, str(result)
    assert refusing.root.name in result.stdout, str(result)
    assert lc.status(sb, upgradable.root).exit_code == lc.EXIT_OK
    assert {p: lc.git(sb, p, "rev-parse", "HEAD") for p in heads} == heads
    assert all(lc.git(sb, p, "diff", "--cached", "--name-only") == "" for p in heads)
    assert lc.claude_calls(sb) == [], "upgrade --all needed a Claude Code session"
