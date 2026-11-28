"""The shape of `/onboard-project`: a thin judgment layer over `praxion-project`.

The tool owns every contract surface; the skill asks the questions, tells the person what will sit
beside what they already have, hands the answers to the tool and writes the content a model
writes. These tests pin what keeps it thin: its length, its permissions, where its load-bearing
rules sit, that it names no contract literal and preselects from the tool's own derivation, and
that its references stay one hop deep.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from _project_answers import SELECTABLE_CAPABILITIES  # noqa: E402
from _project_contract import load_contract  # noqa: E402
from _project_detect import FOREIGN_MARKERS, FOREIGN_UNTIL_SET_UP  # noqa: E402

SKILL_DIR = REPO_ROOT / "skills" / "onboard-project"
SKILL = SKILL_DIR / "SKILL.md"
REFERENCES = ("model-written-content.md", "architecture-baseline.md", "capability-guide.md")
TOOL_RULE = "Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/praxion-project *)"
MODEL_TOOLS = {"Write", "Edit", "Task"}
GOTCHAS_WINDOW = 60
# Paths a model legitimately reads and writes around the tool, so naming them is not a contract
# literal: the instruction file the blocks sit in, and the record's directory.
MODEL_OWNED = {"CLAUDE.md", ".ai-state"}


def _split_frontmatter(text: str) -> tuple[dict, str]:
    _, front, body = text.split("---\n", 2)
    return yaml.safe_load(front), body


def _contract_literals() -> set[str]:
    """Every path, fence heading, hook name and git key the contract's rows install."""
    literals: set[str] = set()
    for surface in load_contract(REPO_ROOT).surfaces:
        for attribute in ("path", "fence_id", "key", "name"):
            value = getattr(surface.policy, attribute, None)
            if isinstance(value, str):
                literals.add(value)
    # A bare word such as a header title is ordinary prose, not a literal a reader could copy.
    return {lit for lit in literals if re.search(r"[./#-]", lit)} - MODEL_OWNED


def _names(literal: str, text: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(literal)}(?![\w-])", text) is not None


def test_the_skill_is_a_short_judgment_layer():
    lines = SKILL.read_text(encoding="utf-8").splitlines()

    assert 90 <= len(lines) <= 160


def test_the_skill_is_user_only_reads_arguments_by_placeholder_and_asks_for_least_privilege():
    front, body = _split_frontmatter(SKILL.read_text(encoding="utf-8"))

    assert front["disable-model-invocation"] is True
    assert "arguments" not in front
    assert "$ARGUMENTS" in body
    assert "\n" not in front["description"].strip()
    tools = front["allowed-tools"]
    assert TOOL_RULE in tools
    assert not [t for t in tools if t.startswith("Bash") and t != TOOL_RULE]
    assert {"Read", "AskUserQuestion"} <= set(tools)
    assert set(tools) <= {TOOL_RULE, "Read", "AskUserQuestion"} | MODEL_TOOLS


def test_the_gotchas_lead_the_skill():
    headings = re.findall(r"^## (.+)$", SKILL.read_text(encoding="utf-8"), flags=re.MULTILINE)

    assert headings[0].lower().startswith("gotchas")


@pytest.mark.parametrize(
    "rule", ["--expect", "only writer", "never reported as current or missing", "$ARGUMENTS"]
)
def test_a_load_bearing_rule_sits_in_the_first_sixty_lines(rule):
    opening = "\n".join(SKILL.read_text(encoding="utf-8").splitlines()[:GOTCHAS_WINDOW])

    assert rule in opening


def test_the_skill_names_no_contract_literal():
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (SKILL, *(SKILL_DIR / "references" / name for name in REFERENCES))
    )

    assert sorted(lit for lit in _contract_literals() if _names(lit, text)) == []


def test_the_references_are_the_three_one_hop_pages():
    text = SKILL.read_text(encoding="utf-8")
    linked = set(re.findall(r"\]\(references/([\w-]+\.md)\)", text))

    assert linked == set(REFERENCES)


@pytest.mark.parametrize("name", REFERENCES)
def test_a_reference_is_of_the_right_size_and_links_nowhere_but_back(name):
    page = (SKILL_DIR / "references" / name).read_text(encoding="utf-8")
    links = set(re.findall(r"\]\(([^)]+)\)", page))

    assert 40 <= len(page.splitlines()) <= 100
    assert links <= {"../SKILL.md"}


def test_the_capability_guide_covers_every_selectable_capability_and_defers_to_the_plan():
    guide = (SKILL_DIR / "references" / "capability-guide.md").read_text(encoding="utf-8")
    skill = SKILL.read_text(encoding="utf-8")

    assert [c.value for c in SELECTABLE_CAPABILITIES if f"`{c.value}`" not in guide] == []
    assert "plan --json" in skill
    assert "answers.capabilities" in skill


def test_the_guide_says_how_praxion_sits_beside_each_thing_the_tool_detects_as_foreign():
    guide = (SKILL_DIR / "references" / "capability-guide.md").read_text(encoding="utf-8")
    detected = [name for name, _ in (*FOREIGN_MARKERS, *FOREIGN_UNTIL_SET_UP)] + ["core.hooksPath"]

    assert [name for name in detected if f"`{name}`" not in guide] == []


@pytest.mark.parametrize(
    "step", ["gh secret set CLAUDE_CODE_OAUTH_TOKEN", "gh secret set CURSOR_API_KEY", "allowlist"]
)
def test_a_next_step_a_ci_apply_leaves_to_the_person_is_told(step):
    guide = (SKILL_DIR / "references" / "capability-guide.md").read_text(encoding="utf-8")

    assert step in guide


def test_every_apply_the_person_could_preview_carries_the_digest_they_saw():
    lines = SKILL.read_text(encoding="utf-8").splitlines()
    applying = [line for line in lines if re.search(r"praxion-project apply .*--json", line)]
    without_digest = [
        line for line in applying if "--expect" not in line and "--restore-record" not in line
    ]

    assert applying
    assert without_digest == []


def _verdict_rows(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("| ")][2:]


def test_a_promote_argument_is_decided_before_a_current_verdict_can_stop_the_run():
    rows = _verdict_rows(SKILL.read_text(encoding="utf-8"))
    promote = next(i for i, row in enumerate(rows) if "`promote`" in row)
    current = next(i for i, row in enumerate(rows) if row.startswith("| `current`"))

    assert promote < current


def test_an_incomplete_setup_asks_only_what_the_record_leaves_unanswered():
    text = SKILL.read_text(encoding="utf-8")
    row = next(r for r in _verdict_rows(text) if "`incomplete`" in r)

    assert "Ask the same questions" not in text
    assert "answers" in row
    assert "status --json" in row


def test_a_new_project_takes_its_capability_defaults_from_init_and_is_asked_no_placement():
    text = SKILL.read_text(encoding="utf-8")
    capabilities = next(line for line in text.splitlines() if "**Capabilities**" in line)
    placement = next(line for line in text.splitlines() if "**Placement**" in line)

    assert "`init`" in capabilities
    assert "--profile" in capabilities
    assert "never for a new project" in placement
