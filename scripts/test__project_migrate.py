"""Unit tests for `_project_migrate.py`, and for how a project set up before stamps carried
baselines is judged and brought current.

The answers are read from snapshot values built in memory. The judgement runs over each frozen
past-release fixture (the trees earlier releases' onboardings left), copied into a throwaway
repository under `tmp_path`, read by the real snapshot and judged against the real contract.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import typing
from pathlib import Path

import pytest
from _project_answers import ALWAYS_PRESELECTED, Answers, DetectedSignals
from _project_classify import classify
from _project_contract import load_contract
from _project_migrate import HACKATHON_BLOCK, PLACEMENT_OF_STATE, implied_answers
from _project_plan import STAMP_SURFACE_ID, Command, PlanOptions, build
from _project_renders import build_renders
from _project_snapshot import (
    Content,
    HookDirectory,
    HookSlotReading,
    Missing,
    ProjectSnapshot,
    RegionAbsent,
    SlotKind,
    gather,
    text_digest,
)
from _project_stamp import (
    NOT_RECORDED,
    STAMP_PATH,
    FirstOnboarding,
    LegacyStamp,
    StampUnreadable,
    parse_stamp,
)
from _project_surface import (
    Capability,
    Decision,
    EnsureLines,
    Foreign,
    JsonEntries,
    ManagedHeader,
    Mode,
    Modified,
    Ok,
    Placement,
    Scope,
    Stale,
)
from _state_repo import (
    Dangling,
    ForeignReason,
    InRepo,
    NotYetLinked,
    SidecarIdentity,
    SidecarOwned,
)
from _state_repo import Foreign as ForeignShadow
from _state_repo import Placement as StatePlacement

CHECKOUT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "tests/acceptance/fixtures/past_releases").is_dir()
)
PAST_RELEASES = CHECKOUT / "tests/acceptance/fixtures/past_releases"
HISTORY = CHECKOUT / "claude/project-contract/history.json"
CONTRACT = load_contract(CHECKOUT)
SHAPES = ("version-only-stamp", "no-stamp", "partial-onboarding")
# A frozen `.html` file carries this suffix on disk; the fixture builder's own convention.
# Keep in step with `FROZEN_MARK` in tests/acceptance/fixtures/past_releases/build_fixtures.py and
# tests/acceptance/drivers/project_lifecycle.py.
FROZEN_MARK = ".frozen"

NO_SIGNALS = DetectedSignals(
    new_project=False,
    stack_detected=False,
    architecture_documented=True,
    ml_signals=False,
    obsidian_available=False,
)
ROOT = Path("/project")
PRESENT = Content(text_digest("a block an earlier release wrote"))
TESTING_BLOCK = "claude-md-testing"
ARCH_GATE = HookSlotReading(SlotKind.FILE, digest=text_digest("gate"), blocks=frozenset({"arch"}))
LEDGER = ".ai-state/TECH_DEBT_LEDGER.md"
PROCESS_HEADING = "## Praxion Process"


def snapshot_of(surfaces=None, slots=None, placement=None) -> ProjectSnapshot:
    return ProjectSnapshot(
        root=ROOT,
        is_praxion_checkout=False,
        placement=placement or InRepo(ROOT, ROOT / ".ai-state", ROOT),
        stamp=LegacyStamp(NOT_RECORDED),
        surfaces=surfaces or {},
        hooks=HookDirectory(ROOT / ".git/hooks", None, slots or {}),
        dirty_tracked_paths=frozenset(),
        signals=NO_SIGNALS,
    )


IDENTITY = SidecarIdentity(schema=1, id="my-app", origin=None)
STATE = ROOT / ".ai-state"
MOUNT = ROOT / ".ai-state-mount"
SIDECAR = ROOT / "sidecar.git"
STATES_OUTSIDE_THE_REPO = {
    "a sidecar mount": SidecarOwned(ROOT, STATE, MOUNT, MOUNT, SIDECAR, "main", IDENTITY),
    "a worktree before its link": NotYetLinked(ROOT, ROOT, SIDECAR, IDENTITY),
    "a dangling shadow": Dangling(ROOT, STATE, MOUNT),
    "a foreign shadow": ForeignShadow(ROOT, STATE, MOUNT, ForeignReason.IDENTITY_MISMATCH),
}


# --- The answers a project's surfaces imply -----------------------------------------------------


def test_a_project_showing_no_capability_gets_the_defaults_of_a_first_setup():
    answers = implied_answers(snapshot_of(), CONTRACT)

    assert answers == Answers(Mode.FULL, Placement.IN_REPO, ALWAYS_PRESELECTED)


def test_a_capability_block_in_the_instruction_file_implies_that_capability():
    answers = implied_answers(snapshot_of({TESTING_BLOCK: PRESENT}), CONTRACT)

    assert answers.capabilities == ALWAYS_PRESELECTED | {Capability.TESTS}


def test_a_capability_block_in_the_commit_gate_implies_that_capability():
    answers = implied_answers(snapshot_of(slots={"pre-commit": ARCH_GATE}), CONTRACT)

    assert answers.capabilities == ALWAYS_PRESELECTED | {Capability.ARCH}


@pytest.mark.parametrize("reading", [Missing(), RegionAbsent()])
def test_a_capability_whose_surface_is_not_there_falls_back_to_its_default(reading):
    answers = implied_answers(snapshot_of({TESTING_BLOCK: reading}), CONTRACT)

    assert Capability.TESTS not in answers.capabilities


def test_the_hackathon_block_implies_hackathon_mode_with_no_optional_capability():
    surfaces = {HACKATHON_BLOCK: PRESENT, TESTING_BLOCK: PRESENT}

    answers = implied_answers(snapshot_of(surfaces), CONTRACT)

    assert answers == Answers(Mode.HACKATHON, Placement.IN_REPO, ALWAYS_PRESELECTED)


@pytest.mark.parametrize(
    "state", STATES_OUTSIDE_THE_REPO.values(), ids=STATES_OUTSIDE_THE_REPO.keys()
)
def test_state_placed_anywhere_but_an_ordinary_directory_implies_sidecar_placement(state):
    answers = implied_answers(snapshot_of(placement=state), CONTRACT)

    assert answers.placement is Placement.SIDECAR


def test_every_state_placement_implies_a_placement_answer():
    assert set(PLACEMENT_OF_STATE) == set(typing.get_args(StatePlacement))


@pytest.mark.parametrize(
    "state", STATES_OUTSIDE_THE_REPO.values(), ids=STATES_OUTSIDE_THE_REPO.keys()
)
def test_a_hackathon_block_in_a_sidecar_project_leaves_it_in_full_mode(state):
    snapshot = snapshot_of({HACKATHON_BLOCK: PRESENT}, placement=state)

    answers = implied_answers(snapshot, CONTRACT)

    assert (answers.mode, answers.placement) == (Mode.FULL, Placement.SIDECAR)


def test_a_project_that_records_its_answers_is_refused():
    recorded = ProjectSnapshot(**{**vars(snapshot_of()), "signals": None})

    with pytest.raises(ValueError, match="records its answers"):
        implied_answers(recorded, CONTRACT)


# --- Reading a v1 stamp a model wrote ------------------------------------------------------------

V1_TIME = "2026-11-25T05:18:24Z"


def parse_v1(document) -> LegacyStamp:
    reading = parse_stamp(json.dumps(document), CONTRACT.every_row, CONTRACT.version)
    assert isinstance(reading, LegacyStamp), reading
    return reading


@pytest.mark.parametrize("version", ["unknown", "v0.68.0", "", "0.68.0-beta", 68, None, ["0.68.0"]])
def test_a_v1_version_that_does_not_read_as_a_release_migrates_as_not_recorded(version):
    reading = parse_v1({"onboarded_with_version": version, "onboarded_at": V1_TIME})

    assert reading.first == FirstOnboarding(version=None, at=V1_TIME)


@pytest.mark.parametrize(
    "at", ["2026-11-25", "2026-11-25 05:18:24", "2026-11-25T05:18:24", "today", 1764048000, None]
)
def test_a_v1_time_that_does_not_read_as_an_instant_migrates_as_not_recorded(at):
    reading = parse_v1({"onboarded_with_version": "0.68.0", "onboarded_at": at})

    assert reading.first == FirstOnboarding(version="0.68.0", at=None)


def test_a_v1_stamp_that_is_not_json_is_the_one_still_refused():
    with pytest.raises(StampUnreadable):
        parse_stamp("onboarded_with_version: 0.68.0\n", CONTRACT.every_row, CONTRACT.version)


# --- Judging a past release's tree by evidence ---------------------------------------------------

# Each record header a past release's tree holds, so every header is held to the claim that every
# release wrote its region as the current one does.
RECORD_HEADERS_WRITTEN = [
    pytest.param(shape, spec, id=f"{shape}-{spec.id}")
    for shape in SHAPES
    for spec in CONTRACT.surfaces
    if isinstance(spec.policy, ManagedHeader)
    and (PAST_RELEASES / shape / "project" / spec.policy.path).is_file()
]


def past_project(shape: str, destination: Path) -> Path:
    """The tree a past release's onboarding left, in a repository of its own; hooks aside."""
    shutil.copytree(PAST_RELEASES / shape / "project", destination)
    for frozen in destination.rglob(f"*{FROZEN_MARK}"):
        frozen.rename(frozen.with_name(frozen.name.removesuffix(FROZEN_MARK)))
    subprocess.run(["git", "init", "-q", str(destination)], check=True)
    return destination


