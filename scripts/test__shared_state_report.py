"""Tests for `_shared_state_report.py`: what a disturbance report says, and what it never prints.

Pure values built in the test; no file is read and no process is started.
"""

from __future__ import annotations

import itertools
import secrets
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared_state import (  # noqa: E402
    HOOKS_PATH_KEY,
    MERGE_DRIVER_KEY,
    Absent,
    AgentReturn,
    Change,
    ChangeKind,
    Directory,
    Entry,
    Exit,
    File,
    Link,
    NotPraxionOwn,
    OwnKind,
    PraxionOwn,
    Recheck,
    Refusal,
    ShellCommit,
    StepCommit,
    StepReturn,
    Store,
    Surface,
    Unreadable,
    Values,
)
from _shared_state_log import (  # noqa: E402
    Accepted,
    Cleared,
    DisturbanceFound,
    LoggedChange,
    Open,
    Record,
    Restored,
    RestoreFailed,
    RestoreMode,
    Superseded,
)
from _shared_state_report import (  # noqa: E402
    CAUSE,
    CHECKOUT_COMMAND,
    ENTRY_CAP_PER_SURFACE,
    MANAGED_COMMAND,
    DisturbanceReport,
    Report,
    ReportedChange,
    render_report,
)

SLUG = "environment-safety"
STORE = Path("/work/.ai-work") / SLUG / "shared-state"
TAKEN_AT = "2026-11-30T09:00:00Z"
STEP_41 = StepReturn(step="41", request="s41-a1", agent="implementer")
OWN = PraxionOwn(OwnKind.COMPOSED_HOOK)
NOT_OWN = NotPraxionOwn(Refusal.FOREIGN_BYTES)
ABSENT = Absent()
FORMS = ("short", "full")

PRE_REBASE = Entry(Surface.HOOKS, "pre-rebase")
CREDENTIAL = Entry(Surface.GIT_CONFIG, "credential.helper")
DRIVER = Entry(Surface.GIT_CONFIG, MERGE_DRIVER_KEY)
SETTINGS = Entry(Surface.CLAUDE, "settings.json")

CHECK_POINTS = (
    STEP_41,
    StepCommit(step="41", request="s41-a1"),
    ShellCommit(),
    AgentReturn(agent="systems-architect"),
    Exit(),
    Recheck(),
)


def reported(
    entry: Entry = PRE_REBASE,
    before=ABSENT,
    after=None,
    kind: ChangeKind = ChangeKind.ADDED,
    eligibility=NOT_OWN,
) -> ReportedChange:
    after = File("sha-new", True) if after is None else after
    return ReportedChange(Change(entry, before, after, kind), eligibility)


def report_of(
    *changes: ReportedChange,
    n: int = 1,
    check_point=STEP_41,
    handling=None,
    authorised: bool = True,
    earlier: tuple[Record, ...] = (),
) -> DisturbanceReport:
    return DisturbanceReport(
        slug=SLUG,
        n=n,
        check_point=check_point,
        changes=changes or (reported(),),
        reference_taken_at=TAKEN_AT,
        handling=Open() if handling is None else handling,
        authorised=authorised,
        earlier=earlier,
        store_dir=STORE,
    )


def rendered(*args, **kwargs) -> Report:
    return render_report(report_of(*args, **kwargs))


def earlier_record(number: int = 1, status=None, entry: Entry = DRIVER) -> Record:
    found = DisturbanceFound(
        number, STEP_41, (LoggedChange(entry, ChangeKind.VALUE_CHANGED, OWN),), f"fp-{number}"
    )
    return Record(
        number, found, Restored(RestoreMode.UNATTENDED, "r", "d") if status is None else status
    )


# --- what every report states ------------------------------------------------------------------


@pytest.mark.parametrize("form", FORMS)
def test_both_forms_state_the_cause_the_reference_time_and_the_store(form: str) -> None:
    text = getattr(rendered(), form)
    assert CAUSE in text
    assert TAKEN_AT in text
    assert str(STORE) in text


