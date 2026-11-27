"""The shape of `/upgrade-project`: a per-surface decision loop over `praxion-project`.

The tool compares the project with the installed contract, plans and writes; the skill only asks,
for each file the person edited, what to do with it. These tests pin what keeps it that: its
length and permissions, where its load-bearing rules sit, the four answers it offers, that it
names no contract literal, and that nothing of the retired block-refresh skill is left in it.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from _project_contract import load_contract  # noqa: E402

SKILL = REPO_ROOT / "skills" / "upgrade-project" / "SKILL.md"
TOOL_RULE = "Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/praxion-project *)"
HUB_RULE = "Bash(gh api repos/francisco-perez-sorrosal/praxion/commits/main *)"
GOTCHAS_WINDOW = 60
# Paths a model legitimately reads around the tool, so naming them is not a contract literal.
MODEL_OWNED = {"CLAUDE.md", ".ai-state"}
ANSWERS = ("Show the difference", "Keep yours", "Take Praxion's", "Decide later")


def _split_frontmatter(text: str) -> tuple[dict, str]:
    _, front, body = text.split("---\n", 2)
    return yaml.safe_load(front), body


def _contract_literals() -> set[str]:
    literals: set[str] = set()
    for surface in load_contract(REPO_ROOT).surfaces:
        for attribute in ("path", "fence_id", "key", "name"):
            value = getattr(surface.policy, attribute, None)
            if isinstance(value, str):
                literals.add(value)
    return {lit for lit in literals if re.search(r"[./#-]", lit)} - MODEL_OWNED


def _names(literal: str, text: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(literal)}(?![\w-])", text) is not None


def test_the_skill_is_a_short_judgment_layer():
    lines = SKILL.read_text(encoding="utf-8").splitlines()

    assert 60 <= len(lines) <= 130


def test_the_skill_is_user_only_reads_arguments_by_placeholder_and_asks_for_least_privilege():
    front, body = _split_frontmatter(SKILL.read_text(encoding="utf-8"))

    assert front["disable-model-invocation"] is True
    assert "arguments" not in front
    assert "$ARGUMENTS" in body
    assert "\n" not in front["description"].strip()
    tools = front["allowed-tools"]
    assert {TOOL_RULE, HUB_RULE, "Read", "AskUserQuestion"} == set(tools)


def test_the_gotchas_lead_the_skill():
    headings = re.findall(r"^## (.+)$", SKILL.read_text(encoding="utf-8"), flags=re.MULTILINE)

    assert headings[0].lower().startswith("gotchas")


@pytest.mark.parametrize(
    "rule",
    ["--expect", "only writer", "never replaced unasked", "did not choose", "$ARGUMENTS"],
)
def test_a_load_bearing_rule_sits_in_the_first_sixty_lines(rule):
    opening = "\n".join(SKILL.read_text(encoding="utf-8").splitlines()[:GOTCHAS_WINDOW])

    assert rule in opening


def test_the_skill_names_no_contract_literal():
    text = SKILL.read_text(encoding="utf-8")

    assert sorted(lit for lit in _contract_literals() if _names(lit, text)) == []


@pytest.mark.parametrize("answer", ANSWERS)
def test_each_edited_surface_is_offered_the_four_answers(answer):
    assert answer in SKILL.read_text(encoding="utf-8")


def test_the_answers_map_onto_the_tools_own_surface_options_and_the_diff_view():
    text = SKILL.read_text(encoding="utf-8")

    assert all(flag in text for flag in ("--keep <id>", "--take <id>", "plan --diff <id>"))


def test_every_apply_carries_the_digest_the_person_saw():
    lines = SKILL.read_text(encoding="utf-8").splitlines()
    applying = [line for line in lines if re.search(r"praxion-project apply .*--json", line)]

    assert applying
    assert [line for line in applying if "--expect" not in line] == []


def test_capabilities_added_since_the_project_version_are_named_and_never_added_unasked():
    text = SKILL.read_text(encoding="utf-8")

    assert "new_capabilities" in text
    assert "--with <id>" in text
    assert "none by default" in text


def test_the_retired_block_refresh_skill_is_not_named():
    text = SKILL.read_text(encoding="utf-8")

    assert "refresh-claude-blocks" not in text
    assert "refresh_claude_blocks" not in text
