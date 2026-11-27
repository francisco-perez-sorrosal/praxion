"""Unit tests for the pure half of `_project_snapshot.py`: the readings of text that decide what a
surface's place in a repository holds, and the shape of the snapshot value.

Nothing here touches the filesystem or a real git: the failure paths of the git boundary are driven
with a stand-in for `run_git`, and the reads themselves are tested in
`test__project_snapshot_worldread.py`.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from types import MappingProxyType

import _project_snapshot as snapshot
import pytest
from _git_runner import GitUnavailableError
from _project_stamp import NOT_RECORDED, LegacyStamp
from _state_repo import InRepo

BLOCK = "## Agent Pipeline\n\nUse the pipeline.\n"


def test_digests_are_sha256_and_agree_between_bytes_and_text():
    assert snapshot.bytes_digest(b"abc") == hashlib.sha256(b"abc").hexdigest()
    assert snapshot.text_digest("héllo") == snapshot.bytes_digest("héllo".encode())


def test_a_block_is_identified_by_its_normalized_body_up_to_the_next_heading():
    plain = f"# Title\n\nintro\n\n{BLOCK}\n## Next\n\nother\n"
    padded = f"{BLOCK.replace('pipeline.', 'pipeline.   ')}\n\n\n## Next\n"

    assert snapshot.block_digest(plain, "## Agent Pipeline") == snapshot.block_digest(
        padded, "## Agent Pipeline"
    )


def test_a_block_whose_body_differs_has_another_digest():
    edited = BLOCK.replace("Use", "Skip")

    assert snapshot.block_digest(edited, "## Agent Pipeline") != snapshot.block_digest(
        BLOCK, "## Agent Pipeline"
    )


def test_a_block_that_is_not_in_the_text_has_no_digest():
    assert snapshot.block_digest("# Title\n\n## Other\n", "## Agent Pipeline") is None


def test_a_table_header_region_is_the_files_first_table_line_without_trailing_space():
    text = "# Ledger\n\n| id | status |   \n|---|---|\n| td-1 | open |\n"

    assert snapshot.declared_region(text, "| id | status |") == "| id | status |"


def test_a_table_header_region_follows_a_header_an_older_release_wrote():
    text = "| id | status | owner |\n|---|---|---|\n"

    assert snapshot.declared_region(text, "| id | status |") == "| id | status | owner |"


def test_a_file_with_no_table_has_no_table_header_region():
    assert snapshot.declared_region("# Ledger\n\nprose only\n", "| id | status |") is None


def test_a_label_region_is_its_own_text_when_a_line_begins_with_it():
    label = "**Blind classification begins**:"

    assert snapshot.declared_region(f"intro\n{label} 2026-01-01\n", label) == label
    assert snapshot.declared_region(f"intro\nsee {label} elsewhere\n", label) is None


def test_present_lines_reports_only_the_wanted_lines_found_ignoring_surrounding_space():
    text = "node_modules/\n  .ai-work/  \n\nuser-line\n"

    assert snapshot.present_lines(text, [".ai-work/", ".ai-state/x", "node_modules/"]) == {
        ".ai-work/",
        "node_modules/",
    }


def test_a_json_pointer_reaches_an_array_through_escaped_keys():
    text = '{"a/b": {"c~d": ["x", 3, "y"]}}'

    assert snapshot.json_array_at(text, "/a~1b/c~0d") == ["x", "y"]


def test_a_json_pointer_to_a_missing_key_is_an_empty_array():
    assert snapshot.json_array_at('{"permissions": {}}', "/permissions/allow") == []


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("not json", "Expecting value"),
        ('{"permissions": {"allow": "Read"}}', "is not an array"),
        ('{"permissions": ["x"]}', "not an object"),
    ],
    ids=["not-json", "not-an-array", "not-an-object"],
)
def test_a_document_that_cannot_hold_the_array_is_refused(text, reason):
    with pytest.raises(ValueError, match=reason):
        snapshot.json_array_at(text, "/permissions/allow")


def test_a_hook_block_counts_only_when_opened_and_closed():
    text = (
        "#!/bin/sh\n"
        "# >>> praxion:quality >>>\nruff\n# <<< praxion:quality <<<\n"
        "# >>> praxion:arch >>>\ncheck\n"
        "# >>> praxion:tests >>>\npytest\n# <<< praxion:tests <<<\n"
    )

    assert snapshot.marked_blocks(text) == {"quality", "tests"}


def test_a_closing_marker_must_name_the_block_it_closes():
    text = "# >>> praxion:quality >>>\nx\n# <<< praxion:tests <<<\n"

    assert snapshot.marked_blocks(text) == frozenset()


def test_porcelain_lists_each_changed_tracked_path():
    output = " M scripts/a.py\0M  docs/b.md\0AM new.txt\0"

    assert snapshot.parse_porcelain_z(output) == {"scripts/a.py", "docs/b.md", "new.txt"}


def test_porcelain_lists_both_ends_of_a_rename_and_a_copy():
    output = "R  new name.txt\0old name.txt\0 M other.py\0C  copy.txt\0source.txt\0"

    assert snapshot.parse_porcelain_z(output) == {
        "new name.txt",
        "old name.txt",
        "other.py",
        "copy.txt",
        "source.txt",
    }


def test_a_clean_tree_has_no_changed_paths():
    assert snapshot.parse_porcelain_z("") == frozenset()


GATE = "praxion-pre-commit-gate"
MARKED = "#!/usr/bin/env bash\n# praxion-hook-wrapper v1\n"


@pytest.mark.parametrize(
    ("text", "name", "gate_present", "expected"),
    [
        ("#!/bin/sh\nnpx lint-staged\n", "pre-commit", True, None),
        (
            MARKED + f'bash "$(dirname "$0")/{GATE}"\n',
            "pre-commit",
            True,
            snapshot.WrapperChain.INTACT,
        ),
        (
            MARKED + f'bash "$(dirname "$0")/{GATE}"\n',
            "pre-commit",
            False,
            snapshot.WrapperChain.BEHIND,
        ),
        (
            MARKED + 'bash "/p/scripts/assets/praxion-precommit-hook.sh.tmpl"\n',
            "pre-commit",
            True,
            snapshot.WrapperChain.BEHIND,
        ),
        (MARKED + "echo nothing\n", "pre-commit", True, snapshot.WrapperChain.BEHIND),
        (
            MARKED + '( . "/p/scripts/git-finalize-hook.sh" "$@" )\n',
            "post-merge",
            False,
            snapshot.WrapperChain.INTACT,
        ),
        (MARKED + "echo nothing\n", "post-merge", False, snapshot.WrapperChain.BEHIND),
    ],
    ids=[
        "a-users-hook",
        "commit-gate-beside-its-gate-file",
        "commit-gate-with-its-gate-file-gone",
        "commit-gate-before-the-composed-gate",
        "commit-gate-without-a-chain-call",
        "finalize-hook-sourcing-the-dispatcher",
        "finalize-hook-without-a-chain-call",
    ],
)
def test_a_wrapper_is_read_by_the_chain_call_it_still_makes(text, name, gate_present, expected):
    assert snapshot.read_wrapper(text, name, gate_file_present=gate_present) == expected


def test_only_a_file_can_be_a_wrapper():
    with pytest.raises(ValueError, match="^only a file can be a chaining wrapper$"):
        snapshot.HookSlotReading(snapshot.SlotKind.OTHER, wrapper=snapshot.WrapperChain.INTACT)


def test_a_link_that_leads_nowhere_reads_as_an_unusable_slot_that_still_names_its_target(tmp_path):
    (tmp_path / "post-merge").symlink_to(tmp_path / "gone" / "git-finalize-hook.sh")

    reading = snapshot._read_hook_slot(tmp_path, "post-merge")

    assert reading == snapshot.HookSlotReading(
        snapshot.SlotKind.OTHER, symlink_target=str(tmp_path / "gone" / "git-finalize-hook.sh")
    )


def test_a_live_link_reads_as_a_file_that_names_its_target(tmp_path):
    target = tmp_path / "git-finalize-hook.sh"
    target.write_text("#!/bin/sh\n")
    (tmp_path / "post-merge").symlink_to(target)

    reading = snapshot._read_hook_slot(tmp_path, "post-merge")

    assert (reading.kind, reading.symlink_target) == (snapshot.SlotKind.FILE, str(target))


def test_a_directory_in_a_slot_names_no_target(tmp_path):
    (tmp_path / "post-merge").mkdir()

    assert snapshot._read_hook_slot(tmp_path, "post-merge").symlink_target is None


def test_a_hook_slot_has_a_digest_exactly_when_it_holds_a_file():
    message = "^a hook slot has a digest exactly when it holds a file$"
    with pytest.raises(ValueError, match=message):
        snapshot.HookSlotReading(snapshot.SlotKind.FILE)
    with pytest.raises(ValueError, match=message):
        snapshot.HookSlotReading(snapshot.SlotKind.ABSENT, digest="a" * 64)


def test_only_a_file_can_carry_marked_blocks():
    with pytest.raises(ValueError, match="^only a file can carry marked blocks$"):
        snapshot.HookSlotReading(snapshot.SlotKind.OTHER, blocks=frozenset({"quality"}))


def test_a_hook_directory_holds_its_slots_read_only():
    directory = snapshot.HookDirectory(
        Path("/hooks"), None, {"pre-commit": snapshot.HookSlotReading(snapshot.SlotKind.ABSENT)}
    )

    assert isinstance(directory.slots, MappingProxyType)


def test_a_rename_in_the_working_tree_column_lists_both_paths():
    assert snapshot.parse_porcelain_z(" R new.txt\0old.txt\0") == {"new.txt", "old.txt"}


def test_a_rename_record_cut_short_lists_only_the_path_it_has():
    assert snapshot.parse_porcelain_z("R  new.txt\0") == {"new.txt"}


def test_an_unknown_policy_variant_is_refused_not_skipped():
    with pytest.raises(AssertionError, match="^unhandled case: <object object at "):
        snapshot._read_surface(Path("/project"), object())  # type: ignore[arg-type]


# --- a git that fails -------------------------------------------------------------------------


class _FakeGit:
    """Stands in for `run_git`, the boundary: answers each command with a canned process."""

    def __init__(self, returncode: int, stderr: str = "boom") -> None:
        self.answer = subprocess.CompletedProcess([], returncode, stdout="", stderr=stderr)

    def __call__(self, root, *args, **options):
        return self.answer


def test_git_failing_to_run_is_reported_with_its_own_message(monkeypatch):
    def unavailable(root, *args, **options):
        raise GitUnavailableError("git went away")

    monkeypatch.setattr(snapshot, "run_git", unavailable)

    with pytest.raises(snapshot.GitFailed) as failed:
        snapshot._git(Path("/project"), "status")

    assert (failed.value.cause, str(failed.value)) == ("git went away", "git went away")


def test_a_status_that_fails_names_the_repository_and_gits_complaint(monkeypatch):
    monkeypatch.setattr(snapshot, "run_git", _FakeGit(128, "fatal: broken index"))

    with pytest.raises(snapshot.GitFailed) as failed:
        snapshot._dirty_tracked_paths(Path("/project"))

    assert failed.value.cause == "git status failed in /project: fatal: broken index"


def test_a_common_directory_git_cannot_name_is_reported(monkeypatch):
    monkeypatch.setattr(snapshot, "run_git", _FakeGit(128))

    with pytest.raises(snapshot.GitFailed) as failed:
        snapshot._hooks_directory(Path("/project"), None)

    assert failed.value.cause == "git could not name the common directory of /project"


def test_a_config_read_that_fails_is_unreadable_with_gits_complaint(monkeypatch):
    monkeypatch.setattr(snapshot, "run_git", _FakeGit(128, " bad config line "))

    reading = snapshot._read_config(Path("/project"), "merge.driver.x")

    assert reading == snapshot.Unreadable("git config merge.driver.x failed: bad config line")


def _snapshot(**changes) -> snapshot.ProjectSnapshot:
    fields = {
        "root": Path("/project"),
        "is_praxion_checkout": False,
        "placement": InRepo(
            project_root=Path("/project"),
            state_dir=Path("/project/.ai-state"),
            state_git_root=Path("/project"),
        ),
        "stamp": None,
        "surfaces": {},
        "hooks": snapshot.HookDirectory(Path("/project/.git/hooks"), None, {}),
        "dirty_tracked_paths": frozenset(),
    }
    return snapshot.ProjectSnapshot(**{**fields, **changes})


@pytest.mark.parametrize(
    ("changes", "kind"),
    [
        ({}, snapshot.Kind.UNMANAGED),
        ({"stamp": LegacyStamp(NOT_RECORDED)}, snapshot.Kind.MANAGED),
        ({"is_praxion_checkout": True}, snapshot.Kind.PLUGIN_SOURCE),
        (
            {"is_praxion_checkout": True, "stamp": LegacyStamp(NOT_RECORDED)},
            snapshot.Kind.PLUGIN_SOURCE,
        ),
    ],
    ids=["unmanaged", "managed", "plugin-source", "plugin-source-wins"],
)
def test_the_kind_follows_the_checkout_and_then_the_stamp(changes, kind):
    assert _snapshot(**changes).kind is kind


def test_a_snapshot_holds_its_readings_read_only():
    taken = _snapshot(surfaces={"gitignore": snapshot.Missing()})

    assert isinstance(taken.surfaces, MappingProxyType)
    with pytest.raises(TypeError):
        taken.surfaces["gitignore"] = snapshot.Missing()  # type: ignore[index]


def test_a_snapshot_cannot_be_changed_after_it_is_gathered():
    with pytest.raises(AttributeError):
        _snapshot().root = Path("/elsewhere")  # type: ignore[misc]
