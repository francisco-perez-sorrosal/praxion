"""Tests for `_hook_slots.py`: which hooks in a slot are Praxion's, read from plain files in a
tmp_path directory."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _contract_machinery import SHIM_NAME  # noqa: E402
from _hook_composition import FINALIZE_DISPATCHER, WRAPPER_MARKER  # noqa: E402
from _hook_slots import (  # noqa: E402
    PRECOMMIT_MARKER,
    Absent,
    ForeignOccupied,
    PraxionSymlink,
    PraxionWrapperFile,
    classify_hook_slot,
    has_marker,
    runs_through_shim,
)

TEAMS_HOOK = "#!/bin/sh\necho the team's own\n"


@pytest.fixture
def hooks_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "hooks"
    directory.mkdir()
    return directory


def _slot(hooks_dir: Path, text: str, name: str = "pre-commit") -> Path:
    slot = hooks_dir / name
    slot.write_text(text)
    return slot


def test_a_slot_with_nothing_in_it_is_absent(hooks_dir):
    assert classify_hook_slot(hooks_dir, "pre-commit") == Absent()


@pytest.mark.parametrize(
    ("text", "state"),
    [
        (f"#!/bin/sh\n# {WRAPPER_MARKER}\n", PraxionWrapperFile),
        (f"#!/bin/sh\n# {PRECOMMIT_MARKER}\n", PraxionSymlink),
        (f"#!/bin/sh\nexec {SHIM_NAME} {FINALIZE_DISPATCHER}\n", PraxionSymlink),
        (TEAMS_HOOK, ForeignOccupied),
    ],
    ids=["chaining-wrapper", "commit-gate", "finalize-hook-through-the-shim", "the-teams-hook"],
)
def test_a_file_is_praxions_by_the_marker_in_its_head(hooks_dir, text, state):
    _slot(hooks_dir, text)

    assert isinstance(classify_hook_slot(hooks_dir, "pre-commit"), state)


def test_a_marker_below_the_head_of_the_file_does_not_count(hooks_dir):
    slot = _slot(hooks_dir, "echo team\n" * 40 + f"# {WRAPPER_MARKER}\n")

    assert not has_marker(slot, WRAPPER_MARKER)


def test_a_copy_of_a_hook_an_earlier_release_wrote_is_praxions_and_an_edited_one_is_not(hooks_dir):
    slot = _slot(hooks_dir, "#!/bin/sh\n# written by an earlier release\n")
    past = frozenset({hashlib.sha256(slot.read_bytes()).hexdigest()})

    assert classify_hook_slot(hooks_dir, "pre-commit", past) == PraxionSymlink()
    slot.write_text(slot.read_text() + "echo edited\n")
    assert classify_hook_slot(hooks_dir, "pre-commit", past) == ForeignOccupied(slot)


def test_a_link_to_the_finalize_dispatcher_is_praxions_and_any_other_link_is_not(hooks_dir):
    dispatcher = hooks_dir.parent / FINALIZE_DISPATCHER
    dispatcher.write_text("#!/bin/sh\n")
    elsewhere = hooks_dir.parent / "elsewhere"
    elsewhere.write_text(TEAMS_HOOK)
    (hooks_dir / "post-merge").symlink_to(dispatcher)
    (hooks_dir / "post-commit").symlink_to(elsewhere)

    assert classify_hook_slot(hooks_dir, "post-merge") == PraxionSymlink()
    assert isinstance(classify_hook_slot(hooks_dir, "post-commit"), ForeignOccupied)


def test_a_dangling_link_and_a_directory_are_somebody_elses(hooks_dir):
    (hooks_dir / "post-merge").symlink_to(hooks_dir / "gone")
    (hooks_dir / "post-commit").mkdir()

    assert isinstance(classify_hook_slot(hooks_dir, "post-merge"), ForeignOccupied)
    assert isinstance(classify_hook_slot(hooks_dir, "post-commit"), ForeignOccupied)


def test_a_finalize_hook_runs_through_the_shim_only_when_its_head_says_so(hooks_dir):
    through = _slot(hooks_dir, f"#!/bin/sh\nexec {SHIM_NAME} {FINALIZE_DISPATCHER}\n", "post-merge")
    plain = _slot(hooks_dir, TEAMS_HOOK, "post-commit")

    assert runs_through_shim(through)
    assert not runs_through_shim(plain)
