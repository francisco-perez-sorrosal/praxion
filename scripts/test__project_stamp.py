"""Unit tests for `_project_stamp.py` -- the committed record of what Praxion last brought a
project to.

Pure values over JSON text: no filesystem, no git. Each test names one rule of how a stamp is
read, written or evolved.
"""

from __future__ import annotations

import json
from typing import Any

import _project_stamp as stamps
import pytest
from _exit_contract import EXIT_ENVIRONMENT
from _project_answers import Answers
from _project_surface import (
    Capability,
    CreateIfAbsent,
    HookSlot,
    Klass,
    Mode,
    Placement,
    Scope,
    SurfaceSpec,
)

CURRENT = "0.70.0"
BASELINE = "a" * 64
OTHER_BASELINE = "b" * 64

GITIGNORE = SurfaceSpec(
    id="gitignore",
    scope=Scope.COMMITTED,
    klass=Klass.MACHINERY,
    policy=CreateIfAbsent(".gitignore", "templates/gitignore"),
    since="0.60.0",
    changed_in="0.70.0",
)
PRE_COMMIT = SurfaceSpec(
    id="hook:pre-commit",
    scope=Scope.LOCAL,
    klass=Klass.MACHINERY,
    policy=HookSlot("pre-commit"),
    since="0.60.0",
    changed_in="0.60.0",
)
CONTRACT_SURFACES = (GITIGNORE, PRE_COMMIT)


def _stamp(**changes: Any) -> stamps.Stamp:
    fields: dict[str, Any] = {
        "contract": CURRENT,
        "profile": stamps.Profile.MANAGED,
        "first": stamps.FirstOnboarding(version="0.68.0", at="2026-11-24T10:00:00Z"),
        "answers": Answers(
            Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE, Capability.ARCH})
        ),
        "surfaces": {GITIGNORE.id: stamps.SurfaceRecord(BASELINE)},
    }
    return stamps.Stamp(**{**fields, **changes})


def _document(**changes: Any) -> dict[str, Any]:
    document = json.loads(stamps.render_stamp(_stamp()))
    document.update(changes)
    return document


def _parse(document: Any, current: str = CURRENT) -> stamps.StampReading:
    return stamps.parse_stamp(json.dumps(document), CONTRACT_SURFACES, current)


def _render_text(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=2, sort_keys=True) + "\n"


# --- Round trip and determinism --------------------------------------------------------------


def test_a_rendered_stamp_parses_back_to_the_same_value_and_the_same_bytes():
    rendered = stamps.render_stamp(_stamp())

    reading = stamps.parse_stamp(rendered.decode(), CONTRACT_SURFACES, CURRENT)

    assert reading == _stamp()
    assert stamps.render_stamp(reading) == rendered


def test_rendering_the_same_stamp_twice_yields_identical_bytes():
    assert stamps.render_stamp(_stamp()) == stamps.render_stamp(_stamp())


def test_setting_a_baseline_to_the_one_recorded_changes_no_byte():
    stamp = _stamp()

    again = stamp.with_baseline(GITIGNORE, BASELINE)

    assert stamps.render_stamp(again) == stamps.render_stamp(stamp)


def test_the_rendered_stamp_has_the_documented_top_level_shape():
    document = json.loads(stamps.render_stamp(_stamp()))

    assert document == {
        "schema": 2,
        "contract": CURRENT,
        "plugin": "praxion",
        "profile": "managed",
        "first": {"version": "0.68.0", "at": "2026-11-24T10:00:00Z"},
        "answers": {"mode": "full", "placement": "in-repo", "capabilities": ["core", "arch"]},
        "surfaces": {"gitignore": {"baseline": BASELINE}},
    }


def test_a_surface_records_one_baseline_and_no_kept_decision():
    stamp = _stamp().with_baseline(GITIGNORE, OTHER_BASELINE)

    document = json.loads(stamps.render_stamp(stamp))

    assert document["surfaces"] == {"gitignore": {"baseline": OTHER_BASELINE}}


