"""Unit tests for `_project_classify.py`: every policy's state space, judged from a snapshot value
built in memory. Nothing here reads a file or runs git.

`state_of` classifies one row and checks, on every call, that the state is one its policy admits.
"""

from __future__ import annotations

import copy
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import pytest
from _project_answers import Answers
from _project_classify import (
    FOREIGN_HOOK,
    NOT_PRAXIONS,
    UNUSABLE_SLOT,
    PresenceOnly,
    Render,
    classify,
)
from _project_contract import Contract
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
    WrapperChain,
    declared_region,
    present_lines,
    text_digest,
)
from _project_stamp import NOT_RECORDED, Ahead, LegacyStamp, Profile, Stamp, SurfaceRecord
from _project_surface import (
    Absent,
    Capability,
    CreateIfAbsent,
    Decision,
    EnsureLines,
    External,
    Foreign,
    GitConfig,
    HookBlock,
    HookSlot,
    JsonEntries,
    JsonSetting,
    Klass,
    Link,
    ManagedBlock,
    ManagedHeader,
    Mode,
    Modified,
    Ok,
    Placement,
    Remote,
    Scope,
    Seed,
    Stale,
    SurfaceSpec,
    Unchecked,
    legal_states,
)
from _state_repo import InRepo

VERSION = "0.70.0"
CORE_IN_REPO = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE}))
CORE_SIDECAR = Answers(Mode.FULL, Placement.SIDECAR, frozenset({Capability.CORE}))

CURRENT = text_digest("what this release writes")
OLDER = text_digest("what an earlier release wrote")
EDITED = text_digest("what the user wrote")
# The person's own file where Praxion writes one: theirs to keep, or to hand to Praxion.
HELD = Foreign(NOT_PRAXIONS, Decision.PENDING)


def row(surface_id: str, policy, scope: Scope = Scope.COMMITTED, **fields) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=scope,
        klass=Klass.MACHINERY,
        policy=policy,
        since=VERSION,
        changed_in=VERSION,
        **fields,
    )


FILE = row("contributing", CreateIfAbsent("CONTRIBUTING.md", "templates/contributing.tmpl"))
BLOCK = row("claude-md-pipeline", ManagedBlock("CLAUDE.md", "## Agent Pipeline", "blocks/p.md"))
HEADER = row("ledger", ManagedHeader(".ai-state/LEDGER.md", "| id | status |", "record/l.tmpl"))
SEED = row("calibration-log", Seed(".ai-state/calibration_log.md", "record/c.tmpl"))
IGNORE = row("gitignore", EnsureLines(".gitignore", "Praxion", (".ai-work/", ".env"), retired=()))
ATTRIBUTES = row(
    "gitattributes",
    EnsureLines(".gitattributes", "Praxion", ("a.jsonl merge=new",), retired=("b merge=old",)),
)
SETTINGS = row(
    "settings",
    JsonEntries(
        ".claude/settings.json",
        "/permissions/allow",
        entries=("Edit(.ai-work/**)",),
        retired=("Write(.ai-work/**)",),
    ),
)
SHIM = row("hook-shim", HookSlot("praxion-run"), Scope.LOCAL)
FINALIZE_HOOK = row("hook-post-merge", HookSlot("post-merge"), Scope.LOCAL)
TESTS_BLOCK = row("hook-tests", HookBlock("pre-commit", "tests"), Scope.LOCAL)
DRIVER = row("merge-driver", GitConfig("merge.x.driver", '"{{RUN}}" driver.py'), Scope.LOCAL)
LINK = row(
    "sidecar-link",
    Link(".ai-state", ".praxion-state/.ai-state"),
    Scope.LOCAL,
    placements=frozenset({Placement.SIDECAR}),
)
SETTING = row(
    "obsidian-link-safety-useMarkdownLinks",
    JsonSetting(".obsidian/app.json", "/useMarkdownLinks", True),
)
BASELINE_ROWS = [FILE, BLOCK, HEADER, SETTING]


def snapshot_of(surfaces=None, slots=None, stamp=None) -> ProjectSnapshot:
    root = Path("/project")
    return ProjectSnapshot(
        root=root,
        is_praxion_checkout=False,
        placement=InRepo(root, root / ".ai-state", root),
        stamp=stamp,
        surfaces=surfaces or {},
        hooks=HookDirectory(root / ".git" / "hooks", None, slots or {}),
        dirty_tracked_paths=frozenset(),
    )


def contract_of(*rows: SurfaceSpec) -> Contract:
    return Contract(VERSION, rows, (), "digest")


