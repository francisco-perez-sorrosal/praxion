"""Tests for `_shared_state_log.py`: the event lines, and the lifecycle `fold` reads off them.

Pure values and strings built in the test; no file is read and no process is started.
"""

from __future__ import annotations

import itertools
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared_state import (  # noqa: E402
    AgentReturn,
    ChangeKind,
    Entry,
    Exit,
    NotPraxionOwn,
    OwnKind,
    PraxionOwn,
    Recheck,
    Refusal,
    ShellCommit,
    StepCommit,
    StepReturn,
    Surface,
    TakenBy,
)
from _shared_state_log import (  # noqa: E402
    Accepted,
    Authorised,
    ChangeAccepted,
    Cleared,
    Counts,
    DisturbanceFound,
    Event,
    ExitChecked,
    ExitOutcome,
    Lifecycle,
    LogError,
    LoggedChange,
    Open,
    ReferenceFound,
    ReferenceTaken,
    Restored,
    RestoreDidNotTake,
    RestoreFailed,
    RestoreMode,
    RestoreRan,
    Superseded,
    fold,
    parse_event,
    parse_log,
    render_event,
)

PRE_COMMIT = Entry(Surface.HOOKS, "pre-commit")
PRE_REBASE = Entry(Surface.HOOKS, "pre-rebase")
DRIVER_KEY = Entry(Surface.GIT_CONFIG, "merge.observations-jsonl.driver")
CLAUDE_MD = Entry(Surface.CLAUDE, "CLAUDE.md")
STEP_41 = StepReturn(step="41", request="s41-a1", agent="implementer")

OWN = PraxionOwn(OwnKind.COMPOSED_HOOK)
NOT_OWN = NotPraxionOwn(Refusal.FOREIGN_BYTES)
FP_A, FP_B, FP_C = "fp-a", "fp-b", "fp-c"


def change(
    entry: Entry = PRE_COMMIT, kind: ChangeKind = ChangeKind.ADDED, own: bool = True
) -> LoggedChange:
    return LoggedChange(entry, kind, OWN if own else NOT_OWN)


def found(n: int = 1, post: str = FP_A, *changes: LoggedChange) -> DisturbanceFound:
    return DisturbanceFound(n, STEP_41, changes or (change(),), post)


def restored(n: int = 1, mode: RestoreMode = RestoreMode.UNATTENDED) -> RestoreRan:
    return RestoreRan(n, mode, "ref-fp", "disturbed-fp")


REFERENCE = ReferenceTaken("2026-11-30T09:00:00Z", TakenBy.INTAKE)
CHECK_POINTS = (
    STEP_41,
    StepCommit(step="41", request="s41-a1"),
    ShellCommit(),
    AgentReturn(agent="systems-architect"),
    Exit(),
    Recheck(),
)
EVERY_EVENT = (
    REFERENCE,
    ReferenceTaken("2026-11-30T09:00:00Z", TakenBy.DRIVER_FIRST_CALL),
    Authorised(),
    found(2, FP_B, change(PRE_COMMIT), change(DRIVER_KEY, ChangeKind.VALUE_CHANGED, own=False)),
    restored(2, RestoreMode.ATTENDED),
    RestoreDidNotTake(3, "the hook directory is read-only"),
    ChangeAccepted(4, (PRE_COMMIT, CLAUDE_MD)),
    ReferenceFound(5),
    ExitChecked(ExitOutcome.CLEAN, ()),
    ExitChecked(ExitOutcome.STOPPED, (PRE_REBASE,)),
)


def restored_status() -> Restored:
    return Restored(RestoreMode.UNATTENDED, "ref-fp", "disturbed-fp")


def lifecycle_of(*events: Event) -> Lifecycle:
    return fold(events)


# --- lines read each other back ----------------------------------------------------------------


@pytest.mark.parametrize("event", EVERY_EVENT, ids=lambda event: type(event).__name__)
def test_every_event_reads_back_from_its_line(event: Event) -> None:
    assert parse_event(render_event(event)) == event


def test_every_check_point_eligibility_and_kind_reads_back() -> None:
    eligibilities = [PraxionOwn(kind) for kind in OwnKind] + [
        NotPraxionOwn(reason) for reason in Refusal
    ]
    for check_point, kind, eligibility in itertools.product(
        CHECK_POINTS, ChangeKind, eligibilities
    ):
        event = DisturbanceFound(
            1, check_point, (LoggedChange(CLAUDE_MD, kind, eligibility),), FP_A
        )
        assert parse_event(render_event(event)) == event


