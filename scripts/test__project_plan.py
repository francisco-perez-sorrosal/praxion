"""Unit tests for what `_project_plan.py` plans for each state of a surface: the action a state
gets, the user's keep and take, and a row the answers no longer select.
Plans are built from snapshot values in memory; nothing here reads a file or runs git.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from _project_answers import Answers
from _project_classify import Render
from _project_plan import (
    APPLY_ORDER,
    STAMP_SURFACE_ID,
    Action,
    ActionVerb,
    Command,
    Plan,
    PlanOptions,
    Stage,
    build,
)
from _project_plan_testkit import (
    ANSWERS,
    ATTRIBUTES,
    BASELINED,
    BLOCK,
    CURRENT,
    DRIVER,
    DRIVER_VALUE,
    EDITED,
    EVERY_ROW,
    FILE,
    FINALIZE_HOOK,
    GATE_BLOCK,
    HEADER,
    HOOK,
    IGNORE,
    LINK,
    OLDER,
    RENDERS,
    SHIM,
    by_id,
    contract_of,
    elements_sha,
    pending_snapshot,
    plan_of,
    row,
    snapshot_of,
    stale_snapshot,
    stamp_of,
    verbs,
)
from _project_snapshot import (
    ConfigValue,
    Content,
    Elements,
    HookSlotReading,
    LinkTarget,
    Missing,
    Occupied,
    ProjectSnapshot,
    RegionAbsent,
    SlotKind,
    Unreadable,
    text_digest,
)
from _project_stamp import (
    NOT_RECORDED,
    LegacyStamp,
)
from _project_surface import (
    Capability,
    Condition,
    CreateIfAbsent,
    Klass,
    ManagedBlock,
    Mode,
    Placement,
    Scope,
    Seed,
)

# --- A current project plans nothing ----------------------------------------------------------


def test_a_current_project_plans_no_action_and_says_it_is_up_to_date():
    plan = plan_of()
    assert plan.actions == ()
    assert plan.changes == ()
    assert plan.stamp is None
    assert plan.is_up_to_date


def test_a_surface_kept_before_and_unchanged_upstream_plans_nothing():
    snapshot = snapshot_of(surfaces={BLOCK.id: Content(EDITED)})
    assert plan_of(snapshot).actions == ()


# --- Each state's action ------------------------------------------------------------------------


def test_an_absent_surface_is_added_with_the_render_it_will_hold():
    snapshot = snapshot_of(surfaces={FILE.id: Missing(), IGNORE.id: Missing()})
    actions = by_id(plan_of(snapshot))
    assert actions[FILE.id] == Action(
        order=APPLY_ORDER.index(Stage.FILES),
        surface_id=FILE.id,
        verb=ActionVerb.ADD,
        path="CONTRIBUTING.md",
        before_sha=None,
        after_sha=CURRENT,
        scope=Scope.COMMITTED,
    )
    assert actions[IGNORE.id].verb is ActionVerb.ADD
    assert actions[IGNORE.id].before_sha is None
    assert actions[IGNORE.id].after_sha == elements_sha(IGNORE.policy.lines)


def test_a_block_missing_from_its_shared_file_is_added():
    snapshot = snapshot_of(surfaces={BLOCK.id: RegionAbsent()})
    action = by_id(plan_of(snapshot))[BLOCK.id]
    assert (action.verb, action.path, action.after_sha) == (ActionVerb.ADD, "CLAUDE.md", CURRENT)


def test_a_stale_surface_is_updated_from_its_live_hash_to_the_render():
    snapshot = stale_snapshot(FILE)
    snapshot = replace(
        snapshot,
        surfaces={**snapshot.surfaces, ATTRIBUTES.id: Elements(frozenset({"a merge=x", "b"}))},
    )
    actions = by_id(plan_of(snapshot))
    assert (actions[FILE.id].verb, actions[FILE.id].before_sha) == (ActionVerb.UPDATE, OLDER)
    assert actions[FILE.id].after_sha == CURRENT
    assert actions[ATTRIBUTES.id].verb is ActionVerb.UPDATE
    assert actions[ATTRIBUTES.id].before_sha == elements_sha({"a merge=x", "b"})
    assert actions[ATTRIBUTES.id].after_sha == elements_sha(("a merge=x",))


def test_a_hook_an_earlier_release_wrote_is_updated_in_place():
    older = HookSlotReading(SlotKind.FILE, digest=OLDER)
    snapshot = snapshot_of(slots={"praxion-run": older})
    renders = {**RENDERS, SHIM.id: Render(HOOK, frozenset({OLDER}))}
    action = by_id(plan_of(snapshot, renders=renders))[SHIM.id]
    assert (action.verb, action.path) == (ActionVerb.UPDATE, ".git/hooks/praxion-run")
    assert (action.before_sha, action.after_sha) == (OLDER, HOOK)


def test_new_answers_are_recorded_in_the_stamp():
    wider = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE, Capability.ARCH}))
    contract = contract_of(*EVERY_ROW)
    plan = build(Command.APPLY, snapshot_of(), wider, contract, RENDERS)
    assert verbs(plan) == {STAMP_SURFACE_ID: ActionVerb.UPDATE}
    assert plan.stamp.answers == wider


def test_a_stale_git_setting_is_hashed_by_its_value():
    snapshot = snapshot_of(surfaces={DRIVER.id: ConfigValue("/old/plugin/driver.py")})
    action = by_id(plan_of(snapshot, rows=(DRIVER,)))[DRIVER.id]
    assert action.verb is ActionVerb.UPDATE
    assert action.path == ".git/config"
    assert action.before_sha == text_digest("/old/plugin/driver.py")
    assert action.after_sha == text_digest(DRIVER_VALUE)
    assert action.scope is Scope.LOCAL


def test_a_missing_hook_and_a_missing_hook_block_are_added_under_the_hooks_directory():
    snapshot = snapshot_of(
        slots={
            "praxion-run": HookSlotReading(SlotKind.ABSENT),
            "pre-commit": HookSlotReading(SlotKind.FILE, digest=CURRENT),
        }
    )
    actions = by_id(plan_of(snapshot))
    assert actions[SHIM.id].verb is ActionVerb.ADD
    assert actions[SHIM.id].path == ".git/hooks/praxion-run"
    assert actions[SHIM.id].after_sha == HOOK
    assert actions[GATE_BLOCK.id].verb is ActionVerb.ADD
    assert actions[GATE_BLOCK.id].path == ".git/hooks/pre-commit"
    assert (actions[GATE_BLOCK.id].before_sha, actions[GATE_BLOCK.id].after_sha) == (None, None)


def test_a_link_is_hashed_by_its_target():
    snapshot = snapshot_of(surfaces={LINK.id: LinkTarget("elsewhere")})
    action = by_id(plan_of(snapshot, rows=(LINK,)))[LINK.id]
    assert action.verb is ActionVerb.UNTOUCHED
    assert action.before_sha == action.after_sha == text_digest("elsewhere")
    added = by_id(plan_of(snapshot_of(surfaces={LINK.id: Missing()}), rows=(LINK,)))[LINK.id]
    assert added.after_sha == text_digest(".praxion-state/x")


def test_a_foreign_hook_file_is_chained_behind_praxions():
    chained = snapshot_of(slots={"post-merge": HookSlotReading(SlotKind.FILE, digest=EDITED)})
    action = by_id(plan_of(chained, rows=(FINALIZE_HOOK,)))[FINALIZE_HOOK.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.CHAIN, EDITED, HOOK)
    assert action.writes


def test_a_slot_that_is_a_directory_or_a_dangling_link_is_chained_as_the_writer_does():
    occupied = snapshot_of(slots={"post-merge": HookSlotReading(SlotKind.OTHER)})
    action = by_id(plan_of(occupied, rows=(FINALIZE_HOOK,)))[FINALIZE_HOOK.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.CHAIN, None, HOOK)
    assert action.writes


def held_snapshot(stamp=None) -> ProjectSnapshot:
    """The person's own file at the place `FILE` goes, which no baseline says Praxion wrote."""
    stamp = stamp_of({HEADER.id: CURRENT, BLOCK.id: CURRENT}) if stamp is None else stamp
    return snapshot_of(surfaces={FILE.id: Content(EDITED)}, stamp=stamp)