def committed_states(root: Path):
    snapshot = gather(root, CONTRACT, plugin_registry=root / "none", search_path="")
    answers = implied_answers(snapshot, CONTRACT)
    renders = build_renders(CONTRACT, CHECKOUT, snapshot.hooks.directory)
    states = classify(snapshot, answers, CONTRACT, renders)
    committed = {spec.id for spec in CONTRACT.surfaces if spec.scope is Scope.COMMITTED}
    return {surface_id: state for surface_id, state in states.items() if surface_id in committed}


@pytest.mark.parametrize("shape", SHAPES)
def test_every_committed_surface_a_past_release_wrote_reads_as_praxions(shape, tmp_path):
    states = committed_states(past_project(shape, tmp_path / "old"))

    foreign = {surface_id for surface_id, state in states.items() if isinstance(state, Foreign)}
    assert foreign == set(), states


@pytest.mark.parametrize("shape", ["version-only-stamp", "no-stamp"])
def test_an_instruction_file_block_a_past_release_wrote_reads_as_stale(shape, tmp_path):
    states = committed_states(past_project(shape, tmp_path / "old"))

    assert states["claude-md-praxion-process"] == Stale()


def test_every_record_header_the_contract_names_is_held_by_a_past_release_tree():
    held = {param.values[1].id for param in RECORD_HEADERS_WRITTEN}

    assert held == {spec.id for spec in CONTRACT.surfaces if isinstance(spec.policy, ManagedHeader)}


