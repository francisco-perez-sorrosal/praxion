"""`praxion-project remove` for the committed surfaces: take back what Praxion added to the project
and keep what is the user's.

The plan is a pure function of values read once (`plan_removal`): every committed machinery row
the recorded answers select, judged under the baseline rule, becomes an action.

- a block, lines, entries, setting or whole file still holding what Praxion wrote (`ok`, or `stale`
  because the user never touched an older version) is removed, and nothing else in its file;
- one the user edited is kept where it is and listed, so the edit is never lost;
- an asset (a project document or baseline Praxion created) is kept; with `--purge` each one
  still exactly as Praxion created it is deleted and a changed one stays;
- the record, `.ai-state/`, goes as a whole, stamp included, and only when git holds every byte of
  it: a file git does not hold is never deleted here, so the record is kept and said so.

It is a reviewable change and never a commit: nothing is staged, and a file the removal would
change that holds uncommitted edits refuses the run (`dirty-files`) before anything is written.
The record goes last, so a run that stops half way still finds the stamp and a second `remove`
finishes the job.

Still to come, each in its own place: this clone's hooks, git settings and links (`--local-only`),
the restore command and the guards for an uncommitted record and an unfinished pipeline, the
registry, and the leftovers a removal lists.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import argparse
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from _exit_contract import EXIT_OK
from _git_runner import GitUnavailableError, run_git
from _project_answers import Answers
from _project_apply import TemplateText, WriteFailed, apply_committed, template_reader
from _project_args import UsageProblem
from _project_contract import Contract
from _project_plan import (
    APPLY_ORDER,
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
from _project_render import ProjectInfo, SurfaceRow, envelope, join_blocks, outcome_of
from _project_render_plan import PlanReport, PlanRow, plan_json, plan_listing, render_plan
from _project_report import surface_row
from _project_snapshot import (
    STATE_DIRECTORY,
    Content,
    GitFailed,
    ProjectSnapshot,
    parse_porcelain_z,
    text_digest,
)
from _project_surface import (
    Capability,
    CreateIfAbsent,
    JsonSetting,
    Klass,
    Modified,
    Ok,
    Scope,
    Seed,
    Stale,
    SurfaceSpec,
    SurfaceState,
)
from _project_verbs import NotYetAvailable, Outcome, World, status_report

RECORD_SURFACE_ID = "record"
RECORD_ROW = SurfaceRow(
    RECORD_SURFACE_ID, STATE_DIRECTORY, "", Capability.CORE, Scope.COMMITTED, Klass.RECORD
)
CONFIRMATION = "yes"
SHOWN_UNCOMMITTED = 3  # how many uncommitted record files the warning names

# --- What git says of the record: the one fact removal gathers beyond the snapshot -------------


@dataclass(frozen=True)
class NoRecord:
    """No record directory of the project's own here: absent, or a link into a sidecar."""


@dataclass(frozen=True)
class CommittedRecord:
    """Every file in the record directory is held, unchanged, by git history."""


@dataclass(frozen=True)
class UncommittedRecord:
    """Files in the record directory that git history does not hold, or holds differently:
    modified, untracked or ignored."""

    paths: tuple[str, ...]


RecordFacts = Union[NoRecord, CommittedRecord, UncommittedRecord]  # noqa: UP007 -- 3.9 floor


def gather_record(root: Path) -> RecordFacts:
    record = root / STATE_DIRECTORY
    if record.is_symlink() or not record.is_dir():
        return NoRecord()
    try:
        done = run_git(
            root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored",
            "--", STATE_DIRECTORY,
        )  # fmt: skip
    except GitUnavailableError as error:
        raise GitFailed(str(error)) from error
    if done.returncode != 0:
        raise GitFailed(f"git status failed in {root}: {done.stderr.strip()}")
    paths = parse_porcelain_z(done.stdout)
    return UncommittedRecord(tuple(sorted(paths))) if paths else CommittedRecord()


