"""The `CLAUDE.md` blocks a project is brought to: one writer, idempotent, and held only where chosen.

Onboarding once taught two block-append mechanisms and a guard kept the second from growing back.
The contract now has one: every block is a `ManagedBlock` row, written by the production writer
and judged by the classifier. These tests apply the rows to a scratch repository under `tmp_path`
and read `CLAUDE.md` back, so they hold whichever caller drives the writer.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

# The four blocks every project holds, whatever it chose: the unconditional core.
CORE_BLOCK_HEADINGS = (
    "## Agent Pipeline",
    "## Compaction Guidance",
    "## Behavioral Contract",
    "## Praxion Process",
)
TESTING_HEADING = "## Testing"
INSTRUCTION_FILE = "CLAUDE.md"


def _block_rows_for(capabilities: frozenset[c.Capability]) -> tuple[c.SurfaceSpec, ...]:
    answers = c.Answers(c.Mode.FULL, c.Placement.IN_REPO, capabilities)
    return tuple(
        spec for spec in c.committed_rows(answers) if isinstance(spec.policy, c.ManagedBlock)
    )


def _headings(tree: Path) -> list[str]:
    text = (tree / INSTRUCTION_FILE).read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line.startswith("## ")]


@pytest.fixture
def core_blocks_applied(tmp_path: Path) -> Path:
    tree = c.bare_repo(tmp_path / "project")
    c.apply_rows(_block_rows_for(frozenset({c.Capability.CORE})), tree)
    return tree


def test_a_project_that_chose_only_the_core_holds_the_four_core_blocks(core_blocks_applied):
    assert set(CORE_BLOCK_HEADINGS) <= set(_headings(core_blocks_applied))


def test_applying_the_blocks_again_changes_nothing_and_leaves_one_copy_of_each(core_blocks_applied):
    rows = _block_rows_for(frozenset({c.Capability.CORE}))

    changed = c.apply_rows(rows, core_blocks_applied)

    assert changed == ()
    held = _headings(core_blocks_applied)
    assert [held.count(heading) for heading in CORE_BLOCK_HEADINGS] == [1, 1, 1, 1]


def test_the_testing_block_is_absent_until_the_tests_capability_is_chosen(core_blocks_applied):
    assert TESTING_HEADING not in _headings(core_blocks_applied)


def test_the_testing_block_is_added_once_the_tests_capability_is_chosen(core_blocks_applied):
    chosen = frozenset({c.Capability.CORE, c.Capability.TESTS})

    c.apply_rows(_block_rows_for(chosen), core_blocks_applied)

    assert _headings(core_blocks_applied).count(TESTING_HEADING) == 1
