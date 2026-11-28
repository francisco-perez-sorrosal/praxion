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
    LinkVerdict,
    PraxionSymlink,
    PraxionWrapperFile,
    classify_hook_slot,
    has_marker,
    judge_link,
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


@pytest.mark.parametrize(
    ("target", "verdict"),
    [
        (
            f"/home/me/.claude/plugins/cache/owner/praxion/0.70.0/scripts/{FINALIZE_DISPATCHER}",
            "repair",
        ),
        (
            f"/home/me/.claude/plugins/cache/owner/praxion/0.5.0/scripts/{FINALIZE_DISPATCHER}",
            "repair",
        ),
        (f"/home/me/dev/praxion/scripts/{FINALIZE_DISPATCHER}", "repair"),
        (f"../../scripts/{FINALIZE_DISPATCHER}", "repair"),
        ("/usr/local/bin/lefthook", "foreign"),
        ("/home/me/.claude/plugins/cache/o/praxion/0.1.0/scripts/other.sh", "foreign"),
    ],
    ids=[
        "link-into-the-current-cache",
        "link-into-an-older-cache",
        "link-to-a-self-hosted-checkout",
        "relative-link",
        "link-to-another-file",
        "cache-link-to-another-file",
    ],
)
def test_a_link_is_praxions_to_repair_exactly_when_its_target_is_named_for_the_dispatcher(
    target, verdict
):
    assert judge_link(target) == LinkVerdict(verdict)


@pytest.mark.parametrize(
    "relative_target",
    [
        f"plugins/cache/o/praxion/0.70.0/scripts/{FINALIZE_DISPATCHER}",
        f"dev/praxion/scripts/{FINALIZE_DISPATCHER}",
    ],
    ids=["into-a-cache", "to-a-self-hosted-checkout"],
)
@pytest.mark.parametrize("exists", [True, False], ids=["live", "dangling"])
def test_the_writers_reading_of_a_dispatcher_link_is_praxions_live_or_dangling(
    hooks_dir, relative_target, exists
):
    target = hooks_dir.parent / "world" / relative_target
    if exists:
        target.parent.mkdir(parents=True)
        target.write_text("#!/bin/sh\n")
    (hooks_dir / "post-merge").symlink_to(target)

    assert classify_hook_slot(hooks_dir, "post-merge") == PraxionSymlink()


def test_a_live_link_to_another_file_is_somebody_elses(hooks_dir):
    elsewhere = hooks_dir.parent / "elsewhere"
    elsewhere.write_text(TEAMS_HOOK)
    (hooks_dir / "post-merge").symlink_to(elsewhere)

    assert isinstance(classify_hook_slot(hooks_dir, "post-merge"), ForeignOccupied)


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