def stamp_with(baselines=None, profile: Profile = Profile.MANAGED) -> Stamp:
    return Stamp(
        contract=VERSION,
        profile=profile,
        first=NOT_RECORDED,
        answers=CORE_IN_REPO,
        surfaces={
            surface_id: SurfaceRecord(baseline)
            for surface_id, baseline in (baselines or {}).items()
        },
    )


def state_of(spec, *, reading=None, slot=None, stamp=None, render=None, answers=CORE_IN_REPO):
    surfaces = {} if reading is None else {spec.id: reading}
    slot_name = getattr(spec.policy, "name", None) or getattr(spec.policy, "slot", None)
    slots = {} if slot is None else {slot_name: slot}
    renders = {} if render is None else {spec.id: render}
    states = classify(snapshot_of(surfaces, slots, stamp), answers, contract_of(spec), renders)
    state = states[spec.id]
    assert type(state) in legal_states(spec.policy)
    return state


CACHE = "/home/me/.claude/plugins/cache/owner/praxion"
SELF_HOSTED = "/home/me/dev/praxion/scripts/git-finalize-hook.sh"


def hook(digest: str | None = None, **fields) -> HookSlotReading:
    return HookSlotReading(SlotKind.FILE, digest=digest or EDITED, **fields)


# --- The baseline rule ---------------------------------------------------------------------


@pytest.mark.parametrize("spec", BASELINE_ROWS, ids=lambda spec: spec.id)
@pytest.mark.parametrize(
    ("live", "baseline", "expected"),
    [
        (CURRENT, CURRENT, Ok()),
        (CURRENT, OLDER, Ok()),
        (OLDER, OLDER, Stale()),
        (EDITED, CURRENT, Modified(Decision.KEPT)),
        (EDITED, OLDER, Modified(Decision.PENDING)),
    ],
    ids=["current", "current-after-edit", "untouched-old", "edit-over-current", "edit-over-old"],
)
def test_a_surface_with_a_baseline_follows_the_baseline_rule(spec, live, baseline, expected):
    state = state_of(
        spec,
        reading=Content(live),
        stamp=stamp_with({spec.id: baseline}),
        render=Render(CURRENT),
    )

    assert state == expected


@pytest.mark.parametrize("spec", BASELINE_ROWS, ids=lambda spec: spec.id)
def test_with_a_baseline_past_renders_are_never_read(spec):
    state = state_of(
        spec,
        reading=Content(OLDER),
        stamp=stamp_with({spec.id: CURRENT}),
        render=Render(CURRENT, past=frozenset({OLDER})),
    )

    assert state == Modified(Decision.KEPT)


@pytest.mark.parametrize("spec", BASELINE_ROWS, ids=lambda spec: spec.id)
@pytest.mark.parametrize(
    ("stamp", "unmatched"),
    [
        (stamp_with(), HELD),
        (None, HELD),
        (LegacyStamp(NOT_RECORDED), Modified(Decision.PENDING)),
        (Ahead("9.0.0"), Modified(Decision.PENDING)),
    ],
    ids=["current-stamp", "no-stamp", "legacy-stamp", "ahead-stamp"],
)
def test_without_a_baseline_a_surface_is_judged_by_who_set_the_project_up(spec, stamp, unmatched):
    render = Render(CURRENT, past=frozenset({OLDER}))

    assert state_of(spec, reading=Content(CURRENT), stamp=stamp, render=render) == Ok()
    assert state_of(spec, reading=Content(OLDER), stamp=stamp, render=render) == Stale()
    assert state_of(spec, reading=Content(EDITED), stamp=stamp, render=render) == unmatched


def test_a_used_ledger_is_current_and_its_old_header_is_stale():
    template = "# Ledger\n\n| id | status |\n|---|---|\n"
    old_template = "# Ledger\n\n| id |\n|---|\n"
    rows = "| td-1 | open |\n| td-2 | resolved |\n"

    def header_of(text: str) -> str:
        return text_digest(declared_region(text, "| id | status |"))

    current = Render(header_of(template))
    used = state_of(
        HEADER,
        reading=Content(header_of(template + rows)),
        stamp=stamp_with({HEADER.id: header_of(template)}),
        render=current,
    )
    used_under_an_old_header = state_of(
        HEADER,
        reading=Content(header_of(old_template + rows)),
        stamp=stamp_with({HEADER.id: header_of(old_template)}),
        render=current,
    )

    assert used == Ok()
    assert used_under_an_old_header == Stale()


@pytest.mark.parametrize("spec", [BLOCK, SETTING], ids=lambda spec: spec.id)
def test_a_block_or_a_key_missing_from_a_shared_file_is_absent(spec):
    baselines = stamp_with({spec.id: CURRENT})

    assert state_of(spec, reading=RegionAbsent(), stamp=baselines, render=Render(CURRENT)) == (
        Absent()
    )


