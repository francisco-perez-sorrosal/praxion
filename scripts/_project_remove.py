"""`praxion-project remove` for the committed surfaces: take back what Praxion added to the project
and keep what is the user's.

The plan is a pure function of values read once (`plan_removal`): every committed machinery row
the recorded answers select, judged under the baseline rule, becomes an action.

- a block, lines, entries, setting or whole file still holding what Praxion wrote (`ok`, or `stale`
  because the user never touched an older version) is removed, and nothing else in its file; a
  block holding text filled in per project (the test layout, the sidecar's name) is judged against
  the block as Praxion fills it for the project now, and one that differs is the user's;
- one the user edited is kept where it is and listed, so the edit is never lost;
- an asset (a project document or baseline Praxion created) is kept; with `--purge` each one
  still exactly as Praxion created it is deleted and a changed one stays;
- the record, `.ai-state/`, goes as a whole, stamp included, and only when git holds every byte of
  it: the run prints the command that brings it back from history. A file git does not hold
  refuses the run (`record-uncommitted`); `--purge` deletes the record anyway and names each such
  file. `.ai-work/` goes too, unless a pipeline in it is unfinished (`pipeline-unfinished`, which
  `--purge` overrides). The two directories' facts and refusals are in `_project_remove_record`;
- the project leaves the machine's registry.

It is a reviewable change and never a commit: nothing is staged, and a file the removal would
change that holds uncommitted edits refuses the run (`dirty-files`) before anything is written.
The record goes last, so a run that stops half way still finds the stamp and a second `remove`
finishes the job.

This clone's own machinery goes with them: the hooks (a hook Praxion replaced is put back from its
`.pre-praxion` copy, byte for byte, and one chained under another manager is unchained), the commit
gate, the shim and the merge driver, and under sidecar placement the entries Praxion added to
`.git/info/exclude`. `--local-only` takes only those, so it never touches a committed file or the
stamp: it is what the machine uninstall runs for each project.

Still to come, in its own place: the leftovers a removal lists.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import argparse
import shutil
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from _contract_fills import filled_templates, read_template_facts
from _exit_contract import EXIT_OK
from _project_answers import Answers
from _project_apply import TemplateText, WriteFailed, apply_committed, template_reader
from _project_apply_local import remove_local
from _project_args import UsageProblem
from _project_contract import Contract
from _project_plan import (
    REMOVE_ORDER,
    WITHDRAWABLE_POLICIES,
    Action,
    ActionVerb,
    Command,
    Plan,
    PlanRefused,
    Stage,
    live_sha,
    refuse_ahead,
    refuse_dirty,
    stage_of,
    surface_path,
)
from _project_registry import RegistryUnreadable, drop
from _project_remove_record import (
    WORKING_DIRECTORY,
    CommittedRecord,
    NoRecord,
    NoWorkingDirectory,
    RecordFacts,
    UncommittedRecord,
    WorkingDirectory,
    WorkingFacts,
    gather_record,
    gather_working_directory,
    refuse_uncommitted_record,
    refuse_unfinished_pipelines,
    restore_command,
)
from _project_render import ProjectInfo, SurfaceRow, envelope, join_blocks, outcome_of
from _project_render_plan import PlanReport, PlanRow, plan_json, plan_listing, render_plan
from _project_renders import PRESENCE_ONLY_ROWS
from _project_report import surface_row
from _project_sidecar import sidecar_id_for, take_out_ignores
from _project_snapshot import (
    STATE_DIRECTORY,
    Content,
    ProjectSnapshot,
    block_digest,
    text_digest,
)
from _project_stamp import STAMP_PATH, Stamp, render_stamp
from _project_surface import (
    Capability,
    CreateIfAbsent,
    HookSlot,
    JsonSetting,
    Klass,
    Link,
    ManagedBlock,
    ManagedHeader,
    Modified,
    Ok,
    Placement,
    Scope,
    Seed,
    Stale,
    SurfaceSpec,
    SurfaceState,
)
from _project_verbs import Outcome, World, registry_of, status_report

RECORD_SURFACE_ID = "record"
RECORD_ROW = SurfaceRow(
    RECORD_SURFACE_ID, STATE_DIRECTORY, "", Capability.CORE, Scope.COMMITTED, Klass.RECORD
)
WORKING_SURFACE_ID = "ai-work"
WORKING_ROW = SurfaceRow(
    WORKING_SURFACE_ID, WORKING_DIRECTORY, "", Capability.CORE, Scope.COMMITTED, Klass.ASSET
)
# Rows of the plan that are no surface of the contract: a directory the removal deletes whole.
DIRECTORY_ROWS = {RECORD_SURFACE_ID: RECORD_ROW, WORKING_SURFACE_ID: WORKING_ROW}
CONFIRMATION = "yes"

# --- Compute: the plan, from values alone ---------------------------------------------------


def plan_removal(
    contract: Contract,
    snapshot: ProjectSnapshot,
    states: Mapping[str, SurfaceState],
    record: RecordFacts,
    working: WorkingFacts,
    *,
    purge: bool,
    local_only: bool,
    seeds_as_created: frozenset[str],
    filled_blocks_intact: frozenset[str],
) -> Plan:
    """What `remove` would do; with `local_only`, to this clone's machinery alone.
    `seeds_as_created` are the asset rows whose file is, byte for byte, what the plugin writes:
    a seed has no baseline, so only that proves a purge may delete it.
    `filled_blocks_intact` are the blocks holding per-project text that read, byte for byte, as
    Praxion fills them now: such a block has no baseline either. The record is archived when git
    holds all of it and deleted for good when `purge` says so; `.ai-work/` is deleted with it."""
    actions = [
        action
        for spec in contract.surfaces
        if spec.id in states
        and (not local_only or spec.scope is Scope.LOCAL)
        and (
            action := _row_action(
                spec, states[spec.id], snapshot, purge, seeds_as_created, filled_blocks_intact
            )
        )
    ]
    if not local_only:
        actions.extend(_directory_actions(record, working, purge))
    return Plan(tuple(actions), None, contract.version, contract.digest)


def _row_action(
    spec: SurfaceSpec,
    state: SurfaceState,
    snapshot: ProjectSnapshot,
    purge: bool,
    seeds_as_created: frozenset[str],
    filled_blocks_intact: frozenset[str],
) -> Action | None:
    if spec.scope is Scope.LOCAL:
        verb = _local_verb(spec, state, snapshot)
    else:
        verb = _verb_of(spec, state, purge, seeds_as_created, filled_blocks_intact)
    if verb is None:
        return None
    before = live_sha(spec, snapshot)
    return Action(
        order=REMOVE_ORDER.index(stage_of(spec)),
        surface_id=spec.id,
        verb=verb,
        path=surface_path(spec, snapshot),
        before_sha=before,
        # A keep leaves what is there: it is a line in the report, never a write.
        after_sha=before if verb is ActionVerb.KEEP else None,
        scope=spec.scope,
    )


def _verb_of(
    spec: SurfaceSpec,
    state: SurfaceState,
    purge: bool,
    seeds_as_created: frozenset[str],
    filled_blocks_intact: frozenset[str],
) -> ActionVerb | None:
    if spec.klass is Klass.MACHINERY and isinstance(spec.policy, WITHDRAWABLE_POLICIES):
        if spec.id in PRESENCE_ONLY_ROWS and isinstance(state, Ok):
            # Present is all the classifier can say of it; whether it is still Praxion's is ours.
            return ActionVerb.REMOVE if spec.id in filled_blocks_intact else ActionVerb.KEEP
        return _machinery_verb(state)
    if spec.klass is Klass.ASSET and purge:
        return _asset_verb(spec, state, seeds_as_created)
    return None  # a record goes whole, and a row another installer or a remote service owns is its owner's


def _local_verb(
    spec: SurfaceSpec, state: SurfaceState, snapshot: ProjectSnapshot
) -> ActionVerb | None:
    """This clone's machinery goes while it is still Praxion's; a hook it replaced comes back.
    A hook that is the user's, a piece already gone and a link into a sidecar are not taken: the
    links stay with the record they lead to."""
    if not isinstance(state, (Ok, Stale)) or isinstance(spec.policy, Link):
        return None
    is_replaced_hook = (
        isinstance(spec.policy, HookSlot)
        and snapshot.hooks.slots[spec.policy.name].pre_praxion_sibling
    )
    return ActionVerb.RESTORE if is_replaced_hook else ActionVerb.REMOVE


def _is_in_record(path: str) -> bool:
    """A file in the record directory goes or stays with the record, never on its own."""
    return path.startswith(f"{STATE_DIRECTORY}/")


def _machinery_verb(state: SurfaceState) -> ActionVerb | None:
    if isinstance(state, (Ok, Stale)):
        return ActionVerb.REMOVE
    return ActionVerb.KEEP if isinstance(state, Modified) else None


def _asset_verb(
    spec: SurfaceSpec, state: SurfaceState, seeds_as_created: frozenset[str]
) -> ActionVerb | None:
    """A purge takes an asset only while it is what Praxion created. A setting in a shared file
    is taken out of it; a whole file is deleted."""
    policy = spec.policy
    if not isinstance(policy, (Seed, JsonSetting, CreateIfAbsent)) or _is_in_record(policy.path):
        return None
    if isinstance(policy, Seed):
        return ActionVerb.PURGE if spec.id in seeds_as_created else None
    holds_praxions_text = isinstance(state, (Ok, Stale))
    if isinstance(policy, JsonSetting):
        return ActionVerb.REMOVE if holds_praxions_text else None
    if isinstance(policy, CreateIfAbsent):
        return ActionVerb.PURGE if holds_praxions_text else None
    return None


def _directory_actions(record: RecordFacts, working: WorkingFacts, purge: bool) -> list[Action]:
    """The two directories a removal deletes whole. The record is the last stage a removal
    reaches, so the stamp outlives the surfaces it vouches for until the end."""
    actions = []
    if isinstance(working, WorkingDirectory):
        actions.append(
            _directory_action(WORKING_SURFACE_ID, WORKING_DIRECTORY, ActionVerb.PURGE, Stage.FILES)
        )
    if isinstance(record, CommittedRecord):
        actions.append(
            _directory_action(
                RECORD_SURFACE_ID, STATE_DIRECTORY, ActionVerb.ARCHIVE, Stage.RECORD_SKELETON
            )
        )
    elif isinstance(record, UncommittedRecord) and purge:
        actions.append(
            _directory_action(
                RECORD_SURFACE_ID, STATE_DIRECTORY, ActionVerb.PURGE, Stage.RECORD_SKELETON
            )
        )
    return actions


def _directory_action(surface_id: str, path: str, verb: ActionVerb, stage: Stage) -> Action:
    return Action(REMOVE_ORDER.index(stage), surface_id, verb, path, None, None, Scope.COMMITTED)


# --- Use: carry the plan out, the record last ---------------------------------------------------


# What a removal deletes whole. Run in the plan's order, which ends with the record.
_DELETIONS = frozenset({ActionVerb.PURGE, ActionVerb.ARCHIVE})


def carry_out(
    plan: Plan, contract: Contract, root: Path, plugin_root: Path, expect: str | None
) -> None:
    """Edit and delete what `plan` says: the committed edits, this clone's machinery, then the
    whole deletions. `apply_committed` judges `expect` first and takes Praxion's part out of each
    file it edits; the record is the plan's last action, so a run that stops half way still finds
    the stamp."""
    written = len(
        apply_committed(plan, contract, root, template_reader(plugin_root), expect=expect)
    )
    written += _take_out_local(plan, contract, root, plugin_root, written)
    for action in plan.actions:
        if action.verb in _DELETIONS:
            written += _delete(action, root / action.path, written)


def _take_out_local(
    plan: Plan, contract: Contract, root: Path, plugin_root: Path, written: int
) -> int:
    """How many of this clone's pieces the plan took away; a failure says how many changes came
    before it."""
    local = [action for action in plan.changes if action.scope is Scope.LOCAL]
    if not local:
        return 0
    acted = {action.surface_id for action in local}
    rows = [spec for spec in contract.surfaces if spec.id in acted]
    try:
        remove_local(plan, rows, root, plugin_root)
        take_out_ignores(plan, rows, contract, root)
    except OSError as error:
        raise WriteFailed(local[0].path, error.strerror or str(error), written) from error
    return len(local)


def _delete(action: Action, path: Path, written: int) -> int:
    """1 for the deletion made, 0 for a path that is gone already (a second run finishing the
    job); a failure says how many changes came before it."""
    try:
        if action.surface_id in DIRECTORY_ROWS:
            shutil.rmtree(path)
        else:
            path.unlink()
    except FileNotFoundError:
        return 0
    except OSError as error:
        raise WriteFailed(action.path, error.strerror or str(error), written) from error
    return 1


# --- The verb: gather, compute, ask, use, say ---------------------------------------------------


def remove(args: argparse.Namespace, world: World) -> Outcome:
    snapshot, contract = world.snapshot, world.contract
    if not args.local_only:
        # Under `--local-only` the clone's hooks are all that is touched, so a checkout of the
        # plugin itself may take them out: the refusal points the person here.
        _refuse_plugin_source(snapshot, world)
    if snapshot.stamp is None:
        return _nothing_to_remove(world, f"Praxion is not set up in {snapshot.root.name}.")
    refuse_ahead(Command.REMOVE, snapshot.stamp, contract.version)
    status = status_report(world, committed_only=False)
    if status.answers is None:
        return _nothing_to_remove(world, f"Praxion recorded no setup in {snapshot.root.name}.")
    states = {row.surface.id: row.state for row in status.rows}
    record, working = _gather_directories(args, world)
    refuse_uncommitted_record(record, args.purge, world.command)
    refuse_unfinished_pipelines(working, args.purge, world.command)
    plan = plan_removal(
        contract,
        snapshot,
        states,
        record,
        working,
        purge=args.purge,
        local_only=args.local_only,
        seeds_as_created=_seeds_as_created(world, states) if args.purge else frozenset(),
        filled_blocks_intact=(
            frozenset()
            if args.local_only
            else _filled_blocks_intact(world, status.answers.placement, states)
        ),
    )
    refuse_dirty(Command.REMOVE, plan, snapshot, args.dry_run)
    report = _report(args, world, status.project, status.answers, status.recorded, plan)
    style = world.terminal.style(verbose=args.verbose)
    if args.dry_run:
        document = _with_record(plan_json(report, world.tool), args, record)
        return Outcome(render_plan(report, style), document, report.exit_status)
    if not plan.changes:
        return _nothing_to_remove(world, f"nothing of Praxion's is left in {snapshot.root.name}.")
    shown = _confirm(args, world, report, render_plan(report, style))
    carry_out(plan, contract, snapshot.root, world.plugin_root, args.expect)
    warnings = () if args.local_only else _leave_registry(world)
    return replace(_performed(args, world, report, record, shown), warnings=warnings)


def _gather_directories(args: argparse.Namespace, world: World) -> tuple[RecordFacts, WorkingFacts]:
    """What is in the two directories a removal deletes; `--local-only` touches neither."""
    if args.local_only:
        return NoRecord(), NoWorkingDirectory()
    root = world.snapshot.root
    return gather_record(root, _record_as_created(world)), gather_working_directory(root)


def _record_as_created(world: World) -> dict[str, bytes]:
    """The bytes Praxion writes into each record file now: a seed's or a managed header's
    installed template, and the stamp as it renders. The record row of a file that reads so is
    Praxion's own, so it needs no commit to survive the removal."""
    read = template_reader(world.plugin_root)
    created = {
        spec.policy.path: read(spec).encode("utf-8")
        for spec in world.contract.surfaces
        if isinstance(spec.policy, (Seed, ManagedHeader)) and _is_in_record(spec.policy.path)
    }
    if isinstance(world.snapshot.stamp, Stamp):
        created[STAMP_PATH] = render_stamp(world.snapshot.stamp)
    return created


