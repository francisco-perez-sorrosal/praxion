"""The budget command reports what each directory guide costs on touch, and only reports.

A `CLAUDE.md` in a subdirectory is attached to an agent's context when it touches a file
there. The budget command reads, for every such guide the repository tracks, its path, bytes
and tokens with the basis named, in the text output and under `--json`; the reading never
changes the exit code, the always-loaded reading, the ratchet or the baseline file, and the
root project file, untracked and ignored directories and nested worktree checkouts are not
covered.
"""

from __future__ import annotations

import os
import re

import pytest

from tests.acceptance.drivers.guide_budget import (
    LARGE_GUIDE,
    SMALL_GUIDE,
    differential,
    lines_naming,
    on_touch_readings,
    scratch_repository,
    without_on_touch,
)

TRACKED_GUIDES = {"docs/CLAUDE.md": SMALL_GUIDE, "tools/deep/CLAUDE.md": LARGE_GUIDE}
MODES = {
    "plain": (),
    "json": ("--json",),
    "ratchet": ("--ratchet",),
    "ratchet-json": ("--ratchet", "--json"),
    "enforced-listing-ceiling": (
        "--ratchet",
        "--listing-ceiling",
        "1",
        "--enforce-listing-ceiling",
    ),
}
JSON_MODES = {name: args for name, args in MODES.items() if "--json" in args}
UNREADABLE_GUIDE = "locked/CLAUDE.md"
STRAY_GUIDE = re.compile(r"(loose|ignored|pkg)/CLAUDE\.md")


def _figure(number: int) -> str:
    """A byte count as a reader may see it printed, with or without thousands separators."""
    return rf"\b(?:{number}|{number:,})\b"


@pytest.fixture
def scratch_with_guides(tmp_path):
    scratch = scratch_repository(tmp_path)
    for relative, text in TRACKED_GUIDES.items():
        scratch.write(relative, text)
    scratch.track(*TRACKED_GUIDES)
    return scratch


@pytest.fixture
def scratch_with_every_kind_of_guide(scratch_with_guides):
    """Tracked guides beside an untracked one, an ignored one and one inside a worktree
    checkout nested in the repository's directory."""
    scratch = scratch_with_guides
    scratch.write("loose/CLAUDE.md", SMALL_GUIDE)
    scratch.write("ignored/CLAUDE.md", SMALL_GUIDE)
    nested = scratch.root / ".claude" / "worktrees" / "side"
    scratch.git("worktree", "add", "-q", "-b", "side", str(nested))
    (nested / "pkg").mkdir()
    (nested / "pkg" / "CLAUDE.md").write_text(SMALL_GUIDE, encoding="utf-8")
    scratch.git("add", "pkg/CLAUDE.md", cwd=nested)
    scratch.git("commit", "-q", "-m", "a guide in the nested worktree", cwd=nested)
    return scratch


@pytest.fixture
def scratch_with_an_unreadable_guide(scratch_with_guides):
    if os.geteuid() == 0:
        pytest.skip("a root process reads a file whatever its mode")
    scratch = scratch_with_guides
    guide = scratch.write(UNREADABLE_GUIDE, SMALL_GUIDE)
    scratch.track(UNREADABLE_GUIDE)
    guide.chmod(0o000)
    yield scratch
    guide.chmod(0o644)


# -- The reading: every tracked guide, its bytes and tokens, the basis named -----------------


@pytest.mark.parametrize("relative", list(TRACKED_GUIDES))
def test_the_text_output_gives_each_tracked_guide_its_bytes_tokens_and_basis(
    scratch_with_guides, relative
):
    basis = scratch_with_guides.run("--json").report()["basis"]
    size = len(TRACKED_GUIDES[relative].encode("utf-8"))

    lines = lines_naming(scratch_with_guides.run().stdout, relative)

    assert len(lines) == 1, f"expected one line naming {relative}, got {lines}"
    assert re.search(_figure(size), lines[0]), f"{relative} is {size} bytes: {lines[0]}"
    assert re.search(r"\d[\d,]*\s*tokens?\b", lines[0]), f"no token figure: {lines[0]}"
    assert basis.lower() in lines[0].lower(), f"basis {basis!r} not named: {lines[0]}"