def test_a_held_place_is_left_as_it_is_and_unrecorded_until_decided():
    plan = plan_of(held_snapshot())
    action = by_id(plan)[FILE.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.KEEP, None, None)
    assert not action.writes
    assert plan.stamp is None


def test_keeping_a_held_place_records_praxions_current_render_as_its_baseline():
    plan = plan_of(held_snapshot(), options=PlanOptions(keep=frozenset({FILE.id})))
    action = by_id(plan)[FILE.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.KEEP, None, CURRENT)
    assert plan.stamp.surfaces[FILE.id].baseline == CURRENT


def test_taking_a_held_place_writes_praxions_file_over_the_persons():
    plan = plan_of(held_snapshot(), options=PlanOptions(take=frozenset({FILE.id})))
    action = by_id(plan)[FILE.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.TAKE, EDITED, CURRENT)
    assert plan.stamp.surfaces[FILE.id].baseline == CURRENT


def test_a_first_setup_keeps_each_held_place_and_records_the_keep():
    snapshot = snapshot_of(surfaces={FILE.id: Content(EDITED)}, stamp=None)
    plan = plan_of(snapshot)
    action = by_id(plan)[FILE.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.KEEP, None, CURRENT)
    assert plan.stamp.surfaces[FILE.id].baseline == CURRENT