def _leave_registry(world: World) -> tuple[str, ...]:
    """Take the project out of this machine's registry; the warning to print when that cannot be
    done. A registry that cannot be used must not fail a removal already carried out."""
    try:
        drop(registry_of(world.terminal), world.snapshot.root)
    except RegistryUnreadable as error:
        return (f"warning: {error.cause} This project was not taken out of it.",)
    return ()


def _refuse_plugin_source(snapshot: ProjectSnapshot, world: World) -> None:
    if snapshot.is_praxion_checkout:
        raise PlanRefused(
            "plugin-source",
            f"{snapshot.root} is Praxion's own checkout; its surfaces are the plugin source.",
            "Removing them would take the plugin apart.",
            f"{world.command} remove --local-only   (this clone's hooks only)",
        )


def _confirm(args: argparse.Namespace, world: World, report: PlanReport, listing: str) -> bool:
    """Ask for the person's `yes` unless `--yes` was given; whether the plan was shown to ask."""
    if args.yes:
        return False
    terminal = world.terminal
    if not terminal.can_ask:
        raise UsageProblem(
            "needs-confirmation",
            "remove needs confirmation and stdin is not a terminal.",
            f"{world.command} remove --yes",
            why="In non-interactive mode, pass --yes.",
        )
    terminal.stdout.write(listing + "\n")
    deleted = _what_a_purge_deletes(report) if args.purge else ""
    prompt = (
        f"This deletes {deleted}. Type '{CONFIRMATION}' to purge: "
        if deleted
        else f"Type '{CONFIRMATION}' to remove {_what_goes(args)} from {report.project.name}: "
    )
    if terminal.ask(prompt) != CONFIRMATION:
        raise PlanRefused(
            "not-confirmed",
            "not confirmed.",
            "Nothing was changed.",
            f"{world.command} remove   (when you are ready)",
        )
    return True


