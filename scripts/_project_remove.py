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
is committed to the sidecar repository first, and a commit that fails stops the run.
`--local-only` takes only those, so it never
touches a committed file or the stamp: it is what the machine uninstall runs for each project.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import argparse
import re
import shlex
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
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
from _project_remove_external import planned_uninstalls, run_uninstalls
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
    Remote,
    Scope,
    Seed,
    Stale,
    SurfaceSpec,
    SurfaceState,
)
from _project_verbs import Outcome, World, registry_of, status_report
from _sidecar_cli import sidecar_root

# The advisory locks `finalize_tech_debt_ledger.py` and `finalize_adrs.py` create, empty and
# git-ignored, on the first commit of a project whose hooks run them. If either script moves its
# lock, move its path here with it.
FINALIZE_LOCK_PATHS = (
    f"{STATE_DIRECTORY}/.tech_debt_ledger_finalize.lock",
    f"{STATE_DIRECTORY}/decisions/drafts/.finalize.lock",
)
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


# --- What a removal leaves for the person: gathered before the run, listed after it ------------

WORKTREES_PATH = Path(".claude") / "worktrees"
RECIPES_PATH = Path(".praxion") / "recipes.json"
MANIFEST_PATH = Path(".github") / "labels.yml"
# The `baseline:` block of the labels manifest, the names Praxion's template gave, one flow mapping
# per line; the `additional:` block after it is the project's own and is not read.
_BASELINE_KEY = "baseline:"
_LABEL_ENTRY = re.compile(r'\{\s*name:\s*(?:"([^"]+)"|([^,}\s]+))')
_NO_LABELS_LISTED = "GitHub labels on origin — the manifest names none"


@dataclass(frozen=True)
class LeftoverFacts:
    """What a removal could leave, gathered once. `labels` is `None` for a project with no GitHub
    labels to name, and otherwise the baseline names (empty when the manifest cannot be read)."""

    worktrees: tuple[Path, ...]
    recipes: Path | None
    labels: tuple[str, ...] | None
    sidecar: Path | None


def plan_leftovers(facts: LeftoverFacts) -> tuple[Leftover, ...]:
    """Each leftover with the command that deletes it, from `facts` alone."""
    leftovers = [
        Leftover(f"pipeline worktree {path}", (f"git worktree remove {shlex.quote(str(path))}",))
        for path in facts.worktrees
    ]
    if facts.recipes is not None:
        leftovers.append(_recipes_leftover(facts.recipes))
    if facts.labels is not None:
        leftovers.append(_labels_leftover(facts.labels))
    if facts.sidecar is not None:
        leftovers.append(_sidecar_leftover(facts.sidecar))
    return tuple(leftovers)


def _recipes_leftover(path: Path) -> Leftover:
    return Leftover(f"launcher recipes {path}", (f"rm {shlex.quote(str(path))}",))


def _labels_leftover(names: tuple[str, ...]) -> Leftover:
    if not names:
        return Leftover(_NO_LABELS_LISTED, ("gh label list",))
    deletions = tuple(f"gh label delete {shlex.quote(name)} --yes" for name in names)
    return Leftover("GitHub labels on origin", deletions)


def _sidecar_leftover(path: Path) -> Leftover:
    return Leftover(f"sidecar repository {path}", (f"rm -rf {shlex.quote(str(path))}",))


def baseline_label_names(manifest: str) -> tuple[str, ...]:
    """The names of the labels in a manifest's `baseline:` block, in file order."""
    names: list[str] = []
    in_baseline = False
    for line in manifest.splitlines():
        if line and not line[0].isspace() and not line.startswith("#"):
            in_baseline = line.rstrip() == _BASELINE_KEY
        entry = _LABEL_ENTRY.search(line) if in_baseline else None
        if entry is not None:
            names.append(entry.group(1) or entry.group(2))
    return tuple(names)


# --- Use: carry the plan out, the record last ---------------------------------------------------


# What a removal deletes whole. Run in the plan's order, which ends with the record.
_DELETIONS = frozenset({ActionVerb.PURGE, ActionVerb.ARCHIVE})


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
    leftovers = _leftovers(world, status.answers, local_only=args.local_only)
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


def _leftovers(world: World, answers: Answers, *, local_only: bool) -> tuple[Leftover, ...]:
    """What the removal leaves, read before it is carried out: the labels manifest is one of the
    files it may delete. `--local-only` leaves the project's own files alone and lists nothing."""
    if local_only:
        return ()
    root = world.snapshot.root
    return plan_leftovers(
        LeftoverFacts(
            worktrees=_pipeline_worktrees(root),
            recipes=_present_file(root / RECIPES_PATH),
            labels=_label_names(world, answers),
            sidecar=_sidecar_repository(root, answers.placement),
        )
    )


def _pipeline_worktrees(root: Path) -> tuple[Path, ...]:
    directory = root / WORKTREES_PATH
    if not directory.is_dir():
        return ()
    return tuple(sorted(path for path in directory.iterdir() if path.is_dir()))


def _present_file(path: Path) -> Path | None:
    return path if path.is_file() else None


def _label_names(world: World, answers: Answers) -> tuple[str, ...] | None:
    """The baseline labels, when the project's contract puts GitHub labels in its scope."""
    selected = world.contract.select(answers, world.snapshot.profile)
    if not any(isinstance(spec.policy, Remote) for spec in selected):
        return None
    try:
        manifest = (world.snapshot.root / MANIFEST_PATH).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ()  # no names: the leftover falls back to listing them on GitHub
    return baseline_label_names(manifest)


def _sidecar_repository(root: Path, placement: Placement) -> Path | None:
    project_id = sidecar_id_for(root, placement)
    return None if project_id is None else sidecar_root() / project_id


def _gather_directories(args: argparse.Namespace, world: World) -> tuple[RecordFacts, WorkingFacts]:
    """What is in the two directories a removal deletes; `--local-only` touches neither."""
    if args.local_only:
        return NoRecord(), NoWorkingDirectory()
    root = world.snapshot.root
    return gather_record(root, _record_as_created(world)), gather_working_directory(root)


def _praxions_own_in_mount(world: World) -> dict[str, bytes | None]:
    """What Praxion itself leaves uncommitted in the sidecar's state mount: its record files as
    created, and each baseline file it keeps (a shadowed file holds one under its bare name)."""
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
        if isinstance(spec.policy, (Seed, ManagedHeader)) and _is_in_record(spec.policy.path)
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
    record: RecordFacts,
) -> PlanReport:
    specs = {spec.id: spec for spec in world.contract.surfaces}
    rows = tuple(
        PlanRow(
            DIRECTORY_ROWS[action.surface_id]
            if action.surface_id in DIRECTORY_ROWS
            else surface_row(specs[action.surface_id], action.path),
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
