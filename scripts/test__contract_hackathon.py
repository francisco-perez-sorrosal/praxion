"""Unit tests for `_contract_hackathon.py` and the answers a hackathon project moves through: the
mode's rows, what they install, and the promotion's preselection."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _contract_hackathon import LAUNCHER_PATH, MODE_SWITCH, hackathon_surfaces
from _project_answers import AnswerFlags, Answers, DetectedSignals
from _project_contract import load_contract
from _project_stamp import Profile
from _project_surface import Capability, CreateIfAbsent, Klass, Mode, Placement, Scope
from _template_doc import installed_text

PLUGIN_ROOT = next(
    parent for parent in Path(__file__).resolve().parents if (parent / "claude").is_dir()
)
HACKATHON = Answers(
    Mode.HACKATHON, Placement.IN_REPO, frozenset({Capability.CORE, Capability.OBSERVABILITY})
)
UNDOCUMENTED_REPOSITORY = DetectedSignals(
    new_project=False,
    stack_detected=False,
    architecture_documented=False,
    ml_signals=False,
    obsidian_available=False,
)
HACKATHON_IDS = {spec.id for spec in hackathon_surfaces()}


def _selected_ids(answers: Answers) -> set[str]:
    contract = load_contract(PLUGIN_ROOT)
    return {spec.id for spec in contract.select(answers, Profile.MANAGED)}


def test_every_hackathon_row_applies_in_hackathon_mode_and_none_in_full_mode():
    full = Answers(Mode.FULL, Placement.IN_REPO, HACKATHON.capabilities)

    assert HACKATHON_IDS <= _selected_ids(HACKATHON)
    assert HACKATHON_IDS.isdisjoint(_selected_ids(full))


def test_the_rows_are_committed_machinery_a_promotion_can_take_back():
    shapes = {(spec.scope, spec.klass) for spec in hackathon_surfaces()}

    assert shapes == {(Scope.COMMITTED, Klass.MACHINERY)}


def test_the_mode_is_switched_on_by_its_settings_key():
    assert (MODE_SWITCH.pointer, MODE_SWITCH.value) == ("/env/PRAXION_HACKATHON_MODE", "1")


@pytest.mark.parametrize(
    "spec",
    [spec for spec in hackathon_surfaces() if isinstance(spec.policy, CreateIfAbsent)],
    ids=lambda spec: spec.id,
)
def test_each_file_installs_its_template_without_a_maintainer_header(spec):
    text = installed_text((PLUGIN_ROOT / spec.policy.template).read_text(encoding="utf-8"))

    assert text.strip(), f"{spec.policy.template} installs nothing"
    assert "template-doc" not in text


def test_the_launcher_installs_as_a_script_opening_with_its_shebang():
    launcher = next(spec for spec in hackathon_surfaces() if spec.policy.path == LAUNCHER_PATH)

    text = installed_text((PLUGIN_ROOT / launcher.policy.template).read_text(encoding="utf-8"))

    assert text.startswith("#!/usr/bin/env bash\n")


def test_the_session_settings_template_is_a_json_document():
    settings = next(
        spec for spec in hackathon_surfaces() if spec.id == "hackathon-session-settings"
    )

    document = json.loads((PLUGIN_ROOT / settings.policy.template).read_text(encoding="utf-8"))

    assert document["env"]["PRAXION_HACKATHON_MODE"] == "1"


def test_a_promotion_preselects_what_a_first_full_setup_would_and_keeps_what_was_chosen():
    recorded = Answers(Mode.HACKATHON, Placement.IN_REPO, HACKATHON.capabilities | {Capability.ML})

    promoted = Answers.parse(AnswerFlags(mode="full"), recorded, signals=UNDOCUMENTED_REPOSITORY)

    assert promoted.mode is Mode.FULL
    assert promoted.capabilities == HACKATHON.capabilities | {Capability.ARCH, Capability.ML}


def test_a_later_run_of_a_hackathon_project_keeps_its_mode_and_capabilities():
    kept = Answers.parse(AnswerFlags(), HACKATHON, signals=UNDOCUMENTED_REPOSITORY)

    assert kept == HACKATHON
