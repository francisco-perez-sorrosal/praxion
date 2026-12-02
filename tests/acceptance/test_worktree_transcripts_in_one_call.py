"""The context instrument reads a repository's worktree sessions with its own in one call.

Asked to, one invocation reads the primary checkout's transcripts and those of every worktree of
the same repository still on disk, removed worktrees included, from the primary checkout or from
inside a worktree, and names every directory it read. It reads no other repository's
directory (a sibling checkout whose name extends this one's included), counts each session and
spawn once, skips an unreadable directory with a warning, exits 2 when no directory holds a
session, and writes nothing. Without being asked it reads what it reads today.
"""

from __future__ import annotations

import json
import os

import pytest

from tests.acceptance.drivers.worktree_transcripts import (
    combined_reading_options,
    machine,
    mangled,
    plain_options,
)


@pytest.fixture
def corpus(tmp_path):
    """A primary session, a live worktree's session, a removed worktree's session and a
    sibling checkout's session, one spawn each."""
    m = machine(tmp_path)
    live = m.worktree("live")
    gone = m.root / ".claude" / "worktrees" / "gone"
    sibling = m.root.parent / f"{m.root.name}-other"
    m.session(m.root, "s-main", spawns=("a1",))
    m.session(live, "s-live", spawns=("b1",))
    m.session(gone, "s-gone", spawns=("c1",))
    m.session(sibling, "s-other", spawns=("d1",))
    return m, {"primary": m.root, "live": live, "gone": gone, "sibling": sibling}


def _counts(report: dict) -> tuple[int, int]:
    return report["sessions"], report["subagents"]


def _combined(m, checkout=None, *extra):
    checkout = checkout or m.root
    return m.run("--project-root", str(checkout), *combined_reading_options(), *extra, cwd=checkout)


# -- One invocation, one corpus ---------------------------------------------------------------


def test_one_invocation_reads_the_primary_and_every_worktree_session(corpus):
    m, _ = corpus

    report = _combined(m, None, "--json").report()

    assert _counts(report) == (3, 3)


def test_the_combined_reading_is_the_same_from_inside_a_worktree(corpus):
    m, checkouts = corpus

    report = _combined(m, checkouts["live"], "--json").report()

    assert _counts(report) == (3, 3)


@pytest.mark.parametrize("checkout", ["primary", "live", "gone"])
def test_the_json_report_names_every_transcript_directory_read(corpus, checkout):
    m, checkouts = corpus

    report = json.dumps(_combined(m, None, "--json").report())

    assert mangled(checkouts[checkout]) in report


@pytest.mark.parametrize("checkout", ["primary", "live", "gone"])
def test_the_text_report_names_every_transcript_directory_read(corpus, checkout):
    m, checkouts = corpus

    run = _combined(m)

    assert mangled(checkouts[checkout]) in run.stdout, run.stdout[-2000:]


# -- Exactly this repository's sessions, each once ----------------------------------------------


def test_a_sibling_checkout_whose_name_extends_this_ones_is_not_read(corpus):
    m, checkouts = corpus

    run = _combined(m, None, "--json")

    assert mangled(checkouts["sibling"]) not in run.stdout + run.stderr
    assert _counts(run.report()) == (3, 3)


def test_a_session_whose_files_lie_under_two_directories_counts_once(tmp_path):
    m = machine(tmp_path)
    live = m.worktree("live")
    m.session(m.root, "s-left", spawns=("a1",))
    m.session(live, "s-left", spawns=("a1",))

    report = _combined(m, None, "--json").report()

    assert _counts(report) == (1, 1)


@pytest.fixture
def corpus_with_an_unreadable_worktree_directory(corpus):
    if os.geteuid() == 0:
        pytest.skip("a root process reads a directory whatever its mode")
    m, checkouts = corpus
    locked = m.projects / mangled(checkouts["live"])
    locked.chmod(0o000)
    yield m, locked
    locked.chmod(0o755)


def test_an_unreadable_directory_is_skipped_with_a_warning_naming_it(
    corpus_with_an_unreadable_worktree_directory,
):
    m, locked = corpus_with_an_unreadable_worktree_directory

    run = _combined(m, None, "--json")

    assert locked.name in run.stderr, run.stderr[-2000:]
    assert _counts(run.report()) == (2, 2)


def test_no_session_in_any_directory_read_exits_2_naming_the_directories(tmp_path):
    m = machine(tmp_path)
    live = m.worktree("live")
    primary_dir, live_dir = m.transcripts_of(m.root), m.transcripts_of(live)

    run = _combined(m)

    assert run.exit_code == 2, run.stdout[-1000:] + run.stderr[-1000:]
    assert primary_dir.name in run.stdout + run.stderr
    assert live_dir.name in run.stdout + run.stderr


def test_the_combined_reading_writes_no_file(corpus):
    m, _ = corpus
    before = m.files()

    _combined(m, None, "--json")

    assert m.files() == before


# -- Without being asked, today's reading ------------------------------------------------------


def _without_clock(report: dict) -> dict:
    return {key: value for key, value in report.items() if key != "generated_at"}


def test_a_plain_invocation_reads_only_the_primary_checkouts_directory(corpus):
    m, _ = corpus

    report = m.run(*plain_options(m)).report()

    assert _counts(report) == (1, 1)
    assert report["source_root"] == str(m.transcripts_of(m.root))


def test_worktree_and_sibling_transcripts_leave_a_plain_report_unchanged(tmp_path):
    m = machine(tmp_path)
    m.session(m.root, "s-main", spawns=("a1",))
    alone = m.run(*plain_options(m)).report()
    m.session(m.worktree("live"), "s-live", spawns=("b1",))
    m.session(m.root.parent / f"{m.root.name}-other", "s-other", spawns=("d1",))

    beside_others = m.run(*plain_options(m)).report()

    assert _without_clock(beside_others) == _without_clock(alone)