def _what_a_purge_deletes(report: PlanReport) -> str:
    """The files Praxion created that a purge deletes, and the directories it deletes whole: what
    is in those is the person's, and goes whatever it is."""
    purged = report.rows_of(ActionVerb.PURGE)
    directories = [row.surface.path for row in purged if row.surface.id in DIRECTORY_ROWS]
    files = len(purged) - len(directories)
    parts = [f"{files} file(s) Praxion created"] if files else []
    if directories:
        parts.append(f"everything in {', '.join(directories)}")
    return " and ".join(parts)


def _what_goes(args: argparse.Namespace) -> str:
    return "Praxion's hooks" if args.local_only else "Praxion"


def _seeds_as_created(world: World, states: Mapping[str, SurfaceState]) -> frozenset[str]:
    read = template_reader(world.plugin_root)
    return frozenset(
        spec.id
        for spec in world.contract.surfaces
        if spec.id in states
        and spec.klass is Klass.ASSET
        and isinstance(spec.policy, Seed)
        and _is_text_of(read, spec, world.snapshot)
    )


def _is_text_of(read: TemplateText, spec: SurfaceSpec, snapshot: ProjectSnapshot) -> bool:
    reading = snapshot.surfaces.get(spec.id)
    return isinstance(reading, Content) and reading.digest == text_digest(read(spec))