def test_a_first_apply_with_no_baselines_renders_an_empty_surface_map():
    stamp = _stamp(surfaces={}, first=stamps.NOT_RECORDED)

    document = json.loads(stamps.render_stamp(stamp))

    assert document["surfaces"] == {}
    assert document["first"] == {"version": None, "at": None}


# --- Evolution: unknown keys survive ---------------------------------------------------------


def test_unknown_top_level_keys_are_written_back_byte_for_byte():
    text = _render_text(_document(added_later={"b": [1, 2], "a": "x"}, zeta=3))

    reading = stamps.parse_stamp(text, CONTRACT_SURFACES, CURRENT)

    assert stamps.render_stamp(reading).decode() == text


def test_unknown_keys_on_a_surface_are_written_back_and_survive_a_new_baseline():
    surfaces = {"gitignore": {"baseline": BASELINE, "origin": {"kind": "template"}}}
    text = _render_text(_document(surfaces=surfaces))

    reading = stamps.parse_stamp(text, CONTRACT_SURFACES, CURRENT)
    updated = json.loads(stamps.render_stamp(reading.with_baseline(GITIGNORE, OTHER_BASELINE)))

    assert stamps.render_stamp(reading).decode() == text
    assert updated["surfaces"]["gitignore"] == {
        "baseline": OTHER_BASELINE,
        "origin": {"kind": "template"},
    }


def test_an_old_pins_script_adding_its_keys_to_a_current_stamp_leaves_it_a_current_stamp():
    document = _document(
        onboarded_with_version="0.68.0",
        onboarded_at="2026-11-25T05:18:24Z",
        artifacts={"hooks": ["pre-commit"]},
    )

    reading = _parse(document)

    assert isinstance(reading, stamps.Stamp)
    assert reading.first == _stamp().first
    assert json.loads(stamps.render_stamp(reading)) == document


@pytest.mark.parametrize(
    ("build", "known_name"),
    [
        (lambda: _stamp(unknown_keys={"contract": '"0.1.0"'}), "contract"),
        (lambda: stamps.SurfaceRecord(BASELINE, {"baseline": '"x"'}), "baseline"),
    ],
)
def test_an_unknown_key_may_not_reuse_a_known_name(build, known_name):
    with pytest.raises(ValueError, match=known_name):
        build()


# --- Ahead: a newer Praxion's stamp ----------------------------------------------------------


@pytest.mark.parametrize(
    "document",
    [
        {"schema": 3, "contract": "0.80.0", "anything": "a schema-2 reader cannot read"},
        {"schema": 3, "contract": "0.80.0"},
    ],
)
def test_a_higher_schema_is_ahead_whatever_else_it_holds(document):
    assert _parse(document) == stamps.Ahead("0.80.0")


def test_a_newer_contract_is_ahead():
    assert _parse(_document(contract="0.71.0")) == stamps.Ahead("0.71.0")


@pytest.mark.parametrize(
    ("recorded", "current", "is_ahead"),
    [
        ("0.100.0", "0.70.0", True),
        ("0.9.0", "0.10.0", False),
        ("1.0.0", "0.99.99", True),
        ("0.70.0", "0.70.0", False),
        ("0.69.5", "0.70.0", False),
    ],
)
def test_contract_versions_are_compared_as_dotted_integers(recorded, current, is_ahead):
    reading = _parse(_document(contract=recorded), current=current)

    assert isinstance(reading, stamps.Ahead) is is_ahead


def test_an_older_contract_reads_as_a_current_shape_stamp_at_that_contract():
    reading = _parse(_document(contract="0.65.0"))

    assert reading == _stamp(contract="0.65.0")


# --- Legacy: stamps from before baselines ----------------------------------------------------


def test_a_stamp_with_no_schema_is_a_v1_stamp_carrying_its_first_onboarding():
    v1 = {
        "plugin": "i-am@bit-agora",
        "onboarded_with_version": "0.68.0",
        "onboarded_at": "2026-11-25T05:18:24Z",
        "scope": "user",
        "artifacts": {"hooks": ["pre-commit"]},
    }

    reading = _parse(v1)

    assert reading == stamps.LegacyStamp(
        stamps.FirstOnboarding(version="0.68.0", at="2026-11-25T05:18:24Z")
    )


