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

A row another installer owns that names an uninstaller (the Codex and Cursor rows) is taken out
by running that command in the project root (`_project_remove_external`), before anything else is
written: a failed one stops the run naming the row with the project as it was, and a second
`remove` runs it again. Those rows are committed, so `--local-only` runs none of them.

What a removal leaves for the person (`plan_leftovers`) is listed after the run, each with the
command that deletes it: the pipeline worktrees, the project's launcher recipes, the GitHub labels
its baseline names, and under sidecar placement the sidecar repository. Praxion runs none of them.

It is a reviewable change and never a commit: nothing is staged, and a file the removal would
change that holds uncommitted edits refuses the run (`dirty-files`) before anything is written.
The record goes last, so a run that stops half way still finds the stamp and a second `remove`
finishes the job.

This clone's own machinery goes with them: the hooks (a hook Praxion replaced is put back from its
`.pre-praxion` copy, byte for byte, and one chained under another manager is unchained), the commit
gate, the shim and the merge driver, and under sidecar placement the shadow links, the state
mount and the entries Praxion added to `.git/info/exclude`: what the person changed in the mount
is committed to the sidecar repository first, and a commit that fails stops the run. A file
Praxion seeded in the mount that holds uncommitted edits refuses the run before anything is
written (`mount-uncommitted`), naming each and the sidecar's own commit command.
`--local-only` takes only those, so it never
touches a committed file or the stamp: it is what the machine uninstall runs for each project.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import argparse
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from _contract_fills import filled_templates, read_template_facts
from _exit_contract import EXIT_OK
from _project_answers import Answers
from _project_apply import (
    TemplateText,
    WriteFailed,
    apply_committed,
    refuse_unapproved,
    template_reader,
)
from _project_apply_local import remove_local
from _project_args import UsageProblem
from _project_contract import Contract
from _project_plan import (
    Action,
    ActionVerb,
    Command,
    Plan,
    PlanRefused,
    refuse_ahead,
    refuse_dirty,
)
from _project_registry import RegistryUnreadable, drop
from _project_remove_external import planned_uninstalls, run_uninstalls
from _project_remove_leftovers import (
    LeftoverFacts,  # noqa: F401 -- re-exported: importers read it here
    baseline_label_names,  # noqa: F401 -- re-exported: importers read it here
    gather_leftovers,
    plan_leftovers,  # noqa: F401 -- re-exported: importers read it here
)
from _project_remove_plan import (
    DIRECTORY_ROWS,
    IGNORED_PREFIX,
    RECORD_SURFACE_ID,
    ignored_row,
    is_in_record,
    plan_removal,
)
from _project_remove_record import (
    CommittedRecord,
    NoRecord,
    NoWorkingDirectory,
    RecordFacts,
    UncommittedRecord,
    WorkingFacts,
    gather_record,
    gather_working_directory,
    ignored_own_of,
    refuse_uncommitted_record,
    refuse_unfinished_pipelines,
    restore_command,
)
from _project_render import (
    ExternalRow,
    Leftover,
    ProjectInfo,
    SurfaceRow,
    envelope,
    join_blocks,
    leftover_json,
    leftover_lines,
    outcome_of,
)
from _project_render_plan import PlanReport, PlanRow, plan_json, plan_listing, render_plan
from _project_renders import PRESENCE_ONLY_ROWS
from _project_report import surface_row
from _project_sidecar import (
    MOUNT_DIRECTORY,
    keep_mount_changes,
    refuse_unkept_seeds,
    sidecar_id_for,
    take_out_ignores,
    take_out_links,
    takes_checkout_from_sidecar,
)
from _project_snapshot import (
    STATE_DIRECTORY,
    Content,
    ProjectSnapshot,
    block_digest,
    text_digest,
)
from _project_stamp import STAMP_PATH, Stamp, render_stamp
from _project_surface import (
    EnsureLines,
    Klass,
    ManagedBlock,
    ManagedHeader,
    Ok,
    Placement,
    Scope,
    Seed,
    SurfaceSpec,
    SurfaceState,
)
from _project_verbs import Outcome, World, registry_of, status_report

# The advisory locks `finalize_tech_debt_ledger.py` and `finalize_adrs.py` create, empty and
# git-ignored, on the first commit of a project whose hooks run them. If either script moves its
# lock, move its path here with it.
FINALIZE_LOCK_PATHS = (
    f"{STATE_DIRECTORY}/.tech_debt_ledger_finalize.lock",
    f"{STATE_DIRECTORY}/decisions/drafts/.finalize.lock",
)
IGNORE_FILE = ".gitignore"
CONFIRMATION = "yes"

# --- Use: carry the plan out, the record last ---------------------------------------------------


# What a removal deletes whole. Run in the plan's order, which ends with the record.
_DELETIONS = frozenset({ActionVerb.PURGE, ActionVerb.ARCHIVE, ActionVerb.DISCARD})


