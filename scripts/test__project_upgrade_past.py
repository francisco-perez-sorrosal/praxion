"""Unit tests for judging a project an earlier release set up: a record file (or a ledger, whole)
that is still an earlier release's template, or a setting an earlier release wrote, reads as
stale, and anything the team wrote in its place stays theirs.

The classifier is given a snapshot value built in memory; nothing here reads a file or runs git.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from _project_answers import Answers
from _project_classify import Render, classify
from _project_contract import Contract
from _project_snapshot import (
    Content,
    Elements,
    HookDirectory,
    Missing,
    ProjectSnapshot,
    text_digest,
)
from _project_surface import (
    Absent,
    Capability,
    JsonEntries,
    Klass,
    ManagedHeader,
    Mode,
    Ok,
    Placement,
    RetiredSetting,
    Scope,
    Seed,
    Stale,
    SurfaceSpec,
)
from _state_repo import InRepo

VERSION = "0.70.0"
CORE_IN_REPO = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE}))


def row(surface_id, klass, policy) -> SurfaceSpec:
    return SurfaceSpec(
        surface_id, Scope.COMMITTED, klass, policy, since=VERSION, changed_in=VERSION
    )


def state_of(spec, reading, render=None):
    root = Path("/project")
    snapshot = ProjectSnapshot(
        root=root,
        is_praxion_checkout=False,
        placement=InRepo(root, root / ".ai-state", root),
        stamp=None,
        surfaces={spec.id: reading},
        hooks=HookDirectory(root / ".git" / "hooks", None, {}),
        dirty_tracked_paths=frozenset(),
    )
    contract = Contract(VERSION, (spec,), (), "digest")
    renders = {} if render is None else {spec.id: render}
    return classify(snapshot, CORE_IN_REPO, contract, renders)[spec.id]


# --- A record file, seeded once -----------------------------------------------------------------

SEED = row(
    "calibration-log",
    Klass.RECORD,
    Seed(".ai-state/calibration_log.md", "record/calibration_log.tmpl"),
)
CURRENT = text_digest("the template this release seeds")
EARLIER_RELEASE = text_digest("the template an earlier release seeded")
TEAMS_OWN = text_digest("the log the team has been writing in")
RENDER = Render(CURRENT, frozenset({EARLIER_RELEASE, CURRENT}))


def test_a_record_file_that_is_an_earlier_releases_template_reads_stale():
    assert state_of(SEED, Content(EARLIER_RELEASE), RENDER) == Stale()


def test_a_record_file_that_is_this_releases_template_reads_current():
    assert state_of(SEED, Content(CURRENT), RENDER) == Ok()


@pytest.mark.parametrize("digest", [TEAMS_OWN, text_digest("")])
def test_a_record_file_the_team_wrote_in_stays_theirs(digest):
    assert state_of(SEED, Content(digest), RENDER) == Ok()


def test_a_record_file_judged_without_a_render_stays_by_presence():
    assert state_of(SEED, Content(EARLIER_RELEASE)) == Ok()


def test_a_missing_record_file_is_absent_whatever_the_history_says():
    assert state_of(SEED, Missing(), RENDER) == Absent()


# --- A ledger, read by its declared region ----------------------------------------------------

LEDGER = row(
    "tech-debt-ledger",
    Klass.RECORD,
    ManagedHeader(".ai-state/TECH_DEBT_LEDGER.md", "| id |", "record/ledger.tmpl"),
)
REGION = text_digest("| id |")
LEDGER_RENDER = Render(REGION, frozenset({EARLIER_RELEASE}))


def test_a_ledger_that_is_still_an_earlier_releases_whole_template_reads_stale():
    assert state_of(LEDGER, Content(REGION, EARLIER_RELEASE), LEDGER_RENDER) == Stale()


def test_a_ledger_with_rows_added_is_judged_by_its_region_alone():
    assert state_of(LEDGER, Content(REGION, TEAMS_OWN), LEDGER_RENDER) == Ok()


# --- A setting earlier releases wrote outside the entries' array --------------------------------

SETTINGS = row(
    "settings",
    Klass.MACHINERY,
    JsonEntries(
        ".claude/settings.json",
        "/permissions/allow",
        ("Edit(x)",),
        (),
        retired_settings=(RetiredSetting("/env/SWITCH", "0"),),
    ),
)


def test_a_retired_setting_still_holding_praxions_value_reads_stale():
    assert state_of(SETTINGS, Elements(frozenset({"Edit(x)", "/env/SWITCH"}))) == Stale()


def test_settings_without_the_retired_setting_read_current():
    assert state_of(SETTINGS, Elements(frozenset({"Edit(x)"}))) == Ok()
