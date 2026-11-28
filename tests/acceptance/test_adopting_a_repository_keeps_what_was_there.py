"""Adopting an existing repository with `praxion-project apply` leaves every file Praxion does not
manage byte-identical, keeps the user's own text in shared files, keeps every pre-existing hook
running on its event, and ends with every surface current."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc

USERS_CLAUDE_MD = "# Team notes\n\nRun `make check` before pushing.\nKeep the API stable.\n"
USERS_AGENTS_MD = "# Agents\n\nUse the staging database only.\n"
USERS_SETTINGS = {"permissions": {"allow": ["Bash(make check)"]}, "env": {"TEAM_FLAG": "1"}}
SHARED_FILES = ("CLAUDE.md", "AGENTS.md", ".claude/settings.json", ".gitignore", ".gitattributes")


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


def _existing_repository(sb: lc.Sandbox, path: Path) -> Path:
    return lc.new_repository(
        sb,
        path,
        {
            "README.md": "# Billing service\n",
            "src/app.py": "def main():\n    return 0\n",
            ".gitignore": "node_modules/\n*.log\n",
            "CLAUDE.md": USERS_CLAUDE_MD,
            "AGENTS.md": USERS_AGENTS_MD,
            ".claude/settings.json": json.dumps(USERS_SETTINGS, indent=2) + "\n",
        },
    )


@pytest.fixture(params=lc.HOOK_MANAGERS)
def adopted(request, sb, tmp_path):
    repo = _existing_repository(sb, tmp_path / "proj-existing")
    marker = lc.with_hook_manager(sb, repo, request.param)
    before = lc.repo_state(sb, repo)
    lc.apply(sb, repo)
    return repo, marker, before


def test_every_file_praxion_does_not_manage_stays_byte_identical(sb, adopted):
    repo, _, before = adopted
    after = lc.repo_state(sb, repo)

    changed = [
        path
        for path, digest in before.files.items()
        if path not in SHARED_FILES and after.files.get(path) != digest
    ]

    assert changed == []


@pytest.mark.parametrize(
    ("relative", "text"), [("CLAUDE.md", USERS_CLAUDE_MD), ("AGENTS.md", USERS_AGENTS_MD)]
)
def test_the_users_instruction_text_survives_in_order(sb, adopted, relative, text):
    repo, _, _ = adopted
    lines = (repo / relative).read_text().splitlines()

    assert _in_order(text.splitlines(), lines), f"{relative} lost or reordered the user's lines"


def test_the_users_settings_entries_survive(sb, adopted):
    repo, _, _ = adopted
    settings = json.loads((repo / ".claude" / "settings.json").read_text())

    assert "Bash(make check)" in settings.get("permissions", {}).get("allow", [])
    assert settings.get("env", {}).get("TEAM_FLAG") == "1"


def test_the_users_gitignore_lines_survive_in_order(sb, adopted):
    repo, _, _ = adopted
    lines = (repo / ".gitignore").read_text().splitlines()

    assert _in_order(["node_modules/", "*.log"], lines)


def test_the_pre_existing_commit_hook_still_runs_on_commit(sb, adopted):
    repo, marker, _ = adopted

    lc.fire(sb, repo, "pre-commit")

    assert marker.exists(), "the repository's own pre-commit hook no longer runs"


def test_the_adopted_repository_reports_every_surface_current(sb, adopted):
    repo, _, _ = adopted

    result = lc.status(sb, repo)

    assert result.exit_code == lc.EXIT_OK, str(result)


def test_apply_without_questions_names_the_default_answers_it_used(sb, tmp_path):
    repo = _existing_repository(sb, tmp_path / "proj-existing")

    result = lc.apply(sb, repo)

    assert result.says("full", "in-repo"), str(result)


def test_re_running_apply_after_an_adoption_changes_nothing(sb, adopted):
    repo, _, _ = adopted
    lc.commit_all(sb, repo, "chore: adopt Praxion")
    before = lc.repo_state(sb, repo)

    result = lc.apply(sb, repo)

    assert lc.differences(before, lc.repo_state(sb, repo)) == {}
    assert result.says("up to date"), str(result)


def _in_order(expected: list[str], actual: list[str]) -> bool:
    remaining = iter(actual)
    return all(line in remaining for line in expected)