def _filled_blocks_intact(
    world: World, placement: Placement, states: Mapping[str, SurfaceState]
) -> frozenset[str]:
    """The blocks with per-project text that are present and read, as a digest, exactly as Praxion
    fills them for this project now (the fills are deterministic from its signals and answers)."""
    present = [
        spec
        for spec in world.contract.surfaces
        if spec.id in PRESENCE_ONLY_ROWS and isinstance(states.get(spec.id), Ok)
    ]
    if not present:
        return frozenset()
    read = _filled_template_text(world, placement)
    return frozenset(spec.id for spec in present if _is_block_as_filled(read, spec, world.snapshot))


def _filled_template_text(world: World, placement: Placement) -> TemplateText:
    snapshot = world.snapshot
    facts = read_template_facts(
        snapshot.root,
        world.contract.stacks,
        new_project=snapshot.signals is not None and snapshot.signals.new_project,
        sidecar_id=sidecar_id_for(snapshot.root, placement),
    )
    return filled_templates(world.plugin_root, facts)


def _is_block_as_filled(read: TemplateText, spec: SurfaceSpec, snapshot: ProjectSnapshot) -> bool:
    reading = snapshot.surfaces.get(spec.id)
    return (
        isinstance(reading, Content)
        and isinstance(spec.policy, ManagedBlock)
        and reading.digest == block_digest(read(spec), spec.policy.fence_id)
    )