def test_every_surface_reads_back_even_when_a_name_holds_a_colon() -> None:
    for surface in Surface:
        entries = (Entry(surface, "a:b/c"), Entry(surface, "plain"))
        event = ChangeAccepted(1, entries)
        assert parse_event(render_event(event)) == event


def test_a_rendered_line_is_one_line_of_version_one_json() -> None:
    line = render_event(found())
    assert "\n" not in line
    decoded = json.loads(line)
    assert decoded["v"] == 1
    assert decoded["event"] == "disturbance"


def test_the_event_names_on_the_wire_are_the_ones_the_design_gives() -> None:
    names = {json.loads(render_event(event))["event"] for event in EVERY_EVENT}
    assert names == {
        "reference-taken",
        "authorised",
        "disturbance",
        "restored",
        "restore-failed",
        "accepted",
        "cleared",
        "exit",
    }


def test_a_line_names_changed_entries_and_never_their_contents() -> None:
    line = render_event(found(1, FP_A, change(DRIVER_KEY, ChangeKind.VALUE_CHANGED, own=True)))
    assert "git-config:merge.observations-jsonl.driver" in line
    assert "value-changed" in line
    assert "own:composed-hook" in line


@pytest.mark.parametrize("version", [0, 2, "1", True, None, 1.0])
def test_a_reader_meeting_another_version_refuses(version: object) -> None:
    decoded = json.loads(render_event(Authorised()))
    decoded["v"] = version
    with pytest.raises(LogError, match="^log version"):
        parse_event(json.dumps(decoded))


def test_a_line_without_a_version_is_refused() -> None:
    with pytest.raises(LogError, match="^log version"):
        parse_event('{"event":"authorised"}')


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("not json", "not JSON"),
        ("[1, 2]", "a log line is a JSON object"),
        ('{"v":1,"event":"nonsense"}', "'nonsense' is not an event"),
        ('{"v":1}', "None is not an event"),
        ('{"v":1,"event":["authorised"]}', "['authorised'] is not an event"),
        ('{"v":1,"event":"authorised","extra":1}', "expected an object with exactly"),
        ('{"v":1,"event":"cleared"}', "expected an object with exactly"),
        ('{"v":1,"event":"cleared","n":0}', "cleared event: expected a number from 1"),
        ('{"v":1,"event":"cleared","n":true}', "cleared event: expected a number from 1"),
        ('{"v":1,"event":"cleared","n":"1"}', "cleared event: expected a number from 1"),
        (
            '{"v":1,"event":"reference-taken","taken_at":"x","taken_by":"nobody"}',
            "reference-taken event: 'nobody' is not a TakenBy",
        ),
        (
            '{"v":1,"event":"reference-taken","taken_at":7,"taken_by":"intake"}',
            "reference-taken event: expected text, got 7",
        ),
        ('{"v":1,"event":"accepted","n":1,"entries":[]}', "an acceptance names at least one entry"),
        (
            '{"v":1,"event":"accepted","n":1,"entries":["no-colon"]}',
            "accepted event: 'no-colon' is not a surface:name label",
        ),
        (
            '{"v":1,"event":"accepted","n":1,"entries":["hooks:"]}',
            "accepted event: 'hooks:' is not a surface:name label",
        ),
        (
            '{"v":1,"event":"accepted","n":1,"entries":["unknown-surface:x"]}',
            "accepted event: 'unknown-surface' is not a Surface",
        ),
        (
            '{"v":1,"event":"accepted","n":1,"entries":"hooks:pre-commit"}',
            "accepted event: expected a list",
        ),
        (
            '{"v":1,"event":"exit","outcome":"clean","missed":["hooks:pre-commit"]}',
            "a clean exit missed nothing",
        ),
        (
            '{"v":1,"event":"exit","outcome":"later","missed":[]}',
            "exit event: 'later' is not a ExitOutcome",
        ),
        (
            '{"v":1,"event":"disturbance","n":1,"check_point":{"at":"nowhere"},"changes":[],'
            '"post_fingerprint":"x"}',
            "disturbance event: 'nowhere' is not a check point",
        ),
        (
            '{"v":1,"event":"disturbance","n":1,"check_point":{"at":"recheck","extra":"x"},'
            '"changes":[],"post_fingerprint":"x"}',
            "disturbance event: expected an object with exactly",
        ),
        (
            '{"v":1,"event":"disturbance","n":1,"check_point":{"at":"recheck"},'
            '"changes":[{"entry":"hooks:a","kind":"added"}],"post_fingerprint":"x"}',
            "disturbance event: expected an object with exactly",
        ),
        (
            '{"v":1,"event":"disturbance","n":1,"check_point":"recheck","changes":[],'
            '"post_fingerprint":"x"}',
            "disturbance event: None is not a check point",
        ),
        (
            '{"v":1,"event":"disturbance","n":1,"check_point":{"at":5},"changes":[],'
            '"post_fingerprint":"x"}',
            "disturbance event: 5 is not a check point",
        ),
        (
            '{"v":1,"event":"disturbance","n":1,"check_point":{"at":["x"]},"changes":[],'
            '"post_fingerprint":"x"}',
            "disturbance event: ['x'] is not a check point",
        ),
    ],
)
def test_a_line_no_writer_could_produce_is_refused(line: str, message: str) -> None:
    with pytest.raises(LogError, match="^" + re.escape(message)):
        parse_event(line)