@pytest.mark.parametrize(("shape", "header"), RECORD_HEADERS_WRITTEN)
def test_a_record_header_every_release_wrote_alike_reads_as_current_under_appended_rows(
    shape, header, tmp_path
):
    root = past_project(shape, tmp_path / "old")
    with (root / header.policy.path).open("a", encoding="utf-8") as record:
        record.write("| row-001 | low | a row the pipeline appended |\n")

    assert committed_states(root)[header.id] == Ok()


@pytest.mark.parametrize("shape", SHAPES)
def test_an_edited_record_header_is_the_users_change_never_stale(shape, tmp_path):
    root = past_project(shape, tmp_path / "old")
    ledger = root / LEDGER
    ledger.write_text(ledger.read_text().replace("| id |", "| our id |", 1))

    assert committed_states(root)["tech-debt-ledger"] == Modified(Decision.PENDING)


@pytest.mark.parametrize("shape", ["version-only-stamp", "no-stamp"])
def test_an_edited_instruction_file_block_is_the_users_change_never_stale(shape, tmp_path):
    root = past_project(shape, tmp_path / "old")
    claude_md = root / "CLAUDE.md"
    heading = f"{PROCESS_HEADING}\n"
    claude_md.write_text(claude_md.read_text().replace(heading, f"{heading}Our own rule.\n", 1))

    assert committed_states(root)["claude-md-praxion-process"] == Modified(Decision.PENDING)