# --- Compute: the plan, from values alone ---------------------------------------------------


def plan_removal(
    contract: Contract,
    snapshot: ProjectSnapshot,
    states: Mapping[str, SurfaceState],
    record: RecordFacts,
    *,
    purge: bool,
    seeds_as_created: frozenset[str],
) -> Plan:
    """What `remove` would do. `seeds_as_created` are the asset rows whose file is, byte for byte,
    what the plugin writes: a seed has no baseline, so only that proves a purge may delete it."""
    actions = [
        action
        for spec in contract.surfaces
        if spec.id in states
        and (action := _row_action(spec, states[spec.id], snapshot, purge, seeds_as_created))
    ]
    if isinstance(record, CommittedRecord):
        actions.append(_record_action())
    return Plan(tuple(actions), None, contract.version, contract.digest)


def _row_action(
    spec: SurfaceSpec,
    state: SurfaceState,
    snapshot: ProjectSnapshot,
    purge: bool,
    seeds_as_created: frozenset[str],
) -> Action | None:
    if spec.scope is not Scope.COMMITTED:
        return None
    verb = _verb_of(spec, state, purge, seeds_as_created)
    if verb is None:
        return None
    before = live_sha(spec, snapshot)
    return Action(
        order=APPLY_ORDER.index(stage_of(spec)),
        surface_id=spec.id,
        verb=verb,
        path=surface_path(spec, snapshot),
        before_sha=before,
        # A keep leaves what is there: it is a line in the report, never a write.
        after_sha=before if verb is ActionVerb.KEEP else None,
        scope=spec.scope,
    )


def _verb_of(
    spec: SurfaceSpec, state: SurfaceState, purge: bool, seeds_as_created: frozenset[str]
) -> ActionVerb | None:
    if spec.klass is Klass.MACHINERY and isinstance(spec.policy, WITHDRAWABLE_POLICIES):
        return _machinery_verb(state)
    if spec.klass is Klass.ASSET and purge:
        return _asset_verb(spec, state, seeds_as_created)
    return None  # a record goes whole, and a row another installer or a remote service owns is its owner's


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


def _record_action() -> Action:
    # Stage of the record skeleton: the last stage a removal reaches, so the stamp outlives the
    # surfaces it vouches for until the end.
    return Action(
        APPLY_ORDER.index(Stage.RECORD_SKELETON),
        RECORD_SURFACE_ID,
        ActionVerb.ARCHIVE,
        STATE_DIRECTORY,
        None,
        None,
        Scope.COMMITTED,
    )


# --- Use: carry the plan out, the record last ---------------------------------------------------


# Whole-file deletions in the order they happen: files, then the record directory.
_DELETERS: Mapping[ActionVerb, Callable[[Path], object]] = {
    ActionVerb.PURGE: Path.unlink,
    ActionVerb.ARCHIVE: shutil.rmtree,
}


def carry_out(
    plan: Plan, contract: Contract, root: Path, plugin_root: Path, expect: str | None
) -> None:
    """Edit and delete what `plan` says, files before the record. `apply_committed` judges
    `expect` first and takes Praxion's part out of each file it edits; the whole-file deletions
    follow, then the record."""
    written = len(
        apply_committed(plan, contract, root, template_reader(plugin_root), expect=expect)
    )
    for verb, delete in _DELETERS.items():
        for action in plan.actions:
            if action.verb is verb:
                written += _delete(action, root / action.path, delete, written)


def _delete(action: Action, path: Path, delete: Callable[[Path], object], written: int) -> int:
    """1 for the deletion made, 0 for a path that is gone already (a second run finishing the
    job); a failure says how many changes came before it."""
    try:
        delete(path)
    except FileNotFoundError:
        return 0
    except OSError as error:
        raise WriteFailed(action.path, error.strerror or str(error), written) from error
    return 1


# --- The verb: gather, compute, ask, use, say ---------------------------------------------------