def test_a_change_with_an_unreadable_eligibility_is_refused() -> None:
    decoded = json.loads(render_event(found()))
    decoded["changes"][0]["eligibility"] = "maybe"
    with pytest.raises(LogError, match="eligibility"):
        parse_event(json.dumps(decoded))


def test_a_check_point_with_a_missing_field_is_refused() -> None:
    decoded = json.loads(render_event(found()))
    del decoded["check_point"]["agent"]
    with pytest.raises(LogError):
        parse_event(json.dumps(decoded))


def test_a_disturbance_and_an_acceptance_cannot_be_built_empty() -> None:
    with pytest.raises(LogError, match="^a disturbance names at least one changed entry$"):
        DisturbanceFound(1, STEP_41, (), FP_A)
    with pytest.raises(LogError, match="^an acceptance names at least one entry$"):
        ChangeAccepted(1, ())
    with pytest.raises(LogError, match="^a clean exit missed nothing$"):
        ExitChecked(ExitOutcome.CLEAN, (PRE_COMMIT,))


@pytest.mark.parametrize("n", [0, -1, True, 1.0, "1"])
def test_a_disturbance_number_counts_from_one(n: object) -> None:
    with pytest.raises(LogError, match="^a disturbance number counts from 1, not "):
        ReferenceFound(n)  # type: ignore[arg-type]


def test_a_line_is_rendered_compact_in_a_fixed_order() -> None:
    assert render_event(Authorised()) == '{"v":1,"event":"authorised"}'
    assert render_event(ChangeAccepted(2, (PRE_COMMIT, CLAUDE_MD))) == (
        '{"v":1,"event":"accepted","n":2,"entries":["hooks:pre-commit","claude:CLAUDE.md"]}'
    )


def test_a_log_parses_line_by_line_skipping_blank_lines() -> None:
    events = (REFERENCE, Authorised(), found())
    text = "\n\n".join(render_event(event) for event in events) + "\n"
    assert parse_log(text) == events


def test_a_log_error_names_the_line_it_found() -> None:
    text = render_event(REFERENCE) + "\n" + "garbage\n"
    with pytest.raises(LogError, match="line 2"):
        parse_log(text)


def test_folding_a_parsed_log_equals_folding_its_events() -> None:
    events = (REFERENCE, Authorised(), found(), restored(1), found(2, FP_B))
    text = "\n".join(render_event(event) for event in events)
    assert fold(parse_log(text)) == fold(events)


# --- the lifecycle -----------------------------------------------------------------------------


def test_an_empty_log_has_no_reference_and_nothing_open() -> None:
    lifecycle = fold(())
    assert lifecycle.reference is None
    assert lifecycle.open is None
    assert not lifecycle.closed
    assert not lifecycle.authorised
    assert lifecycle.counts == Counts(0, 0, 0, 0)


def test_the_reference_and_the_authorisation_are_read_off_their_events() -> None:
    lifecycle = lifecycle_of(REFERENCE, Authorised())
    assert lifecycle.reference == REFERENCE
    assert lifecycle.authorised
    assert lifecycle_of(REFERENCE).authorised is False


def test_a_found_disturbance_is_open() -> None:
    lifecycle = lifecycle_of(REFERENCE, found())
    record = lifecycle.open
    assert record is not None
    assert record.number == 1
    assert record.status == Open()
    assert record.disturbance == found()


def test_a_restore_resolves_the_disturbance_as_restored() -> None:
    lifecycle = lifecycle_of(REFERENCE, found(), restored(1, RestoreMode.ATTENDED))
    assert lifecycle.open is None
    assert lifecycle.records[0].status == Restored(RestoreMode.ATTENDED, "ref-fp", "disturbed-fp")


def test_an_acceptance_resolves_it_as_accepted_with_the_entries_it_covered() -> None:
    lifecycle = lifecycle_of(
        REFERENCE,
        found(1, FP_A, change(PRE_COMMIT), change(PRE_REBASE)),
        ChangeAccepted(1, (PRE_REBASE,)),
    )
    assert lifecycle.open is None
    assert lifecycle.records[0].status == Accepted((PRE_REBASE,))