def test_every_line_or_entry_a_past_release_wrote_is_current_or_retired():
    """Lines and entries are judged by inclusion, so a past element left in place is stale only
    when the contract names it retired: the history must hold no element it has forgotten."""
    history = json.loads(HISTORY.read_text(encoding="utf-8"))["surfaces"]
    element_rows = [
        spec for spec in CONTRACT.surfaces if isinstance(spec.policy, (EnsureLines, JsonEntries))
    ]

    forgotten = {
        spec.id: sorted(_past_elements(history[spec.id]) - _known_elements(spec.policy))
        for spec in element_rows
    }

    assert forgotten == {spec.id: [] for spec in element_rows}


def _past_elements(releases: dict) -> set[str]:
    return {
        element
        for value in releases.values()
        for element in value.get("lines", value.get("entries", []))
    }


def _known_elements(policy: EnsureLines | JsonEntries) -> set[str]:
    current = policy.lines if isinstance(policy, EnsureLines) else policy.entries
    return {*current, *policy.retired}


# --- The first apply -----------------------------------------------------------------------------


def first_apply(root: Path):
    snapshot = gather(root, CONTRACT, plugin_registry=root / "none", search_path="")
    renders = build_renders(CONTRACT, CHECKOUT, snapshot.hooks.directory)
    answers = implied_answers(snapshot, CONTRACT)
    return build(
        Command.UPGRADE, snapshot, answers, CONTRACT, renders, PlanOptions(allow_dirty=True)
    )


@pytest.mark.parametrize(("shape", "header"), RECORD_HEADERS_WRITTEN)
def test_the_first_apply_writes_a_baseline_for_every_record_header_it_leaves_current(
    shape, header, tmp_path
):
    plan = first_apply(past_project(shape, tmp_path / "old"))

    assert header.id in plan.stamp.surfaces


def test_the_first_apply_keeps_the_v1_stamps_first_onboarding(tmp_path):
    plan = first_apply(past_project("version-only-stamp", tmp_path / "old"))

    v1 = json.loads((PAST_RELEASES / "version-only-stamp/project" / STAMP_PATH).read_text())
    assert plan.stamp.first == FirstOnboarding(v1["onboarded_with_version"], v1["onboarded_at"])


def test_the_first_apply_records_the_first_onboarding_as_not_known_without_a_stamp(tmp_path):
    plan = first_apply(past_project("no-stamp", tmp_path / "old"))

    assert plan.stamp.first == NOT_RECORDED


def test_a_v1_stamp_naming_a_newer_release_is_still_behind(tmp_path):
    root = past_project("version-only-stamp", tmp_path / "old")
    (root / STAMP_PATH).write_text(json.dumps({"onboarded_with_version": "999.0.0"}))

    plan = first_apply(root)

    rewritten = [action for action in plan.changes if action.surface_id == STAMP_SURFACE_ID]
    assert len(rewritten) == 1, plan.actions
    assert plan.stamp.contract == CONTRACT.version
