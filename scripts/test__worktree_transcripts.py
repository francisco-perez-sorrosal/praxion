"""Tests for `_worktree_transcripts.py`: which directories belong to a repository, and how their
rows merge. The listing of the projects root and the git output are injected, so no test runs a
subprocess or reads a real transcript."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _worktree_transcripts as wt  # noqa: E402

PROJECTS = Path("/home/u/.claude/projects")
PRIMARY_DIRECTORY = PROJECTS / "-work-praxion"
PRIMARY = Path("/work/praxion")


def _main(session: str, peak: int = 1) -> dict:
    return {"kind": "main", "session": session, "peak": peak}


def _spawn(session: str, agent_id: str, peak: int = 1) -> dict:
    return {"kind": "subagent", "session": session, "agent_id": agent_id, "peak": peak}


def _directory_of(checkout: Path) -> Path:
    return PROJECTS / str(checkout).replace("/", "-")


# -- the primary checkout, from git's common directory -----------------------------------------


def test_primary_checkout_reads_a_relative_common_directory_in_the_primary():
    assert wt.primary_checkout(".git", PRIMARY) == PRIMARY


def test_primary_checkout_reads_an_absolute_common_directory_inside_a_worktree():
    worktree = PRIMARY / ".claude" / "worktrees" / "live"

    assert wt.primary_checkout("/work/praxion/.git", worktree) == PRIMARY


def test_primary_checkout_refuses_a_common_directory_that_is_not_dot_git():
    with pytest.raises(wt.CombinedReadingError, match="/work/praxion.git"):
        wt.primary_checkout("/work/praxion.git", PRIMARY)


# -- which directories belong to the repository ------------------------------------------------


def test_directories_to_read_puts_the_primary_first_then_worktrees_in_name_order():
    names = [
        "-work-praxion--claude-worktrees-b",
        "-work-praxion",
        "-work-praxion--claude-worktrees-a",
    ]

    found = wt.directories_to_read(PRIMARY_DIRECTORY, names)

    assert found == [
        PRIMARY_DIRECTORY,
        PROJECTS / "-work-praxion--claude-worktrees-a",
        PROJECTS / "-work-praxion--claude-worktrees-b",
    ]


def test_directories_to_read_leaves_out_a_sibling_checkout_whose_name_extends_the_primarys():
    names = ["-work-praxion-other", "-work-praxion-other--claude-worktrees-x", "-work-prax"]

    assert wt.directories_to_read(PRIMARY_DIRECTORY, names) == [PRIMARY_DIRECTORY]


def test_directories_to_read_names_the_primary_even_when_it_has_no_directory_yet():
    assert wt.directories_to_read(PRIMARY_DIRECTORY, []) == [PRIMARY_DIRECTORY]


def test_directories_to_read_leaves_out_the_bare_prefix_with_no_worktree_name():
    names = ["-work-praxion--claude-worktrees"]

    assert wt.directories_to_read(PRIMARY_DIRECTORY, names) == [PRIMARY_DIRECTORY]


# -- one row per session and per spawn, the first directory winning ----------------------------


def test_merge_rows_keeps_the_first_main_row_of_a_session_found_in_two_directories():
    merged = wt.merge_rows([[_main("s1", peak=10)], [_main("s1", peak=99), _main("s2")]])

    assert [(row["session"], row["peak"]) for row in merged] == [("s1", 10), ("s2", 1)]


def test_merge_rows_keeps_the_first_row_of_a_spawn_found_in_two_directories():
    merged = wt.merge_rows([[_spawn("s1", "a1", peak=10)], [_spawn("s1", "a1", peak=99)]])

    assert [row["peak"] for row in merged] == [10]


def test_merge_rows_counts_one_agent_id_in_two_sessions_twice():
    merged = wt.merge_rows([[_spawn("s1", "a1")], [_spawn("s2", "a1")]])

    assert len(merged) == 2


def test_merge_rows_counts_a_session_and_its_own_spawn_separately():
    merged = wt.merge_rows([[_main("s1"), _spawn("s1", "a1")]])

    assert [row["kind"] for row in merged] == ["main", "subagent"]


def test_merge_rows_of_no_directory_is_empty():
    assert wt.merge_rows([]) == []


# -- reading each directory --------------------------------------------------------------------


def test_read_corpus_skips_a_directory_whose_loader_raises_and_names_it():
    locked = PROJECTS / "-work-praxion--claude-worktrees-locked"
    rows_by_directory = {PRIMARY_DIRECTORY: [_main("s1")]}

    def load(directory: Path) -> list[dict]:
        if directory == locked:
            raise PermissionError(13, "Permission denied")
        return rows_by_directory[directory]

    corpus = wt.read_corpus([PRIMARY_DIRECTORY, locked], load)

    assert corpus.read == (str(PRIMARY_DIRECTORY),)
    assert corpus.skipped == (wt.Skipped(str(locked), "[Errno 13] Permission denied"),)
    assert [row["session"] for row in corpus.rows] == ["s1"]


def test_read_corpus_does_not_swallow_an_error_that_is_not_an_os_error():
    def load(directory: Path) -> list[dict]:
        raise ValueError("a loader bug")

    with pytest.raises(ValueError, match="a loader bug"):
        wt.read_corpus([PRIMARY_DIRECTORY], load)


def test_read_corpus_takes_its_source_root_from_the_first_directory_even_when_skipped():
    def load(directory: Path) -> list[dict]:
        raise OSError("gone")

    corpus = wt.read_corpus([PRIMARY_DIRECTORY, PROJECTS / "x"], load)

    assert (corpus.source_root, corpus.read, corpus.rows) == (str(PRIMARY_DIRECTORY), (), [])


def test_read_corpus_merges_the_rows_of_the_directories_read():
    other = PROJECTS / "-work-praxion--claude-worktrees-a"
    by_directory = {PRIMARY_DIRECTORY: [_main("s1")], other: [_main("s1"), _main("s2")]}

    corpus = wt.read_corpus([PRIMARY_DIRECTORY, other], by_directory.__getitem__)

    assert [row["session"] for row in corpus.rows] == ["s1", "s2"]


# -- the adapters, injected --------------------------------------------------------------------


def test_read_combined_names_the_corpus_from_the_injected_git_output_and_listing():
    other = PROJECTS / "-work-praxion--claude-worktrees-a"
    rows = {PRIMARY_DIRECTORY: [_main("s1")], other: [_main("s2")]}
    asked: list[Path] = []

    def names(projects_root: Path) -> list[str]:
        asked.append(projects_root)
        return ["-work-praxion--claude-worktrees-a", "-work-praxion-other"]

    corpus = wt.read_combined(
        PRIMARY / ".claude" / "worktrees" / "live",
        _directory_of,
        rows.__getitem__,
        git_common_dir=lambda root: "/work/praxion/.git",
        directory_names=names,
    )

    assert asked == [PROJECTS]
    assert corpus.read == (str(PRIMARY_DIRECTORY), str(other))
    assert [row["session"] for row in corpus.rows] == ["s1", "s2"]


def test_read_combined_lets_a_failing_git_stop_the_reading():
    def no_git(root: Path) -> str:
        raise wt.CombinedReadingError("cannot name the primary checkout: no git")

    with pytest.raises(wt.CombinedReadingError, match="no git"):
        wt.read_combined(
            PRIMARY,
            _directory_of,
            lambda d: [],
            git_common_dir=no_git,
            directory_names=lambda root: [],
        )


# -- the report ---------------------------------------------------------------------------------


def _corpus_with_a_skip() -> wt.Corpus:
    return wt.Corpus(
        "/p/a",
        [],
        ("/p/a", "/p/b"),
        (wt.Skipped("/p/c", "denied"),),
    )


def test_with_directories_adds_source_roots_and_skipped_beside_the_report():
    report = wt.with_directories({"source_root": "/p/a", "sessions": 2}, _corpus_with_a_skip())

    assert report == {
        "source_root": "/p/a",
        "sessions": 2,
        "source_roots": ["/p/a", "/p/b"],
        "skipped": [{"dir": "/p/c", "reason": "denied"}],
    }


def test_directory_lines_name_every_directory_read_and_every_skipped_one():
    report = wt.with_directories({}, _corpus_with_a_skip())

    assert wt.directory_lines(report) == [
        "",
        "transcript directories read:",
        "  /p/a",
        "  /p/b",
        "skipped:",
        "  /p/c (denied)",
    ]


def test_directory_lines_omit_the_skipped_heading_when_nothing_was_skipped():
    report = wt.with_directories({}, wt.Corpus("/p/a", [], ("/p/a",), ()))

    assert wt.directory_lines(report) == ["", "transcript directories read:", "  /p/a"]


def test_directory_lines_of_a_plain_report_are_empty():
    assert wt.directory_lines({"source_root": "/p/a"}) == []


# -- the adapters' own failure paths, with the boundary calls replaced -------------------------


def _completed(returncode: int, stdout: str = ""):
    return SimpleNamespace(returncode=returncode, stdout=stdout)


def test_git_common_dir_returns_git_output_stripped(monkeypatch):
    seen: list[tuple] = []

    def fake_run_git(root, *args):
        seen.append((root, args))
        return _completed(0, "/work/praxion/.git\n")

    monkeypatch.setattr(wt, "run_git", fake_run_git)

    assert wt._git_common_dir(PRIMARY) == "/work/praxion/.git"
    assert seen == [(PRIMARY, ("rev-parse", "--git-common-dir"))]


def test_git_common_dir_outside_a_repository_names_the_directory(monkeypatch):
    monkeypatch.setattr(wt, "run_git", lambda root, *args: _completed(128))

    with pytest.raises(wt.CombinedReadingError, match="/work/praxion is not in a git repository"):
        wt._git_common_dir(PRIMARY)


def test_git_common_dir_with_no_git_binary_says_so(monkeypatch):
    def no_git(root, *args):
        raise wt.GitUnavailableError("git could not be run")

    monkeypatch.setattr(wt, "run_git", no_git)

    with pytest.raises(wt.CombinedReadingError, match="git could not be run"):
        wt._git_common_dir(PRIMARY)


def test_directory_names_lists_directories_only(tmp_path):
    (tmp_path / "-a").mkdir()
    (tmp_path / "-b").mkdir()
    (tmp_path / "stray.txt").write_text("x", encoding="utf-8")

    assert sorted(wt._directory_names(tmp_path)) == ["-a", "-b"]


def test_directory_names_of_a_missing_projects_root_is_empty(tmp_path):
    assert wt._directory_names(tmp_path / "never-made") == []


def test_directory_names_of_an_unlistable_projects_root_names_it(monkeypatch, tmp_path):
    def refuse(path):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(wt.os, "scandir", refuse)

    with pytest.raises(wt.CombinedReadingError, match=f"cannot list {tmp_path}"):
        wt._directory_names(tmp_path)
