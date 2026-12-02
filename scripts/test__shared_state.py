"""Tests for `_shared_state.py`: the entry states, the snapshot and reference, and `compare`.

Everything here is pure values built in the test: no file is read, no process is started.
"""

from __future__ import annotations

import dataclasses
import itertools
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _shared_state as ss  # noqa: E402
from _shared_state import (  # noqa: E402
    Absent,
    Change,
    ChangeKind,
    Directory,
    Entry,
    File,
    Link,
    Locations,
    Reference,
    Snapshot,
    Store,
    Surface,
    TakenBy,
    TargetNotRecorded,
    Unreadable,
    UnreadableReferenceError,
    Values,
    compare,
    take_reference,
)

LOCATIONS = Locations(
    checkout=Path("/work/checkout"),
    common_dir=Path("/work/checkout/.git"),
    praxion_home=Path("/home/dev/.praxion"),
    claude_dir=Path("/home/dev/.claude"),
)
TAKEN_AT = "2026-11-30T09:00:00Z"
HOOK = Entry(Surface.HOOKS, "pre-commit")
CLAUDE_MD = Entry(Surface.CLAUDE, "CLAUDE.md")
HOOKS_PATH = Entry(Surface.GIT_CONFIG, "core.hookspath")

EVERY_STATE = (
    Absent(),
    File("aa", executable=True),
    File("aa", executable=False),
    File("bb", executable=True),
    Link("/a", None),
    Link("/a", "d1"),
    Link("/b", "d1"),
    Directory(),
    Store(),
    Values("f1", ("x",)),
    Values("f1", None),
    Values("f2", ("y", "z")),
    Unreadable("permission denied"),
)
READABLE_STATES = tuple(state for state in EVERY_STATE if not isinstance(state, Unreadable))


def snapshot(states: dict[Entry, ss.EntryState]) -> Snapshot:
    return Snapshot(LOCATIONS, states)


def reference(states: dict[Entry, ss.EntryState]) -> Reference:
    return take_reference(snapshot(states), TAKEN_AT, TakenBy.INTAKE)


def only_change(before: ss.EntryState, after: ss.EntryState) -> Change:
    changes = compare(reference({HOOK: before}), snapshot({HOOK: after}))
    assert len(changes) == 1
    return changes[0]


def test_a_snapshot_compared_with_itself_has_no_changes() -> None:
    entries = {
        Entry(Surface.HOOKS, f"slot-{index}"): state for index, state in enumerate(READABLE_STATES)
    }
    assert compare(reference(entries), snapshot(entries)) == ()


def test_every_pair_of_readable_states_that_differs_is_one_change() -> None:
    for before, after in itertools.product(READABLE_STATES, repeat=2):
        changes = compare(reference({HOOK: before}), snapshot({HOOK: after}))
        assert (len(changes) == 1) == (before != after), (before, after)


@pytest.mark.parametrize(
    ("before", "after", "kind"),
    [
        (Absent(), File("aa", True), ChangeKind.ADDED),
        (Absent(), Directory(), ChangeKind.ADDED),
        (Absent(), Values("f1", None), ChangeKind.ADDED),
        (File("aa", True), Absent(), ChangeKind.REMOVED),
        (Link("/a", None), Absent(), ChangeKind.REMOVED),
        (File("aa", True), File("bb", True), ChangeKind.BYTES_CHANGED),
        (File("aa", True), File("bb", False), ChangeKind.BYTES_CHANGED),
        (Link("/a", "d1"), Link("/a", "d2"), ChangeKind.BYTES_CHANGED),
        (Link("/a", None), Link("/a", "d1"), ChangeKind.BYTES_CHANGED),
        (File("aa", True), Directory(), ChangeKind.BYTES_CHANGED),
        (Directory(), Store(), ChangeKind.BYTES_CHANGED),
        (File("aa", True), Link("/a", None), ChangeKind.BECAME_LINK),
        (Directory(), Link("/a", None), ChangeKind.BECAME_LINK),
        (Link("/a", None), File("aa", True), ChangeKind.BECAME_FILE),
        (Directory(), File("aa", True), ChangeKind.BECAME_FILE),
        (Link("/a", None), Link("/b", None), ChangeKind.LINK_RETARGETED),
        (Link("/a", "d1"), Link("/b", "d2"), ChangeKind.LINK_RETARGETED),
        (File("aa", True), File("aa", False), ChangeKind.EXECUTABLE_BIT),
        (File("aa", False), File("aa", True), ChangeKind.EXECUTABLE_BIT),
        (Values("f1", ("x",)), Values("f2", ("y",)), ChangeKind.VALUE_CHANGED),
        (Values("f1", ("x",)), Values("f1", None), ChangeKind.VALUE_CHANGED),
        (File("aa", True), Values("f1", None), ChangeKind.VALUE_CHANGED),
        (File("aa", True), Unreadable("gone"), ChangeKind.UNREADABLE),
        (Absent(), Unreadable("gone"), ChangeKind.UNREADABLE),
    ],
)
def test_each_difference_is_named_by_exactly_its_kind(
    before: ss.EntryState, after: ss.EntryState, kind: ChangeKind
) -> None:
    change = only_change(before, after)
    assert (change.entry, change.before, change.after, change.kind) == (HOOK, before, after, kind)