@pytest.mark.parametrize(
    ("baseline", "expected"),
    [
        (CURRENT, Modified(Decision.KEPT)),
        (OLDER, Modified(Decision.PENDING)),
        (None, HELD),
    ],
)
def test_a_header_gone_from_its_file_is_a_change_to_it(baseline, expected):
    baselines = {} if baseline is None else {HEADER.id: baseline}
    render = Render(CURRENT, past=frozenset({OLDER}))

    state = state_of(HEADER, reading=RegionAbsent(), stamp=stamp_with(baselines), render=render)

    assert state == expected


@pytest.mark.parametrize("spec", [BLOCK, HEADER], ids=lambda spec: spec.id)
def test_a_surface_filled_in_per_project_is_judged_by_presence(spec):
    assert state_of(spec, reading=Content(EDITED), render=PresenceOnly()) == Ok()
    assert state_of(spec, reading=RegionAbsent(), render=PresenceOnly()) == Absent()
    assert state_of(spec, reading=Missing(), render=PresenceOnly()) == Absent()


# --- Readings that carry no content --------------------------------------------------------


DENIED = "CLAUDE.md cannot be read: Permission denied"


def test_a_place_held_by_the_persons_own_file_awaits_their_decision_and_a_directory_none():
    held = state_of(FILE, reading=Content(EDITED), stamp=stamp_with(), render=Render(CURRENT))
    occupied = state_of(FILE, reading=Occupied("a directory"), render=Render(CURRENT))

    assert (held.decision, occupied.decision) == (Decision.PENDING, None)


@pytest.mark.parametrize("spec", [*BASELINE_ROWS, IGNORE, SETTINGS], ids=lambda spec: spec.id)
@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        (Missing(), Absent()),
        (Occupied("a directory"), Foreign("a directory")),
        (Unreadable(DENIED), Unchecked(DENIED)),
    ],
    ids=["missing", "a-foreign-directory", "unreadable"],
)
def test_an_empty_place_is_absent_a_foreign_file_is_foreign_and_a_failed_read_unchecked(
    spec, reading, expected
):
    state = state_of(spec, reading=reading, stamp=stamp_with(), render=Render(CURRENT))

    assert state == expected


def test_a_reading_the_policy_never_produces_is_refused():
    with pytest.raises(AssertionError, match="never produces"):
        state_of(FILE, reading=ConfigValue("x"), render=Render(CURRENT))


# --- Presence and set inclusion ------------------------------------------------------------


@pytest.mark.parametrize(
    "reading", [Content(EDITED), Occupied("a directory"), Unreadable("denied")]
)
def test_a_seeded_record_is_current_once_anything_holds_its_place(reading):
    assert state_of(SEED, reading=reading) == Ok()


def test_a_seeded_record_that_is_not_there_is_absent():
    assert state_of(SEED, reading=Missing()) == Absent()


def test_a_users_extra_gitignore_line_leaves_the_block_current():
    text = "node_modules/\n# Praxion\n.ai-work/\n  .env\nmy-secrets.txt\n"
    reading = Elements(present_lines(text, IGNORE.policy.lines))

    assert state_of(IGNORE, reading=reading) == Ok()


@pytest.mark.parametrize(
    ("spec", "present", "expected"),
    [
        (IGNORE, {".ai-work/"}, Stale()),
        (ATTRIBUTES, {"a.jsonl merge=new"}, Ok()),
        (ATTRIBUTES, {"a.jsonl merge=new", "b merge=old"}, Stale()),
        (SETTINGS, {"Edit(.ai-work/**)", "Bash(ls)"}, Ok()),
        (SETTINGS, {"Edit(.ai-work/**)", "Write(.ai-work/**)"}, Stale()),
        (SETTINGS, set(), Stale()),
    ],
    ids=[
        "a-line-missing",
        "attributes-current",
        "a-retired-line-left",
        "an-unknown-entry-ignored",
        "a-retired-entry-left",
        "no-entry",
    ],
)
def test_lines_and_entries_are_judged_by_set_inclusion(spec, present, expected):
    assert state_of(spec, reading=Elements(frozenset(present))) == expected


# --- Hooks, git settings and links ---------------------------------------------------------