def test_the_json_report_gives_each_tracked_guide_its_bytes_tokens_and_basis(
    scratch_with_guides,
):
    report = scratch_with_guides.run("--json").report()

    readings = {reading.path: reading for reading in on_touch_readings(report)}

    assert sorted(readings) == sorted(TRACKED_GUIDES)
    assert {path: readings[path].bytes for path in readings} == {
        path: len(text.encode("utf-8")) for path, text in TRACKED_GUIDES.items()
    }
    assert all(reading.tokens and reading.tokens > 0 for reading in readings.values())
    assert {reading.basis for reading in readings.values()} == {report["basis"]}


# -- The reading only reports -----------------------------------------------------------------


@pytest.mark.parametrize("args", list(MODES.values()), ids=list(MODES))
def test_tracked_guides_change_no_exit_code(scratch_repository_for_differential, args):
    run = differential(scratch_repository_for_differential, TRACKED_GUIDES, args)

    assert run.with_guides.exit_code == run.without.exit_code, run.with_guides.stdout[-2000:]


def test_tracked_guides_change_no_always_loaded_figure_or_file_list(
    scratch_repository_for_differential,
):
    run = differential(scratch_repository_for_differential, TRACKED_GUIDES, ("--json",))
    with_guides, without = run.with_guides.report(), run.without.report()

    assert with_guides["files"] == without["files"]
    assert with_guides["tokens"] == without["tokens"]
    assert with_guides["basis"] == without["basis"]
    assert with_guides["listing"] == without["listing"]


@pytest.mark.parametrize("args", list(JSON_MODES.values()), ids=list(JSON_MODES))
def test_the_json_report_besides_the_reading_is_what_it_is_without_guides(
    scratch_repository_for_differential, args
):
    run = differential(scratch_repository_for_differential, TRACKED_GUIDES, args)

    assert without_on_touch(run.with_guides.report()) == without_on_touch(run.without.report())


@pytest.mark.parametrize("args", list(MODES.values()), ids=list(MODES))
def test_tracked_guides_leave_the_baseline_file_as_it_would_be_without_them(
    scratch_repository_for_differential, args
):
    run = differential(scratch_repository_for_differential, TRACKED_GUIDES, args)

    assert run.baseline_with == run.baseline_without
    assert not [path for path in TRACKED_GUIDES if path.encode() in run.baseline_with]


@pytest.mark.parametrize("args", list(MODES.values()), ids=list(MODES))
def test_tracked_guides_make_the_command_write_no_other_file(
    scratch_repository_for_differential, args
):
    run = differential(scratch_repository_for_differential, TRACKED_GUIDES, args)

    assert sorted(run.files_with) == sorted(run.files_without)
    assert run.files_with == run.files_without


@pytest.fixture
def scratch_repository_for_differential(tmp_path):
    return scratch_repository(tmp_path)


# -- Which guides it covers -------------------------------------------------------------------


def test_the_text_output_names_the_tracked_guides_and_no_untracked_ignored_or_nested_one(
    scratch_with_every_kind_of_guide,
):
    output = scratch_with_every_kind_of_guide.run().stdout

    named = {path for path in TRACKED_GUIDES if lines_naming(output, path)}
    stray = [line for line in output.splitlines() if STRAY_GUIDE.search(line)]

    assert named == set(TRACKED_GUIDES), output[-2000:]
    assert stray == [], f"guides outside the tracked set were reported: {stray}"


def test_the_json_reading_covers_exactly_the_tracked_guides_below_the_root(
    scratch_with_every_kind_of_guide,
):
    report = scratch_with_every_kind_of_guide.run("--json").report()

    paths = sorted(reading.path for reading in on_touch_readings(report))

    assert paths == sorted(TRACKED_GUIDES)


def test_an_unreadable_guide_is_named_with_its_reason_never_as_zero(
    scratch_with_an_unreadable_guide,
):
    run = scratch_with_an_unreadable_guide.run()

    lines = lines_naming(run.stdout + run.stderr, UNREADABLE_GUIDE)

    assert lines, f"{UNREADABLE_GUIDE} is not named:\n{run.stdout[-2000:]}{run.stderr[-2000:]}"
    assert not [line for line in lines if re.search(r"\b0\s*(bytes|tokens)\b", line)], lines
    assert [line for line in lines if re.search(r"read|permission|denied", line, re.I)], lines


def test_the_json_reading_gives_an_unreadable_guide_a_reason_and_no_figures(
    scratch_with_an_unreadable_guide,
):
    report = scratch_with_an_unreadable_guide.run("--json").report()

    (reading,) = [r for r in on_touch_readings(report) if r.path == UNREADABLE_GUIDE]

    assert (reading.bytes, reading.tokens) == (None, None)
    assert reading.reason