@pytest.mark.parametrize(
    ("after", "kinds"),
    [
        pytest.param(Link("/a", "d1"), (), id="same target, bytes read now"),
        pytest.param(Link("/a", None), (), id="same target, no bytes now"),
        pytest.param(Link("/b", "d1"), (ChangeKind.LINK_RETARGETED,), id="another target"),
        pytest.param(File("aa", False), (ChangeKind.BECAME_FILE,), id="became a file"),
        pytest.param(Absent(), (ChangeKind.REMOVED,), id="removed"),
        pytest.param(Unreadable("denied"), (ChangeKind.UNREADABLE,), id="unreadable"),
    ],
)
def test_a_link_whose_bytes_were_not_recorded_is_compared_by_target_alone(
    after: ss.EntryState, kinds: tuple[ChangeKind, ...]
) -> None:
    changes = compare(reference({HOOK: Link("/a", TargetNotRecorded())}), snapshot({HOOK: after}))
    assert tuple(change.kind for change in changes) == kinds


def test_every_kind_is_produced_by_some_difference() -> None:
    produced = {
        only_change(before, after).kind
        for before, after in itertools.product(EVERY_STATE, repeat=2)
        if before != after and not isinstance(before, Unreadable)
    }
    assert produced == set(ChangeKind)


@pytest.mark.parametrize(
    "key",
    [
        "branch.main.remote",
        "branch.feature/x.vscode-merge-base",
        "branch.main.merge",
        "remote.origin.url",
        "remote.origin.fetch",
    ],
)
def test_bookkeeping_keys_never_change_anything(key: str) -> None:
    entry = Entry(Surface.GIT_CONFIG, key)
    for before, after in itertools.product(READABLE_STATES, repeat=2):
        assert compare(reference({entry: before}), snapshot({entry: after})) == ()
    assert compare(reference({}), snapshot({entry: Unreadable("x")})) == ()


def test_bookkeeping_is_dropped_only_from_the_configuration_surface() -> None:
    for surface in (Surface.HOOKS, Surface.PRAXION_HOOKS, Surface.PRAXION_HOME, Surface.CLAUDE):
        entry = Entry(surface, "branch.main.remote")
        assert len(compare(reference({}), snapshot({entry: File("aa", True)}))) == 1


def test_a_key_that_only_resembles_bookkeeping_is_watched() -> None:
    for name in ("branchy.x", "remote", "branch", "core.branch.x", "remotes.origin.url"):
        entry = Entry(Surface.GIT_CONFIG, name)
        assert len(compare(reference({}), snapshot({entry: Values("f1", None)}))) == 1, name


def test_a_watched_key_changes_beside_bookkeeping_ones() -> None:
    noise = {
        Entry(Surface.GIT_CONFIG, "branch.main.remote"): Values("n1", None),
        Entry(Surface.GIT_CONFIG, "remote.origin.url"): Values("n2", None),
    }
    ref = reference({HOOKS_PATH: Values("f1", ("/old",)), **noise})
    now = snapshot({HOOKS_PATH: Values("f2", ("/new",))})
    assert [change.entry for change in compare(ref, now)] == [HOOKS_PATH]


def test_an_unreadable_current_state_is_always_a_disturbance() -> None:
    unreadable = Unreadable("permission denied")
    for before in READABLE_STATES:
        change = only_change(before, unreadable)
        assert change.kind is ChangeKind.UNREADABLE
        assert change.after == unreadable


