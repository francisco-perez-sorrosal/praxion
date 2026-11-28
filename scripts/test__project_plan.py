"""Unit tests for `_project_plan.py`: plans built from snapshot values in memory. Nothing here
reads a file or runs git.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from _exit_contract import EXIT_REFUSED
from _project_answers import Answers
from _project_classify import PresenceOnly, Render
from _project_contract import Contract
from _project_plan import (
    APPLY_ORDER,
    PLUGIN_UPDATE,
    REMOVE_ORDER,
    STAMP_SURFACE_ID,
    Action,
    ActionVerb,
    Command,
    Plan,
    PlanOptions,
    PlanRefused,
    Stage,
    build,
    stage_of,
    status,
)
from _project_snapshot import (
    ConfigValue,
    Content,
    Elements,
    HookDirectory,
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
    STAMP_PATH,
    Ahead,
    FirstOnboarding,
    LegacyStamp,
    Profile,
    Stamp,
    SurfaceRecord,
    render_stamp,
)
from _project_surface import (
    Capability,
    Condition,
    CreateIfAbsent,
    EnsureLines,
    GitConfig,
    HookBlock,
    HookSlot,
    JsonEntries,
    Klass,
    Link,
    ManagedBlock,
    ManagedHeader,
    Mode,
    Placement,
    Scope,
    Seed,
    SurfaceSpec,
)
from _state_repo import InRepo

VERSION = "0.70.0"
ANSWERS = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE}))

CURRENT = text_digest("what this release writes")
OLDER = text_digest("what an earlier release wrote")
EDITED = text_digest("what the user wrote")
HOOK = text_digest("the hook this release writes")
DRIVER_VALUE = '"/clone/.git/hooks/praxion-run" driver.py'


def row(surface_id, policy, scope=Scope.COMMITTED, klass=Klass.MACHINERY) -> SurfaceSpec:
    return SurfaceSpec(surface_id, scope, klass, policy, since=VERSION, changed_in=VERSION)


SEED = row("calibration-log", Seed(".ai-state/calibration_log.md", "r/c.tmpl"), klass=Klass.RECORD)
HEADER = row(
    "ledger", ManagedHeader(".ai-state/LEDGER.md", "| id |", "r/l.tmpl"), klass=Klass.RECORD
)
IGNORE = row("gitignore", EnsureLines(".gitignore", "Praxion", (".ai-work/", ".env"), retired=()))
ATTRIBUTES = row(
    "gitattributes", EnsureLines(".gitattributes", "Praxion", ("a merge=x",), retired=("b",))
)
SETTINGS = row(
    "settings", JsonEntries(".claude/settings.json", "/permissions/allow", ("Edit(x)",), ())
)
BLOCK = row("claude-md-process", ManagedBlock("CLAUDE.md", "## Praxion Process", "b/p.md"))
FILE = row("contributing", CreateIfAbsent("CONTRIBUTING.md", "t/contributing.tmpl"))
ASSET = row("metrics-stub", Seed(".ai-state/metrics/index.html", "t/m.tmpl"), klass=Klass.ASSET)
SHIM = row("hook-shim", HookSlot("praxion-run"), Scope.LOCAL)
GATE_BLOCK = row("hook-core", HookBlock("pre-commit", "core"), Scope.LOCAL)
DRIVER = row("merge-driver", GitConfig("merge.x.driver", "{{RUN}} driver.py"), Scope.LOCAL)
LINK = row("link", Link(".praxion-link", ".praxion-state/x"), Scope.LOCAL)

EVERY_ROW = (SEED, HEADER, IGNORE, ATTRIBUTES, SETTINGS, BLOCK, FILE, ASSET, SHIM, GATE_BLOCK)
RENDERS = {
    SEED.id: Render(CURRENT),  # a seed is judged by presence, so this never becomes a baseline
    HEADER.id: Render(CURRENT, frozenset({OLDER})),
    BLOCK.id: Render(CURRENT, frozenset({OLDER})),
    FILE.id: Render(CURRENT, frozenset({OLDER})),
    SHIM.id: Render(HOOK),
    DRIVER.id: Render(DRIVER_VALUE),
}
CURRENT_READINGS = {
    SEED.id: Content(OLDER),
    HEADER.id: Content(CURRENT),
    IGNORE.id: Elements(frozenset(IGNORE.policy.lines)),
    ATTRIBUTES.id: Elements(frozenset(ATTRIBUTES.policy.lines)),
    SETTINGS.id: Elements(frozenset(SETTINGS.policy.entries)),
    BLOCK.id: Content(CURRENT),
    FILE.id: Content(CURRENT),
    ASSET.id: Content(OLDER),
    DRIVER.id: ConfigValue(DRIVER_VALUE),
    LINK.id: LinkTarget(".praxion-state/x"),
}
CURRENT_SLOTS = {
    "praxion-run": HookSlotReading(SlotKind.FILE, digest=HOOK),
    "pre-commit": HookSlotReading(SlotKind.FILE, digest=CURRENT, blocks=frozenset({"core"})),
}
BASELINED = (HEADER, BLOCK, FILE)


def contract_of(*rows: SurfaceSpec, digest: str = "contract-digest") -> Contract:
    return Contract(VERSION, rows, (), digest)


def stamp_of(baselines=None, contract=VERSION) -> Stamp:
    if baselines is None:
        baselines = {spec.id: CURRENT for spec in BASELINED}
    records = {surface_id: SurfaceRecord(sha) for surface_id, sha in baselines.items()}
    return Stamp(contract, Profile.MANAGED, NOT_RECORDED, ANSWERS, records)


CURRENT_STAMP = stamp_of()


def snapshot_of(
    surfaces=None,
    slots=None,
    stamp=CURRENT_STAMP,
    dirty=frozenset(),
    root=Path("/project"),
    hooks_directory=None,
    configured_hooks=None,
) -> ProjectSnapshot:
    return ProjectSnapshot(
        root=root,
        is_praxion_checkout=False,
        placement=InRepo(root, root / ".ai-state", root),
        stamp=stamp,
        surfaces={**CURRENT_READINGS, **(surfaces or {})},
        hooks=HookDirectory(
            hooks_directory or root / ".git" / "hooks",
            configured_hooks,
            {**CURRENT_SLOTS, **(slots or {})},
        ),
        dirty_tracked_paths=frozenset(dirty),
    )


def plan_of(
    snapshot=None,
    rows=EVERY_ROW,
    options=PlanOptions(),  # noqa: B008 -- frozen
    command=Command.APPLY,
    renders=RENDERS,
    contract_digest="contract-digest",
    **keywords,
) -> Plan:
    contract = contract_of(*rows, digest=contract_digest)
    return build(
        command, snapshot or snapshot_of(), ANSWERS, contract, renders, options, **keywords
    )


def stale_snapshot(*specs: SurfaceSpec, **keywords) -> ProjectSnapshot:
    """Each of `specs` holding the text an earlier release wrote, which its baseline records."""
    baselines = {**{spec.id: CURRENT for spec in BASELINED}, **{spec.id: OLDER for spec in specs}}
    return snapshot_of(
        surfaces={spec.id: Content(OLDER) for spec in specs},
        stamp=stamp_of(baselines),
        **keywords,
    )


def by_id(plan: Plan) -> dict[str, Action]:
    return {action.surface_id: action for action in plan.actions}


def verbs(plan: Plan) -> dict[str, ActionVerb]:
    return {action.surface_id: action.verb for action in plan.actions}


def elements_sha(elements) -> str:
    return text_digest(json.dumps(sorted(elements), separators=(",", ":")))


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


def test_a_foreign_hook_file_is_chained_and_a_foreign_slot_that_is_no_file_left_alone():
    chained = snapshot_of(slots={"praxion-run": HookSlotReading(SlotKind.FILE, digest=EDITED)})
    action = by_id(plan_of(chained))[SHIM.id]
    assert (action.verb, action.before_sha, action.after_sha) == (ActionVerb.CHAIN, EDITED, HOOK)
    assert action.writes
    directory = snapshot_of(slots={"praxion-run": HookSlotReading(SlotKind.OTHER)})
    left = by_id(plan_of(directory))[SHIM.id]
    assert left.verb is ActionVerb.UNTOUCHED
    assert not left.writes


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


def test_a_place_holding_a_directory_is_left_untouched_and_asks_nothing():
    occupied = by_id(plan_of(snapshot_of(surfaces={FILE.id: Occupied("a directory")})))[FILE.id]
    assert (occupied.verb, occupied.before_sha) == (ActionVerb.UNTOUCHED, None)
    assert not occupied.writes


def test_an_unchecked_surface_is_never_acted_on():
    snapshot = snapshot_of(surfaces={FILE.id: Unreadable("permission denied")})
    assert FILE.id not in by_id(plan_of(snapshot))


# --- The user's edits: keep and take --------------------------------------------------------------

PENDING_EDIT = {BLOCK.id: OLDER}


def pending_snapshot(**keywords) -> ProjectSnapshot:
    baselines = {**{spec.id: CURRENT for spec in BASELINED}, **PENDING_EDIT}
    return snapshot_of(surfaces={BLOCK.id: Content(EDITED)}, stamp=stamp_of(baselines), **keywords)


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


# --- Filters --------------------------------------------------------------------------------------


def test_local_only_plans_this_clones_machinery_and_never_the_stamp():
    snapshot = snapshot_of(
        surfaces={FILE.id: Missing()},
        slots={"praxion-run": HookSlotReading(SlotKind.ABSENT)},
        stamp=stamp_of(contract="0.66.0"),
    )
    plan = plan_of(snapshot, options=PlanOptions(local_only=True))
    assert verbs(plan) == {SHIM.id: ActionVerb.ADD}
    assert plan.stamp is None


def test_status_reports_every_state_and_committed_only_drops_the_local_ones():
    snapshot = snapshot_of(slots={"praxion-run": HookSlotReading(SlotKind.ABSENT)})
    contract = contract_of(*EVERY_ROW)
    every = status(snapshot, ANSWERS, contract, RENDERS)
    assert set(every) == {spec.id for spec in EVERY_ROW}
    committed = status(snapshot, ANSWERS, contract, RENDERS, committed_only=True)
    assert set(committed) == {spec.id for spec in EVERY_ROW if spec.scope is Scope.COMMITTED}
    assert committed[FILE.id] == every[FILE.id]


def test_status_reports_a_project_ahead_of_the_plugin_without_refusing():
    snapshot = snapshot_of(stamp=Ahead("0.99.0"))
    assert set(status(snapshot, ANSWERS, contract_of(*EVERY_ROW), RENDERS)) == {
        spec.id for spec in EVERY_ROW
    }


def test_hooks_kept_outside_the_repository_are_named_by_the_setting_as_written():
    snapshot = snapshot_of(
        slots={"praxion-run": HookSlotReading(SlotKind.ABSENT)},
        hooks_directory=Path("/shared/hooks"),
        configured_hooks="~/shared-hooks",
    )
    assert by_id(plan_of(snapshot))[SHIM.id].path == "~/shared-hooks/praxion-run"
    bare = snapshot_of(
        slots={"praxion-run": HookSlotReading(SlotKind.ABSENT)},
        hooks_directory=Path("/shared/hooks"),
    )
    assert by_id(plan_of(bare))[SHIM.id].path == "/shared/hooks/praxion-run"


# --- Refusals -------------------------------------------------------------------------------------


@pytest.mark.parametrize("command", [Command.APPLY, Command.UPGRADE])
def test_a_project_ahead_of_the_plugin_is_refused_with_the_plugin_update(command):
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot_of(stamp=Ahead("0.99.0")), command=command)
    error = refused.value
    assert error.status == EXIT_REFUSED
    assert error.code == "plugin-older"
    assert error.cause == (
        "the installed plugin is older than this project's setup (contract 0.70.0 < 0.99.0)."
    )
    assert error.why == "Changing it would undo a newer Praxion's work."
    assert error.fixes == (f"{PLUGIN_UPDATE}, then re-run: praxion-project {command.value}",)
    assert error.paths == ()


def test_an_upgrade_of_a_project_never_set_up_is_refused_and_names_the_setup():
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot_of(stamp=None), command=Command.UPGRADE)
    error = refused.value
    assert error.code == "not-set-up"
    assert error.cause == "Praxion is not set up in /project."
    assert error.why == "There is no setup here to bring current."
    assert error.fixes == ("praxion-project apply   (in a session: /praxion:onboard-project)",)


def test_a_local_only_setup_of_a_project_never_set_up_is_refused():
    with pytest.raises(PlanRefused, match="not set up"):
        plan_of(snapshot_of(stamp=None), options=PlanOptions(local_only=True))


def test_an_apply_or_an_upgrade_of_a_set_up_project_proceeds():
    assert plan_of(snapshot_of(stamp=None)).stamp is not None
    assert plan_of(snapshot_of(stamp=LegacyStamp(NOT_RECORDED)), command=Command.UPGRADE).stamp


def test_a_dirty_file_the_plan_would_change_is_refused_with_its_path():
    snapshot = stale_snapshot(FILE, BLOCK, dirty={"CONTRIBUTING.md", "CLAUDE.md", "README.md"})
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot, command=Command.UPGRADE)
    error = refused.value
    assert error.status == EXIT_REFUSED
    assert error.code == "dirty-files"
    assert error.cause == "2 file(s) it would change have uncommitted changes."
    assert error.why == "Praxion's changes would mix with yours in the same diff."
    assert error.paths == ("CLAUDE.md", "CONTRIBUTING.md")
    assert error.fixes == (
        "commit or stash them, then: praxion-project upgrade",
        "praxion-project upgrade --allow-dirty",
    )


def test_a_dirty_stamp_is_a_file_the_plan_would_change():
    snapshot = snapshot_of(stamp=stamp_of(contract="0.66.0"), dirty={STAMP_PATH})
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot)
    assert refused.value.paths == (STAMP_PATH,)


def test_dirty_files_the_plan_leaves_alone_are_no_reason_to_refuse():
    untouched = snapshot_of(dirty={"CONTRIBUTING.md", ".git/hooks/praxion-run"})
    assert plan_of(untouched).is_up_to_date
    kept = pending_snapshot(dirty={"CLAUDE.md"})
    plan = plan_of(kept, options=PlanOptions(keep=frozenset({BLOCK.id})))
    assert verbs(plan)[BLOCK.id] is ActionVerb.KEEP


def test_a_dirty_hook_in_a_tracked_hooks_directory_is_a_file_the_plan_would_change():
    snapshot = snapshot_of(
        slots={"praxion-run": HookSlotReading(SlotKind.FILE, digest=EDITED)},
        hooks_directory=Path("/project/.githooks"),
        configured_hooks=".githooks",
        dirty={".githooks/praxion-run"},
    )
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot)
    assert refused.value.code == "dirty-files"
    assert refused.value.paths == (".githooks/praxion-run",)


def test_allow_dirty_plans_over_uncommitted_changes():
    snapshot = stale_snapshot(FILE, dirty={"CONTRIBUTING.md"})
    plan = plan_of(snapshot, options=PlanOptions(allow_dirty=True))
    assert verbs(plan)[FILE.id] is ActionVerb.UPDATE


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