WHERE_FOUND = {
    STEP_41: ("step 41", "implementer", "before its gate"),
    StepCommit(step="41", request="s41-a1"): ("step 41", "after its gate", "during the gate's run"),
    ShellCommit(): ("commit", "shell"),
    AgentReturn(agent="systems-architect"): ("systems-architect", "outside the step loop"),
    Exit(): ("exit", "before the merge", "per-step checks missed"),
    Recheck(): ("by hand",),
}


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize(
    ("check_point", "phrase"),
    [(point, phrase) for point, phrases in WHERE_FOUND.items() for phrase in phrases],
    ids=lambda value: value if isinstance(value, str) else type(value).__name__,
)
def test_each_check_point_is_named_where_it_ran(check_point, phrase: str, form: str) -> None:
    text = getattr(rendered(check_point=check_point), form)
    assert phrase in text


@pytest.mark.parametrize("form", FORMS)
def test_each_changed_entry_is_named_by_surface_name_and_kind(form: str) -> None:
    gone = reported(SETTINGS, File("a", False), Absent(), ChangeKind.REMOVED)
    moved = reported(CREDENTIAL, Values("f", None), Values("g", None), ChangeKind.VALUE_CHANGED)
    text = getattr(rendered(reported(), moved, gone), form)
    assert "hooks:pre-rebase: added" in text
    assert "git-config:credential.helper: value-changed" in text
    assert "claude:settings.json: removed" in text


@pytest.mark.parametrize("form", FORMS)
def test_an_entry_says_whether_it_may_be_restored_unattended_and_if_not_why(form: str) -> None:
    own = reported(PRE_REBASE, eligibility=OWN)
    foreign = reported(SETTINGS, eligibility=NotPraxionOwn(Refusal.CLAUDE_FILE))
    text = getattr(rendered(own, foreign), form)
    assert "May be restored unattended (Praxion's own: composed-hook)" in text
    assert "Not restorable unattended: claude-file" in text


@pytest.mark.parametrize("reason", list(Refusal), ids=lambda reason: reason.value)
def test_every_refusal_has_a_sentence_of_its_own(reason: Refusal) -> None:
    text = rendered(reported(eligibility=NotPraxionOwn(reason))).full
    assert f"Not restorable unattended: {reason.value}, " in text


# --- whether a restore ran ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "phrase"),
    [
        (Open(), "no restore ran; the disturbance is open"),
        (Restored(RestoreMode.UNATTENDED, "r", "d"), "a restore ran (unattended)"),
        (Restored(RestoreMode.ATTENDED, "r", "d"), "a restore ran (attended)"),
        (RestoreFailed("hooks dir is read-only"), "did not take (hooks dir is read-only)"),
        (Accepted((PRE_REBASE,)), "accepted as intended for hooks:pre-rebase"),
        (Cleared(), "equal to the reference again"),
        (Superseded(), "a later, different disturbance"),
    ],
    ids=lambda value: type(value).__name__ if not isinstance(value, str) else "phrase",
)
@pytest.mark.parametrize("form", FORMS)
def test_the_report_says_whether_a_restore_ran(status, phrase, form: str) -> None:
    text = getattr(rendered(handling=status), form)
    assert phrase in text


def test_an_open_disturbance_says_why_nothing_may_run_unattended() -> None:
    text = rendered(reported(eligibility=NOT_OWN), authorised=False, check_point=Exit()).short
    assert "did not authorise unattended restores" in text
    assert "the exit never restores" in text
    assert "not every changed entry is Praxion's own" in text


def test_an_open_disturbance_that_may_be_restored_unattended_gives_no_such_reason() -> None:
    text = rendered(reported(eligibility=OWN)).short
    assert "No restore may run unattended" not in text


# --- the choices -------------------------------------------------------------------------------


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("verb", ["restore", "accept", "check"])
@pytest.mark.parametrize("command", [MANAGED_COMMAND, CHECKOUT_COMMAND])
def test_each_choice_comes_with_its_command_in_both_spellings(
    command: str, verb: str, form: str
) -> None:
    text = getattr(rendered(), form)
    assert f"{command} {verb} {SLUG}" in text


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("choice", ["restore:", "accept as intended:", "investigate:"])
def test_the_three_choices_are_offered(choice: str, form: str) -> None:
    assert choice in getattr(rendered(), form)