def test_finding_the_reference_again_clears_the_disturbance() -> None:
    lifecycle = lifecycle_of(REFERENCE, found(), ReferenceFound(1))
    assert lifecycle.open is None
    assert lifecycle.records[0].status == Cleared()


def test_a_restore_that_did_not_take_leaves_the_disturbance_open() -> None:
    lifecycle = lifecycle_of(REFERENCE, found(), RestoreDidNotTake(1, "read-only"))
    record = lifecycle.open
    assert record is not None
    assert record.status == RestoreFailed("read-only")


def test_a_failed_restore_can_still_be_restored_accepted_or_cleared() -> None:
    failed = (REFERENCE, found(), RestoreDidNotTake(1, "read-only"))
    assert lifecycle_of(*failed, restored(1, RestoreMode.ATTENDED)).open is None
    assert lifecycle_of(*failed, ChangeAccepted(1, (PRE_COMMIT,))).open is None
    assert lifecycle_of(*failed, ReferenceFound(1)).open is None


def test_the_same_post_image_found_again_re_reports_the_open_disturbance() -> None:
    once = lifecycle_of(REFERENCE, found(1, FP_A))
    again = lifecycle_of(REFERENCE, found(1, FP_A), found(1, FP_A))
    assert again == once
    assert len(again.records) == 1


def test_the_same_post_image_re_reports_a_disturbance_whose_restore_failed() -> None:
    lifecycle = lifecycle_of(REFERENCE, found(), RestoreDidNotTake(1, "x"), found(1, FP_A))
    assert len(lifecycle.records) == 1
    assert lifecycle.open is not None


def test_a_different_post_image_opens_the_next_number_and_supersedes_the_open_one() -> None:
    lifecycle = lifecycle_of(REFERENCE, found(1, FP_A), found(2, FP_B))
    assert [record.number for record in lifecycle.records] == [1, 2]
    assert lifecycle.records[0].status == Superseded()
    assert lifecycle.records[1].status == Open()
    assert lifecycle.open is lifecycle.records[1]


def test_at_most_one_disturbance_is_ever_open() -> None:
    lifecycle = lifecycle_of(REFERENCE, found(1, FP_A), found(2, FP_B), found(3, FP_C), restored(3))
    assert [record.number for record in lifecycle.records] == [1, 2, 3]
    assert lifecycle.records[0].status == Superseded()
    assert lifecycle.records[1].status == Superseded()
    assert sum(record.is_open for record in lifecycle.records) == 0
    again = lifecycle_of(REFERENCE, found(1, FP_A), found(2, FP_B), found(3, FP_C))
    assert sum(record.is_open for record in again.records) == 1


def test_the_same_post_image_after_a_resolution_is_a_new_disturbance() -> None:
    lifecycle = lifecycle_of(REFERENCE, found(1, FP_A), restored(1), found(2, FP_A))
    assert [record.number for record in lifecycle.records] == [1, 2]
    assert lifecycle.records[0].status == restored_status()
    assert lifecycle.open is lifecycle.records[1]


def test_numbering_gives_the_next_number_and_says_when_it_is_a_re_report() -> None:
    lifecycle = lifecycle_of(REFERENCE, found(1, FP_A), restored(1))
    fresh = lifecycle.numbering(FP_A)
    assert (fresh.n, fresh.re_report, fresh.earlier_disturbances) == (2, False, 1)
    open_one = lifecycle_of(REFERENCE, found(1, FP_A))
    assert open_one.numbering(FP_A).re_report
    assert open_one.numbering(FP_A).earlier_disturbances == 0
    assert not open_one.numbering(FP_B).re_report
    assert open_one.numbering(FP_B).n == 2


def test_an_accepted_disturbance_still_counts_as_an_earlier_one() -> None:
    lifecycle = lifecycle_of(REFERENCE, found(1, FP_A), ChangeAccepted(1, (PRE_COMMIT,)))
    assert lifecycle.numbering(FP_B).earlier_disturbances == 1


def test_the_counts_line_inputs_are_derived_from_the_records() -> None:
    lifecycle = lifecycle_of(
        REFERENCE,
        found(1, FP_A),
        restored(1, RestoreMode.UNATTENDED),
        found(2, FP_B),
        restored(2, RestoreMode.ATTENDED),
        found(3, FP_C),
        ChangeAccepted(3, (PRE_COMMIT,)),
        found(4, "fp-d"),
        ReferenceFound(4),
    )
    assert lifecycle.counts == Counts(
        disturbances=4, unattended_restores=1, attended_restores=1, false_stops=1
    )


