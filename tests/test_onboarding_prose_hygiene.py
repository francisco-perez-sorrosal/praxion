"""Shipped prose names the project lifecycle by its skill or its tool, never by the retired terminal
command or by a phase of the retired onboarding engine.

Two readings of the tracked files: a bare `onboard-project` in prose is a leftover of the terminal
command, and an onboarding phase number cited from an agent, skill, rule or shipped asset points at
a phase that no longer exists. Each reading has a canary so the check is shown to bite.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Where a bare name is expected: the history of the project and the frozen readings of it.
BARE_NAME_EXEMPT = (
    "CHANGELOG.md",
    ".ai-state/",
    "docs/independent-analysis/",
    "tests/fixtures/",
    "tests/acceptance/",
)
PROSE_SUFFIXES = (".md", ".mdc", ".md.tmpl")

# Phase citations are looked for only where an agent or a session reads them as instructions.
PHASE_SCOPE = ("agents/", "skills/", "rules/", "claude/")

# A name reads as the skill when a `/` (a slash command or a path) or the `praxion:` namespace
# precedes it; the skill declares its own name once, and the catalog links to its directory.
BARE_NAME = re.compile(r"(?<![/:\w-])onboard-project(?![\w-])")
SKILL_DECLARES_ITS_NAME = "name: onboard-project"
CATALOG_LINK = "[onboard-project](onboard-project/)"

PHASE_CITATION = re.compile(
    r"(?i)onboard\w*[^\n]{0,60}?\bPhase\s*\d"
    r"|\bPhase\s+(?:0\.5|0s|5b|8[a-e])\b"
    r"|§\s*8[a-e]\b"
    r"|\b8[a-e]\.\d+"
)


def bare_name_lines(text: str) -> list[int]:
    """Line numbers where the retired command's name stands bare."""
    allowed_removed = text.replace(SKILL_DECLARES_ITS_NAME, "").replace(CATALOG_LINK, "")
    return [n for n, line in enumerate(allowed_removed.splitlines(), 1) if BARE_NAME.search(line)]


def phase_citation_lines(text: str) -> list[int]:
    """Line numbers that cite a phase of the retired onboarding engine."""
    return [n for n, line in enumerate(text.splitlines(), 1) if PHASE_CITATION.search(line)]


def _tracked_files() -> list[str]:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [f for f in listed if (REPO_ROOT / f).is_file()]


def _read(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8", errors="ignore")


def _offenders(files: list[str], finder) -> list[str]:
    return [f"{f}:{n}" for f in files for n in finder(_read(f))]


def test_no_shipped_prose_names_the_retired_command_bare() -> None:
    prose = [
        f
        for f in _tracked_files()
        if f.endswith(PROSE_SUFFIXES) and not f.startswith(BARE_NAME_EXEMPT)
    ]

    assert _offenders(prose, bare_name_lines) == []


def test_no_agent_skill_rule_or_asset_cites_an_onboarding_phase() -> None:
    scoped = [f for f in _tracked_files() if f.startswith(PHASE_SCOPE)]

    assert _offenders(scoped, phase_citation_lines) == []


def test_a_bare_command_in_a_terminal_example_is_found() -> None:
    assert bare_name_lines("Run:\n\n    onboard-project my-app\n") == [3]


def test_a_bare_command_in_a_code_span_is_found() -> None:
    assert bare_name_lines("One command, `onboard-project`, sets it up.") == [1]


def test_the_skill_by_slash_namespace_path_or_declaration_is_not_a_bare_command() -> None:
    text = (
        "name: onboard-project\n"
        "Run `/onboard-project` or `/praxion:onboard-project`.\n"
        "See `skills/onboard-project/SKILL.md`.\n"
        "| **[onboard-project](onboard-project/)** | catalog row |\n"
    )

    assert bare_name_lines(text) == []


def test_a_phase_number_cited_for_onboarding_is_found() -> None:
    assert phase_citation_lines("installed by onboarding Phase 8e\nplain text") == [1]
    assert phase_citation_lines("sub-step 8e.9 installs this") == [1]
    assert phase_citation_lines("see §8d") == [1]


def test_a_phase_of_another_process_is_not_an_onboarding_citation() -> None:
    assert phase_citation_lines("the verifier's Phase 9 and the architect's Phase 7") == []
