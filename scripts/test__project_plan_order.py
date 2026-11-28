"""Unit tests for the order `_project_plan.py` puts a plan's actions in, forwards and backwards.
Plans are built from snapshot values in memory; nothing here reads a file or runs git.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from _project_plan import (
    APPLY_ORDER,
    REMOVE_ORDER,
    STAMP_SURFACE_ID,
    Action,
    ActionVerb,
    Plan,
    Stage,
    stage_of,
)
from _project_plan_testkit import (
    ASSET,
    ATTRIBUTES,
    BLOCK,
    CURRENT_SLOTS,
    CURRENT_STAMP,
    DRIVER,
    EVERY_ROW,
    FILE,
    GATE_BLOCK,
    HEADER,
    IGNORE,
    SEED,
    SETTINGS,
    SHIM,
    VERSION,
    plan_of,
    row,
    snapshot_of,
)
from _project_snapshot import (
    HookSlotReading,
    Missing,
    SlotKind,
)
from _project_surface import (
    EnsureLines,
    Scope,
)

# --- Ordering ----------------------------------------------------------------------------------


def test_actions_follow_the_one_ordering_rule_with_the_stamp_last():
    snapshot = snapshot_of(
        surfaces={spec.id: Missing() for spec in EVERY_ROW if spec.scope is Scope.COMMITTED},
        slots={name: HookSlotReading(SlotKind.ABSENT) for name in CURRENT_SLOTS},
        stamp=None,
    )
    ordered = [action.surface_id for action in plan_of(snapshot).actions]
    assert ordered == [
        SEED.id,  # record skeleton, by surface id within the stage
        HEADER.id,
        IGNORE.id,
        ATTRIBUTES.id,
        SETTINGS.id,
        BLOCK.id,
        FILE.id,  # files and assets, by surface id
        ASSET.id,
        GATE_BLOCK.id,  # local machinery
        SHIM.id,
        STAMP_SURFACE_ID,
    ]


def test_removal_walks_the_same_sequence_backwards():
    assert APPLY_ORDER == (
        Stage.RECORD_SKELETON,
        Stage.IGNORE,
        Stage.ATTRIBUTES,
        Stage.SETTINGS,
        Stage.BLOCKS,
        Stage.FILES,
        Stage.LOCAL_MACHINERY,
        Stage.STAMP,
    )
    assert REMOVE_ORDER == tuple(reversed(APPLY_ORDER))


@pytest.mark.parametrize(
    ("spec", "stage"),
    [
        (SEED, Stage.RECORD_SKELETON),
        (HEADER, Stage.RECORD_SKELETON),
        (IGNORE, Stage.IGNORE),
        (ATTRIBUTES, Stage.ATTRIBUTES),
        (SETTINGS, Stage.SETTINGS),
        (BLOCK, Stage.BLOCKS),
        (FILE, Stage.FILES),
        (ASSET, Stage.FILES),
        (SHIM, Stage.LOCAL_MACHINERY),
        (DRIVER, Stage.LOCAL_MACHINERY),
        (row("other-lines", EnsureLines(".npmignore", "P", ("x",), ())), Stage.FILES),
    ],
)
def test_each_surface_falls_in_its_stage(spec, stage):
    assert stage_of(spec) is stage


def test_a_plan_is_sorted_by_order_then_surface_id_whatever_order_it_is_given():
    def action(order, surface_id):
        return Action(order, surface_id, ActionVerb.ADD, "p", None, None, Scope.COMMITTED)

    plan = Plan((action(2, "a"), action(1, "z"), action(1, "b")), None, VERSION, "d")
    assert [(a.order, a.surface_id) for a in plan.actions] == [(1, "b"), (1, "z"), (2, "a")]


def test_a_plan_refuses_two_actions_for_one_surface_and_a_stamp_without_its_action():
    twice = Action(0, "a", ActionVerb.ADD, "p", None, None, Scope.COMMITTED)
    with pytest.raises(ValueError, match="more than one action"):
        Plan((twice, twice), None, VERSION, "d")
    with pytest.raises(ValueError, match="^a plan carries a stamp exactly when it holds"):
        Plan((), CURRENT_STAMP, VERSION, "d")
    stamp_action = replace(twice, surface_id=STAMP_SURFACE_ID)
    with pytest.raises(ValueError, match="exactly when"):
        Plan((stamp_action,), None, VERSION, "d")


@pytest.mark.parametrize(
    ("verb", "before", "after", "writes"),
    [
        (ActionVerb.ADD, None, None, True),
        (ActionVerb.UPDATE, "a", "a", True),
        (ActionVerb.REMOVE, "a", None, True),
        (ActionVerb.KEEP, "a", "b", True),
        (ActionVerb.KEEP, "a", "a", False),
        (ActionVerb.UNTOUCHED, "a", "b", False),
        (ActionVerb.EXTERNAL, None, "b", False),
    ],
)
def test_an_action_writes_unless_it_only_reports(verb, before, after, writes):
    assert Action(0, "s", verb, "p", before, after, Scope.COMMITTED).writes is writes
