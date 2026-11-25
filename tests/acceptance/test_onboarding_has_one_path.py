"""The release ships one way into onboarding: the terminal onboarding command and the new-project
demonstration are gone with no remaining reference, the block-refresh skill is retired into the
upgrade skill, and an offboarding skill exists beside the onboarding and upgrade skills."""

from __future__ import annotations

import subprocess

import pytest

from tests.acceptance.drivers import project_lifecycle as lc

# Assembled from parts so this file does not name what it checks for.
RETIRED_COMMAND = "onboard" + "-project"
RETIRED_DEMO = "seed-" + "pipeline"
RETIRED_REFERENCES = (f"scripts/{RETIRED_COMMAND}", f"bin/{RETIRED_COMMAND}", RETIRED_DEMO)
# The release history and frozen before-states may still name them.
HISTORY = ("CHANGELOG.md", ".ai-state/", "tests/acceptance/fixtures/")


def _shipped_files() -> list[str]:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=lc.REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [f for f in listed if not f.startswith(HISTORY) and (lc.REPO_ROOT / f).is_file()]


def test_the_terminal_onboarding_command_is_not_shipped():
    assert not (lc.REPO_ROOT / "scripts" / RETIRED_COMMAND).exists()


def test_the_new_project_demonstration_is_not_shipped():
    assert [f for f in _shipped_files() if RETIRED_DEMO in f] == []


@pytest.mark.parametrize("reference", RETIRED_REFERENCES)
def test_no_shipped_file_document_or_test_names_a_retired_entry(reference):
    naming = [
        f
        for f in _shipped_files()
        if reference in (lc.REPO_ROOT / f).read_text(encoding="utf-8", errors="ignore")
    ]

    assert naming == []


@pytest.mark.parametrize("skill", ["onboard-project", "upgrade-project", "offboard-project"])
def test_the_session_entries_to_the_project_lifecycle_exist(skill):
    assert (lc.REPO_ROOT / "skills" / skill / "SKILL.md").is_file()


def test_the_block_refresh_skill_no_longer_exists():
    assert not (lc.REPO_ROOT / "skills" / "refresh-claude-blocks").exists()