def carry_out(
    plan: Plan,
    contract: Contract,
    root: Path,
    plugin_root: Path,
    expect: str | None,
    environ: Mapping[str, str] | None = None,
    praxions_own_in_mount: Mapping[str, bytes | None] | None = None,
    uninstalls: Sequence[ExternalRow] = (),
) -> None:
    """Edit and delete what `plan` says: the uninstallers of the rows another installer owns,
    the committed edits, this clone's machinery, then the whole deletions. `expect` is judged
    before the first of them runs, so an uninstaller that fails leaves the project as it was;
    `apply_committed` takes Praxion's part out of each file it edits; the record is the plan's
    last action, so a run that stops half way still finds the stamp."""
    refuse_unapproved(plan, expect)
    run_uninstalls(uninstalls, root, plugin_root, environ)
    written = len(
        apply_committed(plan, contract, root, template_reader(plugin_root), expect=expect)
    )
    written += _take_out_local(
        plan, contract, root, plugin_root, written, environ, praxions_own_in_mount or {}
    )
    for action in plan.actions:
        if action.verb in _DELETIONS:
            written += _delete(action, root / action.path, written)


def _take_out_local(
    plan: Plan,
    contract: Contract,
    root: Path,
    plugin_root: Path,
    written: int,
    environ: Mapping[str, str] | None,
    praxions_own_in_mount: Mapping[str, bytes | None],
) -> int:
    """How many of this clone's pieces the plan took away; a failure says how many changes came
    before it. The state mount goes last, and only once the sidecar repository holds what it
    held: Praxion's part is out of its files by now, so what is left to commit is the person's."""
    local = [action for action in plan.changes if action.scope is Scope.LOCAL]
    if not local:
        return 0
    acted = {action.surface_id for action in local}
    rows = [spec for spec in contract.surfaces if spec.id in acted]
    try:
        remove_local(plan, rows, root, plugin_root)
        _keep_mount_changes(plan, root, plugin_root, environ, praxions_own_in_mount)
        take_out_links(plan, root)
        take_out_ignores(plan, rows, contract, root)
    except OSError as error:
        raise WriteFailed(local[0].path, error.strerror or str(error), written) from error
    return len(local)


def _keep_mount_changes(
    plan: Plan,
    root: Path,
    plugin_root: Path,
    environ: Mapping[str, str] | None,
    praxions_own: Mapping[str, bytes | None],
) -> None:
    if takes_checkout_from_sidecar(plan) and (root / MOUNT_DIRECTORY / ".git").exists():
        keep_mount_changes(root, plugin_root, environ, praxions_own)


def _refuse_unkept_seeds(plan: Plan, world: World) -> None:
    root = world.snapshot.root
    if takes_checkout_from_sidecar(plan) and (root / MOUNT_DIRECTORY / ".git").exists():
        refuse_unkept_seeds(root, _praxions_own_in_mount(world), world.command)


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
    plan = _plan(args, world, states, status.answers.placement, record, working)
    refuse_dirty(Command.REMOVE, plan, snapshot, args.dry_run)
    _refuse_unkept_seeds(plan, world)
    uninstalls = planned_uninstalls(contract, status.answers, snapshot, local_only=args.local_only)
    report = replace(
        _report(args, world, status.project, status.answers, status.recorded, plan, record),
        uninstalls=uninstalls,
    )
    style = world.terminal.style(verbose=args.verbose)
    if args.dry_run:
        document = _with_record(plan_json(report, world.tool), args, record)
        return Outcome(render_plan(report, style), document, report.exit_status)
    if not plan.changes and not uninstalls:
        return _nothing_to_remove(world, f"nothing of Praxion's is left in {snapshot.root.name}.")
    shown = _confirm(args, world, report, render_plan(report, style))
    leftovers = gather_leftovers(world, status.answers, local_only=args.local_only)
    carry_out(
        plan,
        contract,
        snapshot.root,
        world.plugin_root,
        args.expect,
        world.terminal.environ,
        _praxions_own_in_mount(world),
        uninstalls,
    )
    warnings = () if args.local_only else _leave_registry(world)
    performed = _performed(args, world, report, record, shown, leftovers)
    return replace(performed, warnings=warnings)


def _plan(
    args: argparse.Namespace,
    world: World,
    states: Mapping[str, SurfaceState],
    placement: Placement,
    record: RecordFacts,
    working: WorkingFacts,
) -> Plan:
    """What the flags say to remove, from the facts gathered: each of `--purge` and `--local-only`
    changes which rows are judged and which of them need a read of their file."""
    return plan_removal(
        world.contract,
        world.snapshot,
        states,
        record,
        working,
        purge=args.purge,
        local_only=args.local_only,
        seeds_as_created=_seeds_as_created(world, states) if args.purge else frozenset(),
        filled_blocks_intact=(
            frozenset() if args.local_only else _filled_blocks_intact(world, placement, states)
        ),
    )


