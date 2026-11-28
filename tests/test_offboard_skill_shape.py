"""The shape of `/offboard-project`: a confirmation layer over `praxion-project remove`.

The tool plans the removal and writes it; the skill shows the plan, says what becomes of the
record, asks once and hands the answer back. These tests pin what keeps it that: its length and
permissions, where its load-bearing rules sit, that the destructive flag is never an option, and
that every removal carries the digest the person saw.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL = REPO_ROOT / "skills" / "offboard-project" / "SKILL.md"
TOOL_RULE = "Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/praxion-project *)"
GOTCHAS_WINDOW = 40


def _split_frontmatter(text: str) -> tuple[dict, str]:
    _, front, body = text.split("---\n", 2)
    return yaml.safe_load(front), body


def _lines() -> list[str]:
    return SKILL.read_text(encoding="utf-8").splitlines()


def test_the_skill_is_a_short_confirmation_layer():
    assert 60 <= len(_lines()) <= 100


def test_the_skill_is_user_only_reads_arguments_by_placeholder_and_cannot_write_files():
    front, body = _split_frontmatter(SKILL.read_text(encoding="utf-8"))

    assert front["disable-model-invocation"] is True
    assert "arguments" not in front
    assert "$ARGUMENTS" in body
    assert "\n" not in front["description"].strip()
    assert set(front["allowed-tools"]) == {TOOL_RULE, "AskUserQuestion"}


def test_the_gotchas_lead_the_skill():
    headings = re.findall(r"^## (.+)$", SKILL.read_text(encoding="utf-8"), flags=re.MULTILINE)

    assert headings[0].lower().startswith("gotchas")


@pytest.mark.parametrize(
    "rule",
    ["only writer", "--expect", "explicit `purge` argument", "verbatim", "git commit", "here-only"],
)
def test_a_load_bearing_rule_sits_in_the_opening_gotchas(rule):
    opening = "\n".join(_lines()[:GOTCHAS_WINDOW])

    assert rule in opening


def test_every_removal_carries_the_digest_the_person_saw():
    removing = [line for line in _lines() if re.search(r"praxion-project remove .*--json", line)]
    applying = [line for line in removing if "--dry-run" not in line]

    assert applying
    assert [line for line in applying if "--expect" not in line] == []


def test_the_destructive_flag_is_never_an_answer_the_person_can_pick():
    text = SKILL.read_text(encoding="utf-8")
    options = re.findall(r"Options: (.+)", text)

    assert options
    assert all("purge" not in option.lower() for option in options)


def test_the_restore_command_is_shown_from_the_tool_never_typed_by_the_skill():
    text = SKILL.read_text(encoding="utf-8")

    assert "record.restore" in text
    assert "git checkout" not in text


def test_the_skill_never_commits_or_stages():
    text = SKILL.read_text(encoding="utf-8")

    assert "Never run `git commit` or `git add`" in text
    assert not re.search(r"^\s*git (commit|add)\b", text, flags=re.MULTILINE)