# --- Say: the report and its two views ----------------------------------------------------------


def _report(
    args: argparse.Namespace,
    world: World,
    project: ProjectInfo,
    answers: Answers,
    recorded: str | None,
    plan: Plan,
) -> PlanReport:
    specs = {spec.id: spec for spec in world.contract.surfaces}
    rows = tuple(
        PlanRow(
            DIRECTORY_ROWS[action.surface_id]
            if action.surface_id in DIRECTORY_ROWS
            else surface_row(specs[action.surface_id], action.path),
            action.verb,
            settled=action.verb is ActionVerb.KEEP,
        )
        for action in plan.actions
    )
    return PlanReport(
        project,
        answers,
        recorded,
        world.contract.version,
        rows,
        0,
        f"sha256:{plan.digest}",
        "remove",
        _verb_line(args),
        False,
        (),
        (),
        args.dry_run,
        world.command,
    )


def _verb_line(args: argparse.Namespace) -> str:
    return (
        "remove --purge" if args.purge else "remove --local-only" if args.local_only else "remove"
    )


def _performed(
    args: argparse.Namespace,
    world: World,
    report: PlanReport,
    record: RecordFacts,
    already_shown: bool,
) -> Outcome:
    name = report.project.name
    done = (
        f"Done: Praxion's hooks are removed from {name}. Nothing was committed."
        if args.local_only
        else f"Done: Praxion is removed from {name}. Nothing was committed."
    )
    style = world.terminal.style(verbose=args.verbose)
    about_record = _about_record(record)
    blocks = (
        [[done, *about_record]]
        if already_shown
        else [*plan_listing(report, style), [done, *about_record]]
    )
    document = _with_record(plan_json(report, world.tool), args, record)
    document["outcome"] = outcome_of(EXIT_OK)
    document["next"] = []
    return Outcome(join_blocks(blocks), document, EXIT_OK)