def remove(args: argparse.Namespace, world: World) -> Outcome:
    if args.local_only:
        raise NotYetAvailable("--local-only of praxion-project remove")
    snapshot, contract = world.snapshot, world.contract
    _refuse_plugin_source(snapshot, world)
    if snapshot.stamp is None:
        return _nothing_to_remove(world, f"Praxion is not set up in {snapshot.root.name}.")
    refuse_ahead(Command.REMOVE, snapshot.stamp, contract.version)
    status = status_report(world, committed_only=True)
    if status.answers is None:
        return _nothing_to_remove(world, f"Praxion recorded no setup in {snapshot.root.name}.")
    states = {row.surface.id: row.state for row in status.rows}
    record = gather_record(snapshot.root)
    plan = plan_removal(
        contract,
        snapshot,
        states,
        record,
        purge=args.purge,
        seeds_as_created=_seeds_as_created(world, states) if args.purge else frozenset(),
    )
    refuse_dirty(Command.REMOVE, plan, snapshot, args.dry_run)
    report = _report(args, world, status.project, status.answers, status.recorded, plan)
    style = world.terminal.style(verbose=args.verbose)
    if args.dry_run:
        return Outcome(
            render_plan(report, style), plan_json(report, world.tool), report.exit_status
        )
    if not plan.changes:
        return _nothing_to_remove(world, f"nothing of Praxion's is left in {snapshot.root.name}.")
    shown = _confirm(args, world, report, render_plan(report, style))
    carry_out(plan, contract, snapshot.root, world.plugin_root, args.expect)
    return _performed(args, world, report, record, plan, shown)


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
    deleted = len(report.rows_of(ActionVerb.PURGE))
    prompt = (
        f"This deletes {deleted} item(s) git history does not hold. Type '{CONFIRMATION}' to purge: "
        if deleted
        else f"Type '{CONFIRMATION}' to remove Praxion from {report.project.name}: "
    )
    if terminal.ask(prompt) != CONFIRMATION:
        raise PlanRefused(
            "not-confirmed",
            "not confirmed.",
            "Nothing was changed.",
            f"{world.command} remove   (when you are ready)",
        )
    return True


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
            RECORD_ROW
            if action.surface_id == RECORD_SURFACE_ID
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
        "remove --purge" if args.purge else "remove",
        False,
        (),
        (),
        args.dry_run,
        world.command,
    )


def _performed(
    args: argparse.Namespace,
    world: World,
    report: PlanReport,
    record: RecordFacts,
    plan: Plan,
    already_shown: bool,
) -> Outcome:
    name = report.project.name
    done = (
        f"Done: Praxion is removed from {name}. Nothing was committed."
        if not isinstance(record, UncommittedRecord)
        else f"Done: Praxion's files are removed from {name}; its record stays. "
        "Nothing was committed."
    )
    style = world.terminal.style(verbose=args.verbose)
    blocks = [[done]] if already_shown else [*plan_listing(report, style), [done]]
    document = plan_json(report, world.tool)
    document["outcome"] = outcome_of(EXIT_OK)
    document["next"] = []
    return Outcome(join_blocks(blocks), document, EXIT_OK, _record_warnings(record))


def _record_warnings(record: RecordFacts) -> tuple[str, ...]:
    if not isinstance(record, UncommittedRecord):
        return ()
    named = ", ".join(record.paths[:SHOWN_UNCOMMITTED])
    more = len(record.paths) - SHOWN_UNCOMMITTED
    tail = f" and {more} more" if more > 0 else ""
    return (f"warning: {STATE_DIRECTORY}/ was kept: git does not hold all of it ({named}{tail}).",)


def _nothing_to_remove(world: World, reason: str) -> Outcome:
    text = f"Nothing to remove: {reason}\n"
    document = envelope(world.tool, "remove", EXIT_OK, [])
    return Outcome(text, document, EXIT_OK)