def test_a_place_praxion_cannot_chain_is_left_untouched_and_asks_nothing():
    occupied = by_id(plan_of(snapshot_of(surfaces={FILE.id: Occupied("a directory")})))[FILE.id]
    assert (occupied.verb, occupied.before_sha) == (ActionVerb.UNTOUCHED, None)
    assert not occupied.writes


def test_an_unchecked_surface_is_never_acted_on():
    snapshot = snapshot_of(surfaces={FILE.id: Unreadable("permission denied")})
    assert FILE.id not in by_id(plan_of(snapshot))


# --- The user's edits: keep and take --------------------------------------------------------------


def test_an_edit_praxion_has_also_changed_is_kept_without_writing_until_decided():
    plan = plan_of(pending_snapshot())
    action = by_id(plan)[BLOCK.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.KEEP, OLDER, OLDER)
    assert not action.writes
    assert plan.is_up_to_date
    assert plan.stamp is None


def test_keep_advances_the_baseline_so_the_surface_reads_kept_afterwards():
    plan = plan_of(pending_snapshot(), options=PlanOptions(keep=frozenset({BLOCK.id})))
    action = by_id(plan)[BLOCK.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.KEEP, OLDER, CURRENT)
    assert action.writes
    assert plan.stamp is not None
    assert plan.stamp.surfaces[BLOCK.id].baseline == CURRENT
    assert by_id(plan)[STAMP_SURFACE_ID].verb is ActionVerb.UPDATE


def test_take_replaces_the_users_text_and_records_praxions_as_the_baseline():
    plan = plan_of(pending_snapshot(), options=PlanOptions(take=frozenset({BLOCK.id})))
    action = by_id(plan)[BLOCK.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.TAKE, EDITED, CURRENT)
    assert plan.stamp.surfaces[BLOCK.id].baseline == CURRENT


def test_take_also_reaches_a_surface_already_kept():
    snapshot = snapshot_of(surfaces={BLOCK.id: Content(EDITED)})
    plan = plan_of(snapshot, options=PlanOptions(take=frozenset({BLOCK.id})))
    assert verbs(plan)[BLOCK.id] is ActionVerb.TAKE


