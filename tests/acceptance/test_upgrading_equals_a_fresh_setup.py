"""`praxion-project upgrade` brings a project onboarded by an earlier release to the tree a fresh
setup leaves, never overwrites the user's edits, says what changed since the project's version,
covers the instruction-file blocks, and never moves a project ahead of the plugin backwards."""

from __future__ import annotations

import json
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


@pytest.fixture(params=lc.PAST_SHAPES)
def past(request, sb, tmp_path) -> lc.PastProject:
    return lc.past_release_project(sb, request.param, tmp_path / "proj-old")


def test_an_upgraded_project_leaves_the_tree_hooks_and_config_of_a_fresh_setup(sb, tmp_path, past):
    fresh = lc.new_repository(sb, tmp_path / "proj-new", _committed_files_before_praxion(sb, past))
    lc.apply(sb, fresh)

    result = lc.praxion_project(sb, past.root, "upgrade")

    assert result.exit_code == lc.EXIT_OK, str(result)
    skip = (lc.STAMP,)
    upgraded = lc.normalized(lc.repo_state(sb, past.root, skip=skip), past.root, sb)
    expected = lc.normalized(lc.repo_state(sb, fresh, skip=skip), fresh, sb)
    assert lc.differences(expected, upgraded) == {}


def _committed_files_before_praxion(sb: lc.Sandbox, past: lc.PastProject) -> dict[str, str]:
    """The project's own files as its first commit holds them, before any Praxion setup."""
    first = lc.git(sb, past.root, "rev-list", "--max-parents=0", "HEAD").split()[0]
    names = lc.git(sb, past.root, "ls-tree", "-r", "--name-only", first).splitlines()
    return {name: lc.git(sb, past.root, "show", f"{first}:{name}") for name in names}


def test_an_upgraded_project_reports_every_surface_current(sb, past):
    lc.praxion_project(sb, past.root, "upgrade")

    result = lc.status(sb, past.root)

    assert result.exit_code == lc.EXIT_OK, str(result)


@pytest.fixture
def stamped_past(sb, tmp_path) -> lc.PastProject:
    return lc.past_release_project(sb, "version-only stamp", tmp_path / "proj-old")


@pytest.fixture(params=["no stamp", "partial onboarding"])
def unstamped_past(request, sb, tmp_path) -> lc.PastProject:
    return lc.past_release_project(sb, request.param, tmp_path / "proj-old")


def test_an_upgrade_keeps_the_stamps_record_of_the_first_onboarding(sb, stamped_past):
    lc.praxion_project(sb, stamped_past.root, "upgrade")

    stamp = (stamped_past.root / lc.STAMP).read_text()

    assert stamped_past.first_version in stamp
    assert stamped_past.first_time in stamp


def test_an_upgrade_records_the_first_onboarding_as_not_known_when_there_was_no_stamp(
    sb, unstamped_past
):
    lc.praxion_project(sb, unstamped_past.root, "upgrade")

    recorded = json.loads((unstamped_past.root / lc.STAMP).read_text())

    # the stamp's keys for the first onboarding are the design's; both read null, not a release
    assert list(_values(recorded)).count(None) >= 2, recorded


def _values(node):
    """Every leaf value of a parsed JSON document."""
    if isinstance(node, dict):
        return [leaf for child in node.values() for leaf in _values(child)]
    if isinstance(node, list):
        return [leaf for child in node for leaf in _values(child)]
    return [node]


def test_status_names_the_version_the_project_was_last_brought_current_with(sb, stamped_past):
    result = lc.praxion_project(sb, stamped_past.root, "status")

    assert result.exit_code == lc.EXIT_ACTIONABLE, str(result)
    assert stamped_past.first_version in result.stdout, str(result)


def test_status_says_the_version_is_not_recorded_when_there_was_no_stamp(sb, unstamped_past):
    result = lc.praxion_project(sb, unstamped_past.root, "status")

    assert result.exit_code == lc.EXIT_ACTIONABLE, str(result)
    assert result.says("not recorded"), str(result)