def _gather_directories(args: argparse.Namespace, world: World) -> tuple[RecordFacts, WorkingFacts]:
    """What is in the two directories a removal deletes; `--local-only` touches neither."""
    if args.local_only:
        return NoRecord(), NoWorkingDirectory()
    root = world.snapshot.root
    return (
        gather_record(root, _record_as_created(world), _contract_ignore_lines(world)),
        gather_working_directory(root),
    )


def _contract_ignore_lines(world: World) -> tuple[str, ...]:
    """Every line of the contract's rows on the project's ignore file: what the contract itself
    asks git to ignore, which is Praxion's to delete with the working copy."""
    return tuple(
        line
        for spec in world.contract.surfaces
        if isinstance(spec.policy, EnsureLines) and spec.policy.path == IGNORE_FILE
        for line in spec.policy.lines
    )


def _praxions_own_in_mount(world: World) -> dict[str, bytes | None]:
    """What Praxion itself seeds in the sidecar's state mount: its record files as created, and
    each baseline file it keeps (a shadowed file holds one under its bare name), whatever it
    holds. A file reading as created needs no commit; a kept baseline with changes does."""
    own: dict[str, bytes | None] = dict(_record_as_created(world))
    for spec in world.contract.surfaces:
        path = getattr(spec.policy, "path", None)
        if spec.klass is Klass.ASSET and path is not None:
            own[Path(path).name] = None
    return own


def _record_as_created(world: World) -> dict[str, bytes]:
    """The bytes Praxion writes into each record file now: a seed's or a managed header's
    installed template, the stamp as it renders, and the empty lock a finalize script leaves. The
    record row of a file that reads so is Praxion's own, so it needs no commit to survive the
    removal."""
    read = template_reader(world.plugin_root)
    created = {
        spec.policy.path: read(spec).encode("utf-8")
        for spec in world.contract.surfaces
        if isinstance(spec.policy, (Seed, ManagedHeader)) and is_in_record(spec.policy.path)
    }
    if isinstance(world.snapshot.stamp, Stamp):
        created[STAMP_PATH] = render_stamp(world.snapshot.stamp)
    created.update(dict.fromkeys(FINALIZE_LOCK_PATHS, b""))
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
    terminal.stderr.write(listing + "\n")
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
    record: RecordFacts,
) -> PlanReport:
    specs = {spec.id: spec for spec in world.contract.surfaces}
    rows = tuple(
        PlanRow(
            _row_of(action, specs),
            action.verb,
            settled=action.verb is ActionVerb.KEEP,
            in_git=not _deleted_unheld(action, record),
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


def _row_of(action: Action, specs: Mapping[str, SurfaceSpec]) -> SurfaceRow:
    if action.surface_id in DIRECTORY_ROWS:
        return DIRECTORY_ROWS[action.surface_id]
    if action.surface_id.startswith(IGNORED_PREFIX):
        return ignored_row(action)
    return surface_row(specs[action.surface_id], action.path)


def _verb_line(args: argparse.Namespace) -> str:
    return (
        "remove --purge" if args.purge else "remove --local-only" if args.local_only else "remove"
    )


def _deleted_unheld(action: Action, record: RecordFacts) -> bool:
    """A record that no commit holds is deleted, not archived: git cannot bring it back."""
    return (
        action.surface_id == RECORD_SURFACE_ID
        and isinstance(record, CommittedRecord)
        and record.commit is None
    )


def _performed(
    args: argparse.Namespace,
    world: World,
    report: PlanReport,
    record: RecordFacts,
    already_shown: bool,
    leftovers: tuple[Leftover, ...],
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
    blocks.append(leftover_lines(leftovers))
    document = _with_record(plan_json(report, world.tool), args, record)
    document["outcome"] = outcome_of(EXIT_OK)
    document["next"] = []
    if leftovers:
        document["leftovers"] = leftover_json(leftovers)
    return Outcome(join_blocks(blocks), document, EXIT_OK)


def _about_record(record: RecordFacts) -> list[str]:
    """What the person is told of the record once it is gone: where to bring it back from, or
    which files git never held and are lost, and the ignored files of Praxion's own it deleted."""
    lines: list[str] = []
    if isinstance(record, CommittedRecord):
        command = restore_command(record)
        lines = [] if command is None else [f"Bring the record back with: {command}"]
    elif isinstance(record, UncommittedRecord):
        lines = [
            f"Deleted for good, git history did not hold {len(record.named)} file(s):",
            *(f"  {path}" for path in record.named),
        ]
    ignored = ignored_own_of(record)
    if ignored:
        lines += [
            f"Deleted with it, ignored by git and held by no commit ({len(ignored)}):",
            *(f"  {path}" for path in ignored),
        ]
    return lines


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