# --- the cap -----------------------------------------------------------------------------------


def hooks(count: int) -> list[ReportedChange]:
    return [reported(Entry(Surface.HOOKS, f"hook-{index:02d}")) for index in range(count)]


def test_the_short_form_caps_its_entries_per_surface_and_counts_the_rest() -> None:
    extra = 5
    total = ENTRY_CAP_PER_SURFACE + extra
    report = rendered(*hooks(total))
    shown = [line for line in report.short.splitlines() if line.startswith("  - hooks:")]
    assert len(shown) == ENTRY_CAP_PER_SURFACE
    assert f"and {extra} more under hooks" in report.short
    assert f"hooks ({total}):" in report.short
    assert str(STORE / "DISTURBANCE_1.md") in report.short


def test_the_cap_is_per_surface_and_the_full_form_lists_everything() -> None:
    claude = [reported(Entry(Surface.CLAUDE, f"file-{index}")) for index in range(3)]
    report = rendered(*hooks(ENTRY_CAP_PER_SURFACE + 2), *claude)
    assert all(f"claude:file-{index}" in report.short for index in range(3))
    full_entries = [line for line in report.full.splitlines() if line.startswith("  - ")]
    assert len(full_entries) == ENTRY_CAP_PER_SURFACE + 2 + 3
    assert "more under" not in report.full


def test_a_surface_at_the_cap_is_shown_whole() -> None:
    report = rendered(*hooks(ENTRY_CAP_PER_SURFACE))
    assert "more under" not in report.short


# --- a second disturbance ----------------------------------------------------------------------


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize(
    "phrase",
    [
        "disturbance 2",
        "Disturbance 1: a restore ran (unattended)",
        "root-cause",
        "No restore may run unattended here: an earlier disturbance",
    ],
)
def test_a_second_disturbance_names_the_first_its_handling_and_asks_for_a_root_cause(
    phrase: str, form: str
) -> None:
    text = getattr(rendered(n=2, earlier=(earlier_record(),)), form)
    assert phrase in text


def test_the_full_form_lists_the_entries_of_an_earlier_disturbance() -> None:
    report = rendered(n=2, earlier=(earlier_record(),))
    assert f"git-config:{MERGE_DRIVER_KEY}: value-changed" in report.full


def test_the_short_form_names_an_earlier_disturbance_by_number_not_by_entry() -> None:
    earlier = earlier_record(1, Accepted((PRE_REBASE,)), entry=PRE_REBASE)
    report = rendered(reported(SETTINGS, eligibility=NOT_OWN), n=2, earlier=(earlier,))
    assert "pre-rebase" not in report.short.replace("hooks:pre-rebase", "")
    assert "pre-rebase" in report.full
    assert "accepted as intended" in report.short


@pytest.mark.parametrize("form", FORMS)
def test_a_first_disturbance_asks_for_no_root_cause(form: str) -> None:
    text = getattr(rendered(), form)
    assert "root-cause" not in text


def test_the_report_refuses_records_that_do_not_precede_it() -> None:
    with pytest.raises(ValueError, match=r"follows records 1 to 2"):
        report_of(n=3, earlier=(earlier_record(1),))
    with pytest.raises(ValueError, match=r"at least one changed entry"):
        DisturbanceReport(SLUG, 1, STEP_41, (), TAKEN_AT, Open(), True, (), STORE)


# --- what a report never prints ----------------------------------------------------------------


def test_the_values_of_praxions_own_keys_are_shown() -> None:
    driver = reported(
        DRIVER,
        Values("fp-a", ("old-driver",)),
        Values("fp-b", ("new-driver",)),
        ChangeKind.VALUE_CHANGED,
    )
    hooks_path = reported(
        Entry(Surface.GIT_CONFIG, HOOKS_PATH_KEY),
        Absent(),
        Values("fp-c", ("/h",)),
        ChangeKind.ADDED,
    )
    text = rendered(driver, hooks_path).short
    assert 'reference value: ["old-driver"]; now: ["new-driver"]' in text
    assert 'reference value: absent; now: ["/h"]' in text