def test_a_reference_holding_an_unreadable_entry_is_refused_and_names_it() -> None:
    held = snapshot({HOOK: File("aa", True), CLAUDE_MD: Unreadable("dangling link")})
    with pytest.raises(UnreadableReferenceError) as refused:
        take_reference(held, TAKEN_AT, TakenBy.INTAKE)
    assert refused.value.unreadable == ((CLAUDE_MD, Unreadable("dangling link")),)
    assert "claude:CLAUDE.md (dangling link)" in str(refused.value)
    assert "pre-commit" not in str(refused.value)


def test_the_refusal_names_every_unreadable_entry_apart() -> None:
    held = snapshot({HOOK: Unreadable("io error"), CLAUDE_MD: Unreadable("dangling link")})
    with pytest.raises(UnreadableReferenceError) as refused:
        take_reference(held, TAKEN_AT, TakenBy.INTAKE)
    assert str(refused.value).endswith(
        ": claude:CLAUDE.md (dangling link); hooks:pre-commit (io error)"
    )


def test_compare_refuses_a_reference_built_around_the_refusal() -> None:
    holding = Reference(snapshot({HOOK: Unreadable("io error")}), TAKEN_AT, TakenBy.INTAKE)
    with pytest.raises(UnreadableReferenceError):
        compare(holding, snapshot({HOOK: File("aa", True)}))


def test_a_reference_records_when_by_whom_and_the_version() -> None:
    held = take_reference(snapshot({HOOK: File("aa", True)}), TAKEN_AT, TakenBy.DRIVER_FIRST_CALL)
    assert (held.taken_at, held.taken_by, held.v) == (TAKEN_AT, TakenBy.DRIVER_FIRST_CALL, 1)
    assert held.snapshot.locations == LOCATIONS


def test_an_entry_a_snapshot_does_not_hold_reads_as_absent() -> None:
    assert snapshot({}).state(HOOK) == Absent()
    assert compare(reference({HOOK: Absent()}), snapshot({})) == ()
    assert compare(reference({}), snapshot({HOOK: Absent()})) == ()


def test_changes_come_ordered_by_surface_then_name() -> None:
    entries = [
        Entry(Surface.PRAXION_HOME, "b"),
        Entry(Surface.HOOKS, "z"),
        Entry(Surface.CLAUDE, "settings.json"),
        Entry(Surface.HOOKS, "a"),
    ]
    changes = compare(reference({}), snapshot({entry: Directory() for entry in entries}))
    assert [change.entry for change in changes] == [
        Entry(Surface.CLAUDE, "settings.json"),
        Entry(Surface.HOOKS, "a"),
        Entry(Surface.HOOKS, "z"),
        Entry(Surface.PRAXION_HOME, "b"),
    ]


def test_a_snapshot_cannot_be_changed_after_it_is_built() -> None:
    states: dict[Entry, ss.EntryState] = {HOOK: File("aa", True)}
    held = snapshot(states)
    states[CLAUDE_MD] = Directory()
    assert CLAUDE_MD not in held.states
    with pytest.raises(TypeError):
        held.states[CLAUDE_MD] = Directory()  # type: ignore[index]
    with pytest.raises(dataclasses.FrozenInstanceError):
        held.locations = LOCATIONS  # type: ignore[misc]


def test_an_entry_reads_as_its_surface_and_name() -> None:
    assert HOOK.label == "hooks:pre-commit"
    assert Entry(Surface.GIT_CONFIG, "core.hookspath").label == "git-config:core.hookspath"


def test_the_surfaces_are_the_five_the_design_names() -> None:
    assert {surface.value for surface in Surface} == {
        "hooks",
        "praxion-hooks",
        "git-config",
        "praxion-home",
        "claude",
    }


def test_the_kinds_are_the_nine_the_design_names() -> None:
    assert {kind.value for kind in ChangeKind} == {
        "added",
        "removed",
        "bytes-changed",
        "became-link",
        "became-file",
        "link-retargeted",
        "executable-bit",
        "value-changed",
        "unreadable",
    }


def test_the_check_points_are_plain_values_that_carry_where_a_comparison_ran() -> None:
    points = [
        ss.StepReturn("14", "s14-a1-implement", "implementer"),
        ss.StepCommit("14", "s14-a1-implement"),
        ss.ShellCommit(),
        ss.AgentReturn("implementer"),
        ss.Exit(),
        ss.Recheck(),
    ]
    assert len(set(points)) == len(points)
    assert ss.StepReturn("14", "r", "a") == ss.StepReturn("14", "r", "a")


def test_a_case_the_chain_does_not_handle_fails_loudly() -> None:
    with pytest.raises(AssertionError, match="unhandled case: 'x'"):
        ss._unreachable("x")  # type: ignore[arg-type]
