"""Unit tests for `_project_answers.py` -- the judgment choices a project is set up with.

Pure values: no filesystem, no git. Each test names one rule of how answers are decided.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import _project_answers as answers
import pytest
from _exit_contract import EXIT_REFUSED, EXIT_USAGE
from _project_surface import Capability, Mode, Placement

CORE = Capability.CORE
OBSERVABILITY = Capability.OBSERVABILITY

NO_SIGNALS = answers.DetectedSignals(
    new_project=False,
    stack_detected=False,
    architecture_documented=False,
    ml_signals=False,
    obsidian_available=False,
)


def _signals(**on: bool) -> answers.DetectedSignals:
    return dataclasses.replace(NO_SIGNALS, **on)


def _first_setup(signals: answers.DetectedSignals = NO_SIGNALS, **flags: Any) -> answers.Answers:
    return answers.Answers.parse(answers.AnswerFlags(**flags), answers.NotSetUp(signals))


def _recorded(
    mode: Mode = Mode.FULL,
    placement: Placement = Placement.IN_REPO,
    *extra: Capability,
) -> answers.Answers:
    return answers.Answers(mode, placement, frozenset({CORE, *extra}))


# --- Mode x placement legality ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "placement", "legal"),
    [
        ("full", "in-repo", True),
        ("full", "sidecar", True),
        ("hackathon", "in-repo", True),
        ("hackathon", "sidecar", False),
    ],
)
def test_every_mode_and_placement_pair_is_judged_by_the_legality_matrix(
    mode: str, placement: str, legal: bool
) -> None:
    if legal:
        parsed = _first_setup(mode=mode, placement=placement)
        assert (parsed.mode.value, parsed.placement.value) == (mode, placement)
        return
    with pytest.raises(answers.InvalidAnswers) as refused:
        _first_setup(mode=mode, placement=placement)
    assert refused.value.code == "illegal-combination"
    assert refused.value.status == EXIT_USAGE
    assert refused.value.cause == "--mode hackathon cannot be used with --placement sidecar."


def test_an_illegal_pair_cannot_be_constructed_directly_either() -> None:
    with pytest.raises(answers.InvalidAnswers, match="cannot be used with"):
        answers.Answers(Mode.HACKATHON, Placement.SIDECAR, frozenset({CORE}))


def test_answers_always_carry_core_and_only_capabilities() -> None:
    with pytest.raises(ValueError, match="core"):
        answers.Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.ARCH}))
    with pytest.raises(ValueError, match="Capability"):
        answers.Answers(Mode.FULL, Placement.IN_REPO, frozenset({CORE, "arch"}))  # type: ignore[arg-type]


# --- Default capabilities --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "on", "expected"),
    [
        (Mode.FULL, {}, {Capability.ARCH}),
        (Mode.FULL, {"architecture_documented": True}, set()),
        (Mode.FULL, {"stack_detected": True}, {Capability.ARCH, Capability.QUALITY}),
        (Mode.FULL, {"new_project": True}, {Capability.ARCH, Capability.TESTS}),
        (Mode.FULL, {"ml_signals": True}, {Capability.ARCH, Capability.ML}),
        (Mode.FULL, {"obsidian_available": True}, {Capability.ARCH, Capability.OBSIDIAN}),
        (Mode.HACKATHON, {}, set()),
        (
            Mode.HACKATHON,
            {
                "new_project": True,
                "stack_detected": True,
                "ml_signals": True,
                "obsidian_available": True,
            },
            set(),
        ),
    ],
    ids=[
        "full-nothing-detected",
        "full-architecture-already-documented",
        "full-stack",
        "full-new-project",
        "full-ml",
        "full-obsidian",
        "hackathon-nothing-detected",
        "hackathon-everything-detected",
    ],
)
def test_the_default_capabilities_follow_the_mode_and_the_detected_signals(
    mode: Mode, on: dict[str, bool], expected: set[Capability]
) -> None:
    assert answers.default_capabilities(mode, _signals(**on)) == {CORE, OBSERVABILITY, *expected}


def test_ci_and_aac_are_never_a_default() -> None:
    everything = _signals(
        new_project=True, stack_detected=True, ml_signals=True, obsidian_available=True
    )
    defaults = answers.default_capabilities(Mode.FULL, everything)
    assert Capability.CI not in defaults
    assert Capability.AAC not in defaults


def test_a_first_setup_with_no_flags_is_full_in_repo_with_the_default_capabilities() -> None:
    signals = _signals(new_project=True, ml_signals=True)

    parsed = _first_setup(signals)

    assert parsed == answers.Answers(
        Mode.FULL, Placement.IN_REPO, answers.default_capabilities(Mode.FULL, signals)
    )


def test_a_first_hackathon_setup_derives_the_hackathon_defaults() -> None:
    parsed = _first_setup(_signals(new_project=True), mode="hackathon")

    assert parsed.capabilities == {CORE, OBSERVABILITY}


# --- Capability flags ------------------------------------------------------------------------


def test_with_and_without_take_comma_separated_and_repeated_ids_and_without_applies_last() -> None:
    parsed = _first_setup(
        with_capabilities=("aac,ci", "ml"), without_capabilities=("ci", "observability,arch")
    )

    assert parsed.capabilities == {CORE, Capability.AAC, Capability.ML}


@pytest.mark.parametrize("named", ["core", "docs", ""])
@pytest.mark.parametrize("option", ["with_capabilities", "without_capabilities"])
def test_an_unknown_capability_or_core_is_a_usage_error_naming_the_known_ones(
    option: str, named: str
) -> None:
    with pytest.raises(answers.InvalidAnswers) as refused:
        _first_setup(**{option: (f"arch,{named}",)})

    assert refused.value.code == "unknown-capability"
    assert refused.value.status == EXIT_USAGE
    assert refused.value.cause == (
        f"unknown capability '{named}'. "
        "Known: observability, arch, quality, tests, ci, aac, ml, obsidian, codex, cursor."
    )


@pytest.mark.parametrize(("option", "value"), [("mode", "lean"), ("placement", "outside")])
def test_an_unknown_mode_or_placement_is_a_usage_error(option: str, value: str) -> None:
    with pytest.raises(answers.InvalidAnswers) as refused:
        _first_setup(**{option: value})

    assert refused.value.code == "usage"
    assert f"--{option}" in refused.value.cause
    assert value in refused.value.cause


# --- Profile presets -------------------------------------------------------------------------

EVERYTHING = frozenset(Capability)
DETECTED = _signals(new_project=True, stack_detected=True)


def test_without_a_profile_a_first_setup_takes_the_defaults_and_standard_names_them() -> None:
    assert _first_setup(DETECTED, profile="standard") == _first_setup(DETECTED)


def test_the_minimal_profile_is_core_alone_whatever_was_detected() -> None:
    assert _first_setup(DETECTED, profile="minimal").capabilities == {CORE}


def test_the_all_profile_is_every_capability_a_full_project_offers() -> None:
    assert _first_setup(profile="all").capabilities == EVERYTHING


def test_the_all_profile_in_hackathon_mode_is_the_set_hackathon_always_has() -> None:
    parsed = _first_setup(mode="hackathon", profile="all")

    assert parsed.capabilities == {CORE, OBSERVABILITY}


def test_with_and_without_adjust_the_profile_they_are_given_beside() -> None:
    parsed = _first_setup(profile="minimal", with_capabilities=("arch",))
    everything_but = _first_setup(profile="all", without_capabilities=("ci,aac",))

    assert parsed.capabilities == {CORE, Capability.ARCH}
    assert everything_but.capabilities == EVERYTHING - {Capability.CI, Capability.AAC}


def test_standard_on_a_recorded_project_keeps_what_it_has_and_the_others_replace_it() -> None:
    recorded = _recorded(Mode.FULL, Placement.IN_REPO, Capability.ARCH)

    def with_profile(profile: str) -> frozenset[Capability]:
        return answers.Answers.parse(answers.AnswerFlags(profile=profile), recorded).capabilities

    assert with_profile("standard") == recorded.capabilities
    assert with_profile("minimal") == {CORE}
    assert with_profile("all") == EVERYTHING


def test_an_unknown_profile_is_a_usage_error_naming_the_known_ones() -> None:
    with pytest.raises(answers.InvalidAnswers) as refused:
        _first_setup(profile="everything")

    assert refused.value.code == "usage"
    assert refused.value.cause == (
        "--profile must be minimal or standard or all (got 'everything')."
    )


# --- Recorded answers ------------------------------------------------------------------------


def test_recorded_answers_win_over_silence() -> None:
    recorded = _recorded(Mode.FULL, Placement.SIDECAR, Capability.AAC)

    assert answers.Answers.parse(answers.AnswerFlags(), recorded) == recorded


def test_flags_that_repeat_the_recorded_answers_change_nothing() -> None:
    recorded = _recorded(Mode.HACKATHON, Placement.IN_REPO, OBSERVABILITY)
    flags = answers.AnswerFlags(mode="hackathon", placement="in-repo")

    assert answers.Answers.parse(flags, recorded) == recorded


def test_with_and_without_adjust_the_recorded_capabilities() -> None:
    recorded = _recorded(Mode.FULL, Placement.IN_REPO, Capability.ARCH, Capability.QUALITY)
    flags = answers.AnswerFlags(with_capabilities=("tests",), without_capabilities=("quality",))

    parsed = answers.Answers.parse(flags, recorded)

    assert parsed.capabilities == {CORE, Capability.ARCH, Capability.TESTS}


def test_full_mode_on_a_recorded_hackathon_project_is_a_promotion() -> None:
    recorded = _recorded(Mode.HACKATHON, Placement.IN_REPO, OBSERVABILITY)

    parsed = answers.Answers.parse(answers.AnswerFlags(mode="full"), recorded)

    assert parsed == dataclasses.replace(recorded, mode=Mode.FULL)


@pytest.mark.parametrize("placement", [Placement.IN_REPO, Placement.SIDECAR])
def test_hackathon_mode_on_a_recorded_full_project_is_refused(placement: Placement) -> None:
    with pytest.raises(answers.AnswersRefused) as refused:
        answers.Answers.parse(
            answers.AnswerFlags(mode="hackathon"), _recorded(Mode.FULL, placement)
        )

    assert refused.value.code == "mode-change"
    assert refused.value.status == EXIT_REFUSED
    assert refused.value.cause == (
        "this project is in full mode; --mode hackathon would turn it back into a hackathon project."
    )
    assert refused.value.fixes == (
        "keep full mode (omit --mode), or remove Praxion and onboard again in hackathon mode: "
        "praxion-project remove",
    )


@pytest.mark.parametrize(
    ("recorded_mode", "recorded_placement"),
    [
        (Mode.FULL, Placement.IN_REPO),
        (Mode.FULL, Placement.SIDECAR),
        (Mode.HACKATHON, Placement.IN_REPO),
    ],
)
def test_an_illegal_pair_of_flags_is_a_usage_error_on_a_recorded_project_too(
    recorded_mode: Mode, recorded_placement: Placement
) -> None:
    flags = answers.AnswerFlags(mode="hackathon", placement="sidecar")

    with pytest.raises(answers.InvalidAnswers) as refused:
        answers.Answers.parse(flags, _recorded(recorded_mode, recorded_placement))

    assert refused.value.code == "illegal-combination"
    assert refused.value.status == EXIT_USAGE


@pytest.mark.parametrize(
    ("recorded_mode", "recorded_placement", "asked", "fix"),
    [
        (Mode.FULL, Placement.IN_REPO, "sidecar", "praxion-sidecar absorb"),
        (Mode.HACKATHON, Placement.IN_REPO, "sidecar", "praxion-sidecar absorb"),
        (Mode.FULL, Placement.SIDECAR, "in-repo", "praxion-sidecar publish"),
    ],
)
def test_a_placement_other_than_the_recorded_one_is_refused(
    recorded_mode: Mode, recorded_placement: Placement, asked: str, fix: str
) -> None:
    flags = answers.AnswerFlags(placement=asked)

    with pytest.raises(answers.AnswersRefused) as refused:
        answers.Answers.parse(flags, _recorded(recorded_mode, recorded_placement))

    assert refused.value.code == "placement-change"
    assert refused.value.status == EXIT_REFUSED
    assert refused.value.cause == (
        f"this project's placement is {recorded_placement.value}; "
        f"--placement {asked} would move its record."
    )
    assert refused.value.fixes == (fix,)