def test_a_re_report_and_a_failed_restore_add_no_count() -> None:
    lifecycle = lifecycle_of(
        REFERENCE, found(1, FP_A), found(1, FP_A), RestoreDidNotTake(1, "x"), restored(1)
    )
    assert lifecycle.counts == Counts(1, 1, 0, 0)


def test_a_clean_exit_closes_the_reference_and_a_stopped_one_does_not() -> None:
    assert lifecycle_of(REFERENCE, ExitChecked(ExitOutcome.CLEAN, ())).closed
    stopped = lifecycle_of(REFERENCE, ExitChecked(ExitOutcome.STOPPED, (PRE_REBASE,)))
    assert not stopped.closed
    assert stopped.last_exit == ExitChecked(ExitOutcome.STOPPED, (PRE_REBASE,))


def test_a_clean_exit_after_a_stopped_one_closes_it() -> None:
    lifecycle = lifecycle_of(
        REFERENCE,
        ExitChecked(ExitOutcome.STOPPED, (PRE_REBASE,)),
        ExitChecked(ExitOutcome.CLEAN, ()),
    )
    assert lifecycle.closed


# --- logs no run could have written ------------------------------------------------------------


@pytest.mark.parametrize(
    ("events", "message"),
    [
        pytest.param(
            (REFERENCE, REFERENCE), "the reference was taken twice", id="reference taken twice"
        ),
        pytest.param(
            (found(),),
            "disturbance event before the reference was taken",
            id="disturbance before the reference",
        ),
        pytest.param(
            (ExitChecked(ExitOutcome.CLEAN, ()),),
            "exit event before the reference was taken",
            id="exit before the reference",
        ),
        pytest.param(
            (REFERENCE, found(2)),
            "disturbance 2 found where 1 was due",
            id="number out of sequence",
        ),
        pytest.param(
            (REFERENCE, found(1, FP_A), found(1, FP_B)),
            "disturbance 1 found where 2 was due",
            id="number reused",
        ),
        pytest.param(
            (REFERENCE, found(1, FP_A), found(3, FP_B)),
            "disturbance 3 found where 2 was due",
            id="number skipped",
        ),
        pytest.param(
            (REFERENCE, restored(1)),
            "restored event for disturbance 1, not open",
            id="restore with nothing open",
        ),
        pytest.param(
            (REFERENCE, found(), restored(2)),
            "restored event for disturbance 2, not open",
            id="restore of another number",
        ),
        pytest.param(
            (REFERENCE, found(), restored(1), restored(1)),
            "restored event for disturbance 1, not open",
            id="restore twice",
        ),
        pytest.param(
            (REFERENCE, found(1, FP_A), found(2, FP_B), ReferenceFound(1)),
            "cleared event for disturbance 1, not open",
            id="resolving a superseded disturbance",
        ),
        pytest.param(
            (REFERENCE, found(), ChangeAccepted(1, (PRE_REBASE,))),
            "accepted entries outside disturbance 1",
            id="accepting an entry the disturbance did not change",
        ),
        pytest.param(
            (REFERENCE, ExitChecked(ExitOutcome.CLEAN, ()), Authorised()),
            "authorised event after a clean exit",
            id="authorised after a clean exit",
        ),
        pytest.param(
            (REFERENCE, ExitChecked(ExitOutcome.CLEAN, ()), found()),
            "disturbance event after a clean exit",
            id="disturbance after a clean exit",
        ),
    ],
)
def test_a_log_no_run_could_have_written_is_refused(
    events: tuple[Event, ...], message: str
) -> None:
    with pytest.raises(LogError, match="^" + re.escape(message) + "$"):
        fold(events)


def test_authorising_before_the_reference_is_allowed() -> None:
    assert lifecycle_of(Authorised(), REFERENCE).authorised


def test_the_lifecycle_is_a_value_of_the_log_alone() -> None:
    events = (REFERENCE, Authorised(), found(1, FP_A), found(2, FP_B), restored(2))
    assert fold(events) == fold(list(events))
    assert fold(events[:3]) != fold(events)
    assert isinstance(fold(events), Lifecycle)


def test_no_state_is_kept_outside_the_events() -> None:
    events = (REFERENCE, found(1, FP_A), restored(1))
    before = fold(events)
    fold((REFERENCE, found(1, FP_B)))
    assert fold(events) == before


def test_the_logged_change_holds_no_state_contents() -> None:
    names = set(LoggedChange.__dataclass_fields__)
    assert names == {"entry", "kind", "eligibility"}