def test_re_running_an_upgrade_changes_nothing(sb, past):
    lc.praxion_project(sb, past.root, "upgrade")
    lc.commit_all(sb, past.root, "chore: upgrade Praxion")
    before = lc.repo_state(sb, past.root)

    result = lc.praxion_project(sb, past.root, "upgrade")

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert lc.differences(before, lc.repo_state(sb, past.root)) == {}


def test_a_project_not_yet_upgraded_keeps_its_commit_gate_running_after_the_plugin_update(sb, past):
    gate = lc.fire(sb, past.root, "pre-commit")

    assert gate.returncode not in (126, 127), f"the commit gate no longer runs:\n{gate.stderr}"
    assert "No such file" not in gate.stderr, gate.stderr


def test_an_upgrade_on_a_repository_never_onboarded_refuses_and_names_the_entries(sb, tmp_path):
    repo = lc.new_repository(sb, tmp_path / "proj-plain")
    before = lc.repo_state(sb, repo)

    result = lc.praxion_project(sb, repo, "upgrade")

    assert result.exit_code == lc.EXIT_REFUSED, str(result)
    assert result.says("apply"), str(result)
    assert lc.differences(before, lc.repo_state(sb, repo)) == {}


def test_an_upgrade_leaves_a_surface_the_user_edited_untouched_and_reports_it(sb, current_project):
    edited = lc.whole_file_surface(lc.status(sb, current_project).report, current_project)
    edited.write_text(edited.read_text() + "\n# our own addition\n")
    lc.commit_all(sb, current_project, "chore: customize")
    bytes_before = edited.read_bytes()

    result = lc.praxion_project(sb, current_project, "upgrade")

    assert edited.read_bytes() == bytes_before
    assert edited.name in result.stdout + result.stderr, str(result)


def test_a_file_praxion_did_not_write_in_a_surfaces_place_is_left_and_reported(sb, tmp_path):
    probe = lc.new_repository(sb, tmp_path / "proj-probe")
    lc.apply(sb, probe)
    place = lc.whole_file_surface(lc.status(sb, probe).report, probe).relative_to(probe.resolve())
    repo = lc.new_repository(sb, tmp_path / "proj-held", {str(place): "the team's own file\n"})

    result = lc.praxion_project(sb, repo, "apply")

    assert (repo / place).read_text() == "the team's own file\n"
    held = [s for s in lc.surfaces(lc.status(sb, repo).report) if s["path"].endswith(str(place))]
    assert [s["state"] for s in held] == ["foreign"], f"{place}: {held}\n{result}"


def test_an_upgrade_adds_every_instruction_file_block_that_is_missing(sb, current_project):
    (current_project / "CLAUDE.md").write_text("# Our project\n\nOur own words.\n")
    lc.commit_all(sb, current_project, "docs: rewrite CLAUDE.md")

    lc.praxion_project(sb, current_project, "upgrade")

    result = lc.status(sb, current_project)
    assert result.exit_code == lc.EXIT_OK, str(result)
    assert "Our own words." in (current_project / "CLAUDE.md").read_text()


@pytest.mark.parametrize("verb", ["apply", "upgrade"])
def test_a_project_ahead_of_the_plugin_is_refused_and_left_unchanged(sb, current_project, verb):
    current = lc.contract_current(sb, current_project)
    stamp = current_project / lc.STAMP
    stamp.write_text(stamp.read_text().replace(current, "999.0.0"))
    lc.commit_all(sb, current_project, "chore: a teammate's newer setup")
    before = lc.repo_state(sb, current_project)

    result = lc.praxion_project(sb, current_project, verb)

    assert result.exit_code == lc.EXIT_REFUSED, str(result)
    assert result.says("older"), str(result)
    assert lc.differences(before, lc.repo_state(sb, current_project)) == {}