def _about_record(record: RecordFacts) -> list[str]:
    """What the person is told of the record once it is gone: where to bring it back from, or
    which files git never held and are lost."""
    if isinstance(record, CommittedRecord):
        command = restore_command(record)
        return [] if command is None else [f"Bring the record back with: {command}"]
    if isinstance(record, UncommittedRecord):
        return [
            f"Deleted for good, git history did not hold {len(record.named)} file(s):",
            *(f"  {path}" for path in record.named),
        ]
    return []


def _with_record(
    document: dict[str, Any], args: argparse.Namespace, record: RecordFacts
) -> dict[str, Any]:
    """The JSON's `record` object: what became of `.ai-state/` and how to bring it back."""
    commit, restore = None, None
    if args.local_only:
        state = "kept-local-only"
    elif isinstance(record, CommittedRecord):
        state, commit, restore = "archived", record.commit, restore_command(record)
    elif isinstance(record, UncommittedRecord):
        state = "purged"
    else:
        state = "none"
    document["record"] = {"state": state, "commit": commit, "restore": restore}
    return document


def _nothing_to_remove(world: World, reason: str) -> Outcome:
    text = f"Nothing to remove: {reason}\n"
    document = envelope(world.tool, "remove", EXIT_OK, [])
    return Outcome(text, document, EXIT_OK)
