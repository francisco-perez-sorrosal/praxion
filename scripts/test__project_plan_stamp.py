"""Unit tests for the stamp a plan writes and the digest that vouches for the plan.
Plans are built from snapshot values in memory; nothing here reads a file or runs git.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from _project_classify import PresenceOnly, Render
from _project_plan import (
    APPLY_ORDER,
    STAMP_SURFACE_ID,
    ActionVerb,
    PlanOptions,
    Stage,
)
from _project_plan_testkit import (
    ANSWERS,
    BASELINED,
    BLOCK,
    CURRENT,
    EDITED,
    FILE,
    HEADER,
    OLDER,
    RENDERS,
    SETTINGS,
    VERSION,
    by_id,
    plan_of,
    snapshot_of,
    stamp_of,
)
from _project_snapshot import (
    Content,
    Elements,
    HookSlotReading,
    Missing,
    RegionAbsent,
    SlotKind,
    text_digest,
)
from _project_stamp import (
    STAMP_PATH,
    FirstOnboarding,
    LegacyStamp,
    Profile,
    Stamp,
    SurfaceRecord,
    render_stamp,
)

# --- The stamp and the digest ---------------------------------------------------------------------


def test_a_first_setup_adds_the_stamp_with_baselines_answers_and_first_onboarding():
    first = FirstOnboarding(VERSION, "2026-11-25T10:00:00Z")
    snapshot = snapshot_of(surfaces={FILE.id: Missing()}, stamp=None)
    plan = plan_of(snapshot, first_onboarding=first)
    action = by_id(plan)[STAMP_SURFACE_ID]
    assert (action.verb, action.path, action.before_sha) == (ActionVerb.ADD, STAMP_PATH, None)
    assert action.order == APPLY_ORDER.index(Stage.STAMP)
    clock_free = replace(plan.stamp, first=FirstOnboarding(VERSION, None))
    assert action.after_sha == text_digest(render_stamp(clock_free).decode("utf-8"))
    assert plan.stamp == Stamp(
        VERSION,
        Profile.MANAGED,
        first,
        ANSWERS,
        {spec.id: SurfaceRecord(CURRENT) for spec in BASELINED},
    )


def test_the_first_onboarding_time_never_moves_the_digest():
    snapshot = snapshot_of(stamp=None)
    morning = plan_of(snapshot, first_onboarding=FirstOnboarding(VERSION, "2026-11-25T08:00:00Z"))
    evening = plan_of(snapshot, first_onboarding=FirstOnboarding(VERSION, "2026-11-25T20:00:00Z"))
    assert morning.digest == evening.digest
    assert morning.stamp != evening.stamp


def test_a_legacy_stamp_is_rewritten_keeping_its_first_onboarding_and_recording_baselines():
    first = FirstOnboarding("0.66.0", "2026-01-01T00:00:00Z")
    plan = plan_of(snapshot_of(stamp=LegacyStamp(first)))
    action = by_id(plan)[STAMP_SURFACE_ID]
    assert (action.verb, action.before_sha) == (ActionVerb.UPDATE, None)
    assert plan.stamp.first == first
    assert {key: record.baseline for key, record in plan.stamp.surfaces.items()} == {
        spec.id: CURRENT for spec in BASELINED
    }


def test_an_older_stamp_is_brought_to_the_current_contract_keeping_its_unknown_keys():
    older = replace(stamp_of(contract="0.66.0"), unknown_keys={"note": '"kept"'})
    plan = plan_of(snapshot_of(stamp=older))
    action = by_id(plan)[STAMP_SURFACE_ID]
    assert action.verb is ActionVerb.UPDATE
    assert action.before_sha != action.after_sha
    assert plan.stamp.contract == VERSION
    assert plan.stamp.unknown_keys == {"note": '"kept"'}


def test_a_surface_with_no_change_keeps_the_baseline_it_had():
    baselines = {HEADER.id: CURRENT, BLOCK.id: OLDER, FILE.id: CURRENT}
    snapshot = snapshot_of(surfaces={BLOCK.id: Content(EDITED)}, stamp=stamp_of(baselines))
    plan = plan_of(snapshot, options=PlanOptions(keep=frozenset({FILE.id})))
    assert plan.stamp is None  # a keep naming a current surface advances nothing


def test_a_presence_only_block_is_added_but_never_baselined():
    renders = {**RENDERS, BLOCK.id: PresenceOnly()}
    current = plan_of(snapshot_of(surfaces={BLOCK.id: RegionAbsent()}), renders=renders)
    action = by_id(current)[BLOCK.id]
    assert (action.verb, action.after_sha) == (ActionVerb.ADD, None)
    assert current.stamp is None  # nothing the stamp records has changed
    first = plan_of(snapshot_of(surfaces={BLOCK.id: RegionAbsent()}, stamp=None), renders=renders)
    assert set(first.stamp.surfaces) == {HEADER.id, FILE.id}


def test_the_same_inputs_give_the_same_digest_on_any_machine():
    surfaces = {FILE.id: Missing(), SETTINGS.id: Elements(frozenset())}
    slots = {"praxion-run": HookSlotReading(SlotKind.ABSENT)}
    here = plan_of(snapshot_of(surfaces, slots, root=Path("/home/a/project")))
    there = plan_of(snapshot_of(surfaces, slots, root=Path("/srv/b/checkout")))
    again = plan_of(snapshot_of(surfaces, slots, root=Path("/home/a/project")))
    assert here.digest == there.digest == again.digest
    assert len(here.digest) == 64


def test_the_digest_moves_with_any_action_and_with_the_contract():
    plan = plan_of(snapshot_of(surfaces={FILE.id: Missing()}))
    other_action = plan_of(snapshot_of(surfaces={FILE.id: Content(OLDER)}))
    other_render = plan_of(
        snapshot_of(surfaces={FILE.id: Missing()}),
        renders={**RENDERS, FILE.id: Render(EDITED)},
    )
    other_contract = plan_of(snapshot_of(surfaces={FILE.id: Missing()}), contract_digest="x")
    digests = {plan.digest, other_action.digest, other_render.digest, other_contract.digest}
    assert len(digests) == 4


def test_the_digest_is_the_sha256_of_the_canonical_plan():
    plan = plan_of(snapshot_of(surfaces={FILE.id: Missing()}))
    document = {
        "actions": [
            {
                "after": CURRENT,
                "before": None,
                "order": APPLY_ORDER.index(Stage.FILES),
                "path": "CONTRIBUTING.md",
                "scope": "committed",
                "surface": FILE.id,
                "verb": "add",
            },
        ],
        "contract": {"digest": "contract-digest", "version": VERSION},
    }
    canonical = json.dumps(document, sort_keys=True, separators=(",", ":"))
    assert plan.digest == text_digest(canonical)


def test_the_stamp_hashes_are_of_its_rendered_bytes_without_the_first_onboarding_time():
    timed = replace(
        stamp_of(contract="0.66.0"), first=FirstOnboarding("0.6.0", "2026-01-01T00:00:00Z")
    )
    action = by_id(plan_of(snapshot_of(stamp=timed)))[STAMP_SURFACE_ID]
    untimed = replace(timed, first=FirstOnboarding("0.6.0", None))
    assert action.before_sha == text_digest(render_stamp(untimed).decode("utf-8"))