def test_a_v1_stamp_is_legacy_even_when_its_version_is_newer_than_the_reader():
    reading = _parse({"onboarded_with_version": "9.0.0"})

    assert reading == stamps.LegacyStamp(stamps.FirstOnboarding(version="9.0.0", at=None))


def test_a_v1_stamp_whose_version_was_not_captured_is_legacy_with_the_version_not_known():
    reading = _parse({"onboarded_with_version": "unknown", "onboarded_at": "2026-11-25T05:18:24Z"})

    assert reading == stamps.LegacyStamp(
        stamps.FirstOnboarding(version=None, at="2026-11-25T05:18:24Z")
    )


@pytest.mark.parametrize(
    "v1",
    [
        {"onboarded_at": "2026-11-25"},
        {"onboarded_with_version": 68, "onboarded_at": None},
        {},
    ],
)
def test_a_v1_stamp_recording_nothing_readable_has_no_first_onboarding_recorded(v1):
    assert _parse(v1) == stamps.LegacyStamp(stamps.NOT_RECORDED)


# --- Committed scope only --------------------------------------------------------------------


def test_a_stamp_recording_a_local_surface_is_unreadable():
    document = _document(surfaces={"hook:pre-commit": {"baseline": BASELINE}})

    with pytest.raises(stamps.StampUnreadable, match="local surface"):
        _parse(document)


def test_a_baseline_for_a_local_surface_is_refused():
    with pytest.raises(ValueError, match="only a committed surface"):
        _stamp().with_baseline(PRE_COMMIT, BASELINE)


def test_a_stamp_naming_a_surface_the_contract_does_not_know_is_unreadable():
    document = _document(surfaces={"not-a-surface": {"baseline": BASELINE}})

    with pytest.raises(stamps.StampUnreadable, match="does not know"):
        _parse(document)


# --- Unreadable stamps -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("{not json", "Expecting"),
        ("[]", "JSON object"),
        ('{"schema": 2, "schema": 2}', "more than once"),
        (json.dumps(_document(schema=True)), "schema"),
        (json.dumps(_document(schema=1)), "schema"),
        (json.dumps(_document(schema="2")), "schema"),
        (json.dumps(_document(contract="0.70.x")), "dotted integers"),
        (json.dumps({"schema": 3, "contract": "next"}), "dotted integers"),
        (json.dumps(_document(plugin="i-am@bit-agora")), "plugin"),
        (json.dumps(_document(profile="team")), "team"),
        (json.dumps(_document(first={"version": None, "at": None, "by": "x"})), "first"),
        (json.dumps(_document(first={"version": None, "at": "yesterday"})), "ISO-8601"),
        (
            json.dumps(
                _document(
                    answers={"mode": "hackathon", "placement": "sidecar", "capabilities": ["core"]}
                )
            ),
            "cannot be used with",
        ),
        (
            json.dumps(
                _document(answers={"mode": "full", "placement": "in-repo", "capabilities": []})
            ),
            "core",
        ),
        (
            json.dumps(
                _document(
                    answers={"mode": "full", "placement": "in-repo", "capabilities": ["core"] * 2}
                )
            ),
            "distinct",
        ),
        (json.dumps(_document(surfaces={"gitignore": {"baseline": "abc"}})), "sha256"),
        (json.dumps(_document(surfaces={"gitignore": "abc"})), "object"),
    ],
)
def test_a_malformed_stamp_is_unreadable_and_names_what_is_wrong(text, names):
    with pytest.raises(stamps.StampUnreadable, match=names) as raised:
        stamps.parse_stamp(text, CONTRACT_SURFACES, CURRENT)

    assert raised.value.status == EXIT_ENVIRONMENT
    assert raised.value.code == "record-unreadable"
