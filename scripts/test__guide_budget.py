"""The on-touch reading of directory guides: which guides, what each costs, how it is shaped.

The counter and the `git ls-files` answer are injected, so nothing here starts a process.
"""

from __future__ import annotations

import dataclasses
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _guide_budget as gb  # noqa: E402
from _git_runner import GitUnavailableError  # noqa: E402

BASIS = "estimate (bytes / 3.6)"
RULER = "claude-sonnet-5-5"


def ls_files(*paths: str) -> str:
    return "".join(path + "\0" for path in paths)


def answer(stdout: str = "", returncode: int = 0, stderr: str = ""):
    return lambda root, *args: SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def by_length(text: str) -> int:
    return len(text)


# -- Which paths are guides ---------------------------------------------------------------


def test_select_keeps_guides_below_the_root_sorted():
    listing = ls_files("z/CLAUDE.md", "a/b/CLAUDE.md", "a/CLAUDE.md")

    assert gb.select_guides(listing) == ("a/CLAUDE.md", "a/b/CLAUDE.md", "z/CLAUDE.md")


def test_select_leaves_out_the_root_guide():
    assert gb.select_guides(ls_files("CLAUDE.md", "docs/CLAUDE.md")) == ("docs/CLAUDE.md",)


@pytest.mark.parametrize(
    "path",
    ["docs/README.md", "docs/CLAUDE.md.tmpl", "docs/NOT_CLAUDE.md", "docs/claude.md", "docs/"],
)
def test_select_leaves_out_a_path_whose_basename_is_not_exactly_claude_md(path):
    assert gb.select_guides(ls_files(path)) == ()


def test_select_reads_an_empty_listing_as_no_guides():
    assert gb.select_guides("") == ()


def test_guide_paths_asks_git_for_the_null_separated_tracked_files(tmp_path):
    asked = []

    def run(root, *args):
        asked.append((root, args))
        return SimpleNamespace(returncode=0, stdout=ls_files("a/CLAUDE.md"), stderr="")

    assert gb.guide_paths(tmp_path, run) == ("a/CLAUDE.md",)
    assert asked == [(tmp_path, ("ls-files", "-z"))]


def test_guide_paths_says_why_when_git_exits_non_zero(tmp_path):
    run = answer(ls_files("a/CLAUDE.md"), returncode=128, stderr="fatal: dubious ownership\nhint\n")

    assert gb.guide_paths(tmp_path, run) == gb.NotListed(
        "git ls-files exited 128: fatal: dubious ownership"
    )


def test_guide_paths_says_why_when_git_cannot_run(tmp_path):
    def run(root, *args):
        raise GitUnavailableError("git is not installed")

    assert gb.guide_paths(tmp_path, run) == gb.NotListed("git could not run: git is not installed")


def test_a_repository_with_no_guide_is_listed_empty_not_unlisted(tmp_path):
    assert gb.guide_paths(tmp_path, answer(ls_files("README.md"))) == ()


def test_read_on_touch_reads_the_guides_git_names_in_the_repository_it_was_given(tmp_path):
    write(tmp_path, "docs/CLAUDE.md", "abc")
    asked_in = []

    def run(root, *args):
        asked_in.append(root)
        return SimpleNamespace(returncode=0, stdout=ls_files("CLAUDE.md", "docs/CLAUDE.md"))

    readings = gb.read_on_touch(tmp_path, by_length, BASIS, RULER, run)

    assert (readings, asked_in) == ((gb.Read("docs/CLAUDE.md", 3, 3, BASIS, RULER),), [tmp_path])


def test_read_on_touch_hands_back_the_reason_when_git_could_not_list(tmp_path):
    readings = gb.read_on_touch(tmp_path, by_length, BASIS, None, answer(returncode=128))

    assert readings == gb.NotListed("git ls-files exited 128: ")


# -- What each guide costs ----------------------------------------------------------------


def write(root: Path, relative: str, text: str) -> None:
    (root / relative).parent.mkdir(parents=True, exist_ok=True)
    (root / relative).write_text(text, encoding="utf-8")


def test_read_gives_bytes_tokens_basis_and_ruler(tmp_path):
    write(tmp_path, "docs/CLAUDE.md", "héllo\n")

    (reading,) = gb.read_guides(tmp_path, ["docs/CLAUDE.md"], by_length, BASIS, RULER)

    assert reading == gb.Read("docs/CLAUDE.md", 7, 6, BASIS, RULER)


def test_read_counts_a_guide_with_invalid_utf8_on_its_replacement_characters(tmp_path):
    (tmp_path / "CLAUDE.md").write_bytes(b"\xff\xfe")
    seen = []

    def counter(text: str) -> int:
        seen.append(text)
        return 1

    (reading,) = gb.read_guides(tmp_path, ["CLAUDE.md"], counter, BASIS, None)

    assert (seen, reading.bytes) == (["��"], 2)


def test_read_counts_tokens_on_the_text_the_counter_is_given(tmp_path):
    write(tmp_path, "docs/CLAUDE.md", "abc")
    seen = []

    def counter(text: str) -> int:
        seen.append(text)
        return 42

    (reading,) = gb.read_guides(tmp_path, ["docs/CLAUDE.md"], counter, BASIS, None)

    assert (seen, reading.tokens, reading.ruler) == (["abc"], 42, None)