@pytest.mark.parametrize(
    ("slot", "expected"),
    [
        (HookSlotReading(SlotKind.ABSENT), Absent()),
        (HookSlotReading(SlotKind.OTHER), Foreign(UNUSABLE_SLOT, chainable=True)),
        (hook(CURRENT), Ok()),
        (hook(OLDER), Stale()),
        (hook(symlink_target=f"{CACHE}/0.68.0/scripts/git-finalize-hook.sh"), Stale()),
        (hook(symlink_target=f"{CACHE}/0.70.0/scripts/git-finalize-hook.sh"), Stale()),
        (hook(symlink_target=SELF_HOSTED), Stale()),
        (
            HookSlotReading(SlotKind.OTHER, symlink_target=f"{CACHE}/0.5.0/x/git-finalize-hook.sh"),
            Stale(),
        ),
        (HookSlotReading(SlotKind.OTHER, symlink_target=SELF_HOSTED), Stale()),
        (
            HookSlotReading(SlotKind.OTHER, symlink_target="/gone/lefthook"),
            Foreign(UNUSABLE_SLOT, chainable=True),
        ),
        (hook(blocks=frozenset({"core"})), Stale()),
        (hook(symlink_target="/usr/local/bin/lefthook"), Foreign(FOREIGN_HOOK, chainable=True)),
        (hook(pre_praxion_sibling=True), Foreign(FOREIGN_HOOK, chainable=True)),
        (hook(wrapper=WrapperChain.INTACT), Ok()),
        (hook(wrapper=WrapperChain.BEHIND), Stale()),
        (hook(wrapper=WrapperChain.INTACT, pre_praxion_sibling=True), Ok()),
        (hook(base_digest=CURRENT, blocks=frozenset({"arch"})), Ok()),
        (hook(base_digest=OLDER, blocks=frozenset({"arch"})), Stale()),
        (hook(base_digest=EDITED, blocks=frozenset({"arch"})), Stale()),
    ],
    ids=[
        "absent",
        "unusable",
        "current",
        "an-earlier-release",
        "a-live-link-into-an-older-cache-version",
        "a-live-link-into-the-current-cache-version",
        "a-live-link-to-a-self-hosted-checkout",
        "a-dangling-cache-link",
        "a-dangling-link-to-a-self-hosted-checkout",
        "a-dangling-link-to-another-file",
        "a-composed-hook-with-other-blocks",
        "a-hook-manager-link",
        "a-users-hook",
        "a-wrapper-whose-chain-call-runs-praxions-step",
        "a-wrapper-behind-the-writer",
        "a-wrapper-over-the-preserved-hook",
        "a-composed-hook-whose-base-is-current",
        "a-composed-hook-whose-base-is-an-earlier-release",
        "a-composed-hook-whose-base-is-neither",
    ],
)
def test_a_hook_slot_is_judged_by_its_markers(slot, expected):
    assert (
        state_of(FINALIZE_HOOK, slot=slot, render=Render(CURRENT, past=frozenset({OLDER})))
        == expected
    )


@pytest.mark.parametrize(
    ("slot", "expected"),
    [
        (HookSlotReading(SlotKind.ABSENT), Absent()),
        (hook(CURRENT), Ok()),
        (hook(OLDER), Stale()),
        (hook(), Foreign(FOREIGN_HOOK, chainable=False)),
        (hook(symlink_target="/usr/local/bin/lefthook"), Foreign(FOREIGN_HOOK, chainable=False)),
        (HookSlotReading(SlotKind.OTHER), Foreign(UNUSABLE_SLOT, chainable=False)),
        (
            HookSlotReading(SlotKind.OTHER, symlink_target="/gone/lefthook"),
            Foreign(UNUSABLE_SLOT, chainable=False),
        ),
    ],
    ids=[
        "absent",
        "current",
        "an-earlier-release",
        "a-users-file",
        "a-link-to-another-file",
        "a-directory",
        "a-dangling-link",
    ],
)
def test_the_shim_slot_is_never_chainable_since_git_never_runs_the_shim(slot, expected):
    assert state_of(SHIM, slot=slot, render=Render(CURRENT, past=frozenset({OLDER}))) == expected


@pytest.mark.parametrize(
    ("slot", "expected"),
    [
        (hook(blocks=frozenset({"core", "tests"})), Ok()),
        (hook(blocks=frozenset({"core"})), Absent()),
        (HookSlotReading(SlotKind.ABSENT), Absent()),
        (HookSlotReading(SlotKind.OTHER), Absent()),
    ],
    ids=["marked", "not-marked", "no-hook", "a-slot-that-is-no-file"],
)
def test_a_capability_block_is_judged_by_its_marker_in_the_composed_hook(slot, expected):
    assert state_of(TESTS_BLOCK, slot=slot) == expected