def test_a_keep_without_a_recorded_baseline_records_the_current_render():
    snapshot = snapshot_of(surfaces={BLOCK.id: Content(EDITED)}, stamp=LegacyStamp(NOT_RECORDED))
    plan = plan_of(snapshot, options=PlanOptions(keep=frozenset({BLOCK.id})))
    action = by_id(plan)[BLOCK.id]
    assert (action.before_sha, action.after_sha) == (None, CURRENT)
    assert plan.stamp.surfaces[BLOCK.id].baseline == CURRENT


def test_a_surface_cannot_be_both_taken_and_kept():
    with pytest.raises(ValueError, match="both taken and kept"):
        PlanOptions(take=frozenset({"x", "y"}), keep=frozenset({"y"}))


# --- A row the new answers no longer select is withdrawn ---------------------------------------

ML_ANSWERS = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE, Capability.ML}))
ML_FILE = replace(row("ml-notes", CreateIfAbsent("ML.md", "t/ml.tmpl")), capability=Capability.ML)
ML_RECORD = replace(
    row("ml-log", Seed(".ai-state/ml_log.md", "t/l.tmpl"), klass=Klass.RECORD),
    capability=Capability.ML,
)


def withdrawn_plan(reading, rows=(ML_FILE,), baseline=CURRENT) -> Plan:
    """A plan dropping `ml`, which the stamp records, while ML.md reads `reading`."""
    baselines = {**{spec.id: CURRENT for spec in BASELINED}, ML_FILE.id: baseline}
    stamp = replace(stamp_of(baselines), answers=ML_ANSWERS)
    surfaces = {ML_FILE.id: reading, ML_RECORD.id: Content(CURRENT)}
    snapshot = snapshot_of(surfaces=surfaces, stamp=stamp)
    renders = {**RENDERS, ML_FILE.id: Render(CURRENT, frozenset({OLDER}))}
    return plan_of(snapshot, rows=(*EVERY_ROW, *rows), renders=renders)


@pytest.mark.parametrize("live", [CURRENT, OLDER], ids=["ok", "stale"])
def test_a_withdrawn_surface_still_holding_praxions_text_is_removed(live):
    action = by_id(withdrawn_plan(Content(live), baseline=live))[ML_FILE.id]

    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.REMOVE, live, None)


def test_a_withdrawn_surface_the_user_changed_is_kept_and_its_baseline_forgotten():
    plan = withdrawn_plan(Content(EDITED))

    action = by_id(plan)[ML_FILE.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.KEEP, CURRENT, None)
    assert action.writes, "forgetting the baseline is the stamp write a withdrawn keep makes"
    assert plan.stamp is not None
    assert ML_FILE.id not in plan.stamp.surfaces


def test_a_removed_surface_leaves_the_stamp_without_its_baseline():
    plan = withdrawn_plan(Content(CURRENT))

    assert plan.stamp is not None
    assert ML_FILE.id not in plan.stamp.surfaces


def test_a_withdrawn_record_or_an_absent_surface_is_never_acted_on():
    plan = withdrawn_plan(Missing(), rows=(ML_FILE, ML_RECORD))

    assert {ML_FILE.id, ML_RECORD.id}.isdisjoint(verbs(plan))


def test_an_opt_out_is_withdrawn_when_its_capability_is_chosen_again():
    opt_out = replace(
        row("opt-out", ManagedBlock("CLAUDE.md", "## Opt Out", "b/o.md")),
        capability=Capability.OBSERVABILITY,
        when=Condition.NOT_CHOSEN,
    )
    stamp = replace(stamp_of(), answers=ANSWERS)
    snapshot = snapshot_of(surfaces={opt_out.id: Content(CURRENT)}, stamp=stamp)
    contract = contract_of(*EVERY_ROW, opt_out)
    observed = replace(ANSWERS, capabilities=ANSWERS.capabilities | {Capability.OBSERVABILITY})
    renders = {**RENDERS, opt_out.id: Render(CURRENT)}

    plan = build(Command.APPLY, snapshot, observed, contract, renders)

    assert verbs(plan)[opt_out.id] is ActionVerb.REMOVE