def test_read_sorts_by_path_whatever_the_order_given(tmp_path):
    for relative in ("b/CLAUDE.md", "a/CLAUDE.md"):
        write(tmp_path, relative, "x")

    readings = gb.read_guides(tmp_path, ["b/CLAUDE.md", "a/CLAUDE.md"], by_length, BASIS, None)

    assert [r.path for r in readings] == ["a/CLAUDE.md", "b/CLAUDE.md"]


def test_read_names_a_missing_guide_with_its_reason_and_reads_the_rest(tmp_path):
    write(tmp_path, "b/CLAUDE.md", "x")

    gone, kept = gb.read_guides(tmp_path, ["a/CLAUDE.md", "b/CLAUDE.md"], by_length, BASIS, None)

    assert gone == gb.Unreadable("a/CLAUDE.md", "No such file or directory")
    assert isinstance(kept, gb.Read)


@pytest.mark.skipif(os.geteuid() == 0, reason="a root process reads a file whatever its mode")
def test_read_names_a_guide_it_may_not_read(tmp_path):
    write(tmp_path, "locked/CLAUDE.md", "x")
    guide = tmp_path / "locked" / "CLAUDE.md"
    guide.chmod(0o000)
    try:
        (reading,) = gb.read_guides(tmp_path, ["locked/CLAUDE.md"], by_length, BASIS, None)
    finally:
        guide.chmod(0o644)

    assert reading == gb.Unreadable("locked/CLAUDE.md", "Permission denied")


def test_read_makes_a_guide_unreadable_when_the_counter_fails(tmp_path):
    write(tmp_path, "docs/CLAUDE.md", "x")

    def counter(text: str) -> int:
        raise OSError("the token-count request failed")

    (reading,) = gb.read_guides(tmp_path, ["docs/CLAUDE.md"], counter, BASIS, RULER)

    assert reading == gb.Unreadable("docs/CLAUDE.md", "the token-count request failed")


def test_read_lets_a_counter_bug_surface(tmp_path):
    write(tmp_path, "docs/CLAUDE.md", "x")

    def counter(text: str) -> int:
        raise ZeroDivisionError

    with pytest.raises(ZeroDivisionError):
        gb.read_guides(tmp_path, ["docs/CLAUDE.md"], counter, BASIS, None)


def test_readings_are_frozen():
    reading = gb.Read("a/CLAUDE.md", 1, 1, BASIS, None)

    with pytest.raises(dataclasses.FrozenInstanceError):
        reading.tokens = 2  # type: ignore[misc]


# -- The shapes the report carries ----------------------------------------------------------


def test_json_carries_basis_ruler_and_each_guide():
    readings = (
        gb.Read("a/CLAUDE.md", 10, 3, BASIS, RULER),
        gb.Unreadable("b/CLAUDE.md", "Permission denied"),
    )

    assert gb.to_json(readings, BASIS, RULER) == {
        "basis": BASIS,
        "ruler": RULER,
        "guides": [
            {"path": "a/CLAUDE.md", "bytes": 10, "tokens": 3},
            {"path": "b/CLAUDE.md", "reason": "Permission denied"},
        ],
    }


def test_json_of_no_guides_is_an_empty_list_with_the_basis():
    assert gb.to_json((), BASIS, None) == {"basis": BASIS, "ruler": None, "guides": []}


def test_json_of_a_failed_listing_has_no_guides_and_the_reason():
    assert gb.to_json(gb.NotListed("git ls-files exited 128: x"), BASIS, None) == {
        "basis": BASIS,
        "ruler": None,
        "guides": [],
        "not_listed": "git ls-files exited 128: x",
    }


def test_json_of_no_guides_carries_no_not_listed_key():
    assert "not_listed" not in gb.to_json((), BASIS, None)


def test_text_line_of_a_failed_listing_says_not_listed_with_the_reason():
    assert gb.render_lines(gb.NotListed("git could not run: x")) == [
        "  on-touch: not listed — git could not run: x"
    ]


def test_text_line_names_path_bytes_tokens_and_basis():
    (line,) = gb.render_lines([gb.Read("a/CLAUDE.md", 1234, 56, BASIS, None)])

    assert line == f"  on-touch: a/CLAUDE.md — 1,234 bytes, 56 tokens ({BASIS})"


def test_text_line_names_the_ruler_after_the_basis_when_there_is_one():
    (line,) = gb.render_lines([gb.Read("a/CLAUDE.md", 5, 2, "tokenizer", RULER)])

    assert line == f"  on-touch: a/CLAUDE.md — 5 bytes, 2 tokens (tokenizer, {RULER})"


def test_text_line_of_an_unreadable_guide_gives_the_reason_and_no_figures():
    (line,) = gb.render_lines([gb.Unreadable("a/CLAUDE.md", "Permission denied")])

    assert line == "  on-touch: a/CLAUDE.md — unreadable: Permission denied"


def test_text_lines_keep_the_order_given():
    lines = gb.render_lines(
        [gb.Read("a/CLAUDE.md", 1, 1, BASIS, None), gb.Read("b/CLAUDE.md", 1, 1, BASIS, None)]
    )

    assert [line.split()[1] for line in lines] == ["a/CLAUDE.md", "b/CLAUDE.md"]