@pytest.mark.parametrize(
    ("value", "render", "expected"),
    [
        (None, Render("current"), Absent()),
        ("current", Render("current"), Ok()),
        ("python3 /cache/praxion/0.68.0/scripts/driver.py", Render("current"), Stale()),
    ],
    ids=["unset", "current", "an-old-pinned-path"],
)
def test_a_git_setting_is_judged_by_its_value_in_this_clone(value, render, expected):
    assert state_of(DRIVER, reading=ConfigValue(value), render=render) == expected


def test_a_git_setting_that_cannot_be_read_is_unchecked():
    reading = Unreadable("git config merge.x.driver failed: locked")

    assert state_of(DRIVER, reading=reading, render=Render("current")) == Unchecked(reading.reason)


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        (LinkTarget(".praxion-state/.ai-state"), Ok()),
        (LinkTarget("/elsewhere"), Foreign("a link to /elsewhere")),
        (Occupied("not a link"), Foreign("not a link")),
        (Missing(), Absent()),
        (Unreadable("denied"), Unchecked("denied")),
    ],
    ids=["its-target", "another-target", "not-a-link", "missing", "unreadable"],
)
def test_a_link_is_judged_by_where_it_points(reading, expected):
    assert state_of(LINK, reading=reading, answers=CORE_SIDECAR) == expected


# --- The rows classified --------------------------------------------------------------------


def test_only_the_rows_the_answers_call_for_are_classified():
    tests_only = row("tests-block", Seed("tests.md", "t.tmpl"), capability=Capability.TESTS)
    hackathon_only = row("hackathon", Seed("h.md", "h.tmpl"), modes=frozenset({Mode.HACKATHON}))
    surfaces = {spec.id: Missing() for spec in (SEED, tests_only, hackathon_only, LINK)}

    states = classify(
        snapshot_of(surfaces),
        CORE_IN_REPO,
        contract_of(SEED, tests_only, hackathon_only, LINK),
        {},
    )

    assert dict(states) == {SEED.id: Absent()}
    assert isinstance(states, MappingProxyType)


def test_a_surface_another_installer_or_a_remote_service_owns_gets_no_state_here():
    external = row("lint-hook", External("pre-commit"))
    remote = row("branch-protection", Remote("github"), Scope.OUTSIDE)

    states = classify(snapshot_of(), CORE_IN_REPO, contract_of(external, remote), {})

    assert dict(states) == {}


def _gate_block_states(snapshot: ProjectSnapshot) -> dict:
    slots = {"pre-commit": hook()}
    snapshot = replace(snapshot, hooks=snapshot_of(slots=slots).hooks)
    return dict(classify(snapshot, CORE_IN_REPO, contract_of(TESTS_BLOCK), {}))


def test_a_praxion_checkout_is_judged_without_the_rows_its_profile_leaves_out():
    praxion = replace(snapshot_of(stamp=stamp_with()), is_praxion_checkout=True)

    assert _gate_block_states(praxion) == {}


def test_a_stamp_recording_plugin_source_does_not_make_a_project_the_plugin_source():
    stamp = stamp_with(profile=Profile.PLUGIN_SOURCE)

    assert TESTS_BLOCK.id in _gate_block_states(snapshot_of(stamp=stamp))


@pytest.mark.parametrize("spec", [*BASELINE_ROWS, SHIM, DRIVER], ids=lambda spec: spec.id)
def test_a_row_judged_against_a_render_needs_one(spec):
    surfaces = {spec.id: Content(CURRENT) if spec.scope is Scope.COMMITTED else ConfigValue(None)}
    slots = {"praxion-run": HookSlotReading(SlotKind.ABSENT)}

    with pytest.raises(ValueError, match=f"no render was given for surface {spec.id}"):
        classify(snapshot_of(surfaces, slots), CORE_IN_REPO, contract_of(spec), {})


@pytest.mark.parametrize(
    ("spec", "reading", "slot"),
    [(SHIM, None, hook()), (DRIVER, ConfigValue("anything"), None)],
    ids=["hook-slot", "git-setting"],
)
def test_a_hook_or_git_setting_row_is_never_judged_by_presence(spec, reading, slot):
    with pytest.raises(ValueError, match=f"surface {spec.id} is judged against a render"):
        state_of(spec, reading=reading, slot=slot, render=PresenceOnly())


class _UnknownPolicy:
    """A policy variant the classifier does not know; construction would refuse it, so it is set
    on a copy of a row directly."""


def test_an_unknown_policy_variant_is_unreachable():
    spec = copy.copy(SEED)
    object.__setattr__(spec, "policy", _UnknownPolicy())

    with pytest.raises(AssertionError, match="unhandled case: <.*_UnknownPolicy"):
        classify(snapshot_of(), CORE_IN_REPO, contract_of(spec), {})
