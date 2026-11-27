"""The block of a top-level YAML key: what it bounds, and that replacing it leaves the rest alone."""

from __future__ import annotations

import pytest
from _yaml_key_block import key_block, replace_key_block, without_key_block

SHIPPED = "baseline:\n  - { name: a }\n  - { name: b }\n"
MIXED = (
    "# the team's own labels\nadditional:\n  - { name: mine }\n\n"
    "# Praxion's\nbaseline:\n  - { name: old }\n\n# tail\nextra: 1\n"
)


def test_the_block_runs_from_its_comments_to_its_last_non_blank_line() -> None:
    assert key_block(MIXED, "baseline") == "# Praxion's\nbaseline:\n  - { name: old }"


def test_a_missing_key_has_no_block() -> None:
    assert key_block(MIXED, "nothing") is None


@pytest.mark.parametrize("text", [SHIPPED, MIXED, "other: 1\n\n" + SHIPPED])
def test_replacing_a_block_with_its_own_text_changes_nothing(text: str) -> None:
    shipped = key_block(text, "baseline")
    assert shipped is not None

    assert replace_key_block(text, "baseline", shipped + "\n") == text


def test_the_last_block_keeps_the_files_final_newline_when_replaced() -> None:
    user = "additional: []\n\n" + SHIPPED
    assert replace_key_block(user, "baseline", SHIPPED) == user


def test_replacing_keeps_every_other_line_and_the_blank_lines_around_the_block() -> None:
    replaced = replace_key_block(MIXED, "baseline", SHIPPED)

    assert replaced == (
        "# the team's own labels\nadditional:\n  - { name: mine }\n\n"
        "baseline:\n  - { name: a }\n  - { name: b }\n\n# tail\nextra: 1\n"
    )


def test_a_file_without_the_key_gets_the_block_appended_after_a_blank_line() -> None:
    assert replace_key_block("additional: []\n", "baseline", SHIPPED) == (
        "additional: []\n\n" + SHIPPED
    )


def test_replacing_from_a_source_without_the_key_is_refused() -> None:
    with pytest.raises(ValueError, match="not found in the source"):
        replace_key_block(MIXED, "baseline", "other: 1\n")


def test_taking_a_block_out_leaves_the_rest() -> None:
    assert without_key_block(MIXED, "baseline") == (
        "# the team's own labels\nadditional:\n  - { name: mine }\n\n\n# tail\nextra: 1\n"
    )