@pytest.mark.parametrize("form", FORMS)
def test_the_values_of_any_other_key_are_not_shown_even_when_the_state_holds_them(
    form: str,
) -> None:
    other = reported(
        CREDENTIAL,
        Values("fp-a", ("helper-before",)),
        Values("fp-b", ("helper-after",)),
        ChangeKind.VALUE_CHANGED,
    )
    text = getattr(rendered(other), form)
    assert "helper-before" not in text
    assert "helper-after" not in text
    assert "git-config:credential.helper" in text


@pytest.mark.parametrize("form", FORMS)
def test_a_credential_in_a_key_names_userinfo_is_masked(form: str) -> None:
    token = secrets.token_hex(8)
    key = Entry(Surface.GIT_CONFIG, f"url.https://user:{token}@host/.insteadof")
    text = getattr(rendered(reported(key, Absent(), Values("f", None), ChangeKind.ADDED)), form)
    assert token not in text
    assert "url.https://***@host/.insteadof" in text


@pytest.mark.parametrize("form", FORMS)
def test_an_unreadable_entry_says_what_could_not_be_read_and_why(form: str) -> None:
    unreadable = reported(
        Entry(Surface.CLAUDE, "settings.json"),
        File("a", False),
        Unreadable("permission denied\nwhile opening it"),
        ChangeKind.UNREADABLE,
        NotPraxionOwn(Refusal.UNREADABLE),
    )
    text = getattr(rendered(unreadable), form)
    assert "claude:settings.json: unreadable" in text
    assert "could not read it: permission denied while opening it" in text


def planted_states(secret: str) -> dict[str, tuple]:
    """For each shape of entry state, a before and an after that carry the secret in every field
    a reader could mistake for content: digests, targets, fingerprints, values."""
    return {
        "file": (File(secret, True), File(secret + "x", False)),
        "link": (Link(secret, secret), Link(secret + "x", secret + "y")),
        "values": (Values(secret, (secret,)), Values(secret + "x", (secret, secret))),
        "values-not-kept": (Values(secret, None), Values(secret + "x", None)),
        "directory": (Directory(), File(secret, False)),
        "store": (Store(), Directory()),
        "absent": (File(secret, False), Absent()),
        "added": (Absent(), File(secret, True)),
    }


@pytest.mark.parametrize("shape", sorted(planted_states("s")))
@pytest.mark.parametrize("check_point", CHECK_POINTS, ids=lambda point: type(point).__name__)
@pytest.mark.parametrize("form", FORMS)
def test_a_secret_planted_in_every_watched_entry_reaches_no_output(
    shape, check_point, form: str
) -> None:
    secret = "SECRET-" + secrets.token_hex(12)
    before, after = planted_states(secret)[shape]
    changes = tuple(
        reported(Entry(surface, f"{surface.value}-entry"), before, after, ChangeKind.BYTES_CHANGED)
        for surface in Surface
    )
    foreign_config = reported(CREDENTIAL, before, after, ChangeKind.VALUE_CHANGED)
    praxion_key_fingerprint_only = reported(
        DRIVER, Values(secret, None), Values(secret + "x", None), ChangeKind.VALUE_CHANGED
    )
    report = rendered(
        *changes,
        foreign_config,
        praxion_key_fingerprint_only,
        check_point=check_point,
        n=2,
        earlier=(earlier_record(),),
    )
    text = getattr(report, form)
    assert secret not in text


@pytest.mark.parametrize(
    ("before_shape", "after_shape"),
    list(itertools.product(sorted(planted_states("s")), repeat=2)),
)
def test_a_secret_in_any_pairing_of_states_reaches_no_output(before_shape, after_shape) -> None:
    secret = "SECRET-" + secrets.token_hex(12)
    states = planted_states(secret)
    change = reported(CREDENTIAL, states[before_shape][0], states[after_shape][1])
    report = rendered(change)
    assert secret not in report.short + report.full
