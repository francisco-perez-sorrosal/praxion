"""The command line of `praxion-project`: its arguments, its exit contract and the verbs `status`,
`plan`, `apply` and `upgrade`.

Each verb is gather -> compute -> render. The edge reads the world once (the contract's
templates, the repository as a `ProjectSnapshot`, a handful of git facts); the core classifies
and plans from those values alone (`_project_classify`, `_project_plan`); the views turn the
result into text or one JSON object (`_project_render`, `_project_render_plan`). `apply` is `plan`
followed by the one use stage: the committed files, then this clone's machinery. `upgrade` is
`apply` for a project already set up, under the answers it recorded. Every stop leaves through one
`except` that maps the error's exit status, so no verb invents its own code.

Not available yet, and said so rather than ignored: the verbs `init`, `remove` and `list`, and
the options `--all`, `--diff`, `--restore-record`, `--shadow`, `--share` and `--brief`.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

from _contract_version import CONTRACT_VERSION
from _exit_contract import (
    EXIT_ACTIONABLE,
    EXIT_OK,
    ContractError,
    EnvironmentProblem,
    Refused,
)
from _project_answers import (
    AnswerFlags,
    Answers,
    NotSetUp,
)
from _project_apply import WriteFailed, apply_committed, template_reader
from _project_apply_local import apply_local
from _project_args import (
    ANSWER_FLAGS,
    SURFACE_FLAGS,
    VERBS,
    UsageProblem,
    parse_arguments,
)
from _project_contract import Contract, load_contract
from _project_detect import (
    PLUGIN_CACHE,
    clone_pieces,
    describe_project,
    hooks_warnings,
)
from _project_messages import HELP, Problem, error_json, render_refusal, version_line
from _project_plan import (
    STAMP_SURFACE_ID,
    Action,
    ActionVerb,
    Command,
    Plan,
    PlanOptions,
    build,
    status,
    surface_path,
)
from _project_render import (
    SEPARATOR,
    AnswersSource,
    StatusReport,
    StatusRow,
    Style,
    SurfaceRow,
    ToolInfo,
    capability_values,
    join_blocks,
    outcome_of,
    plural,
    render_status,
    status_json,
    terminal_columns,
    use_color,
)
from _project_render_plan import (
    CAPABILITY_SUMMARIES,
    NewCapability,
    PlanReport,
    PlanRow,
    plan_json,
    plan_listing,
    render_plan,
)
from _project_renders import build_renders
from _project_snapshot import (
    ProjectSnapshot,
    gather,
)
from _project_stamp import (
    NOT_RECORDED,
    STAMP_PATH,
    Ahead,
    FirstOnboarding,
    LegacyStamp,
    Profile,
    Stamp,
)
from _project_surface import (
    Capability,
    Decision,
    EnsureLines,
    GitConfig,
    JsonEntries,
    Klass,
    ManagedBlock,
    Mode,
    Modified,
    Ok,
    Placement,
    Policy,
    Scope,
    SurfaceSpec,
    SurfaceState,
    _version_key,
)

DEFAULT_VERB = "status"  # the verb named in the JSON of a run that never got as far as one
PLUGIN_MANIFEST = ".claude-plugin/plugin.json"
UNKNOWN_VERSION = "unknown"
INSTANT_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
NOTHING_STAGED = "Nothing was committed or staged. Review: git status"

STAMP_ROW = SurfaceRow(
    STAMP_SURFACE_ID, STAMP_PATH, "", Capability.CORE, Scope.COMMITTED, Klass.RECORD
)

# --- Problems: every way a run stops ---------------------------------------------------------


class NotYetAvailable(EnvironmentProblem):
    """Part of the interface that this build does not carry out yet."""

    code = "not-yet-available"
    fixes: tuple[str, ...] = ()

    def __init__(self, what: str) -> None:
        super().__init__(f"{what} is not available in this build yet.")
        self.cause = str(self)


class PluginCacheRoot(Refused):
    """The project is inside the installed plugin cache, which a reinstall overwrites."""

    code = "plugin-cache-root"

    def __init__(self, root: Path) -> None:
        super().__init__(f"{root} is inside the installed plugin cache.")
        self.cause = f"{root} is inside the installed plugin cache."
        self.why = "Praxion manages projects, and anything written in the cache is lost on update."
        self.fixes = ("praxion-project -C <your project> status",)


def problem_of(error: ContractError, start: Path) -> Problem:
    """The one adapter from a raised error to the value every stopped run prints."""
    code = getattr(error, "code", "unexpected")
    fixes = tuple(getattr(error, "fixes", ()))
    why = getattr(error, "why", "")
    changes_made = None
    if code == "not-a-repo":
        fixes = _not_a_repo_fixes(start)
    if isinstance(error, WriteFailed):
        changes_made = error.written
        why = f"{error.written} change(s) were made before the failure."
        fixes = ("resolve the cause, then: praxion-project apply   (it finishes the job)",)
    return Problem(
        code,
        error.status,
        getattr(error, "cause", str(error)),
        why,
        tuple(getattr(error, "paths", ())),
        fixes,
        changes_made,
    )


def _not_a_repo_fixes(start: Path) -> tuple[str, ...]:
    after_init = "git init, then praxion-project apply"
    is_empty = start.is_dir() and not any(start.iterdir())
    return (f"praxion-project init {start}", after_init) if is_empty else (after_init,)


# --- Entry ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Outcome:
    """What a verb that ran has to say: the text view, the JSON object, the exit status."""

    text: str
    document: dict[str, Any]
    status: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class Terminal:
    """What the process was started with, read once by `main` and handed down. `started_at` is
    the one clock reading a run may record, as an ISO-8601 UTC instant."""

    start: Path
    environ: Mapping[str, str]
    is_terminal: bool
    started_at: str

    def style(self, *, verbose: bool) -> Style:
        return Style(
            use_color(self.is_terminal, self.environ), terminal_columns(self.environ), verbose
        )


def main(
    argv: Sequence[str],
    *,
    tool_path: Path,
    cwd: Path | None = None,
    environ: Mapping[str, str] | None = None,
    stdout: IO[str] | None = None,
    stderr: IO[str] | None = None,
) -> int:
    out, err = stdout or sys.stdout, stderr or sys.stderr
    words = list(argv)
    tool = tool_info(tool_path)
    terminal = Terminal(
        (cwd or Path.cwd()).resolve(),
        os.environ if environ is None else environ,
        bool(getattr(out, "isatty", lambda: False)()),
        datetime.now(timezone.utc).strftime(INSTANT_FORMAT),
    )
    if "--help" in words or "-h" in words:
        out.write(HELP)
        return EXIT_OK
    if "--version" in words:
        out.write(version_line(tool) + "\n")
        return EXIT_OK
    verb = next((word for word in words if word in VERBS), DEFAULT_VERB)
    try:
        args = parse_arguments(words)
        verb = args.verb
        outcome = _run(args, tool_path, tool, terminal)
    except ContractError as error:
        return _stop(error, verb, tool, terminal.start, "--json" in words, out, err)
    _print(outcome, args, out, err)
    return outcome.status


def _print(outcome: Outcome, args: argparse.Namespace, out: IO[str], err: IO[str]) -> None:
    if args.json:
        out.write(json.dumps(outcome.document, indent=2) + "\n")
    elif not args.quiet:
        out.write(outcome.text)
    for warning in outcome.warnings:
        err.write(warning + "\n")


def _stop(
    error: ContractError,
    verb: str,
    tool: ToolInfo,
    start: Path,
    wants_json: bool,
    out: IO[str],
    err: IO[str],
) -> int:
    problem = problem_of(error, start)
    spoken = "status here" if problem.code == "not-a-repo" else verb
    err.write(render_refusal(problem, spoken))
    if wants_json:
        out.write(json.dumps(error_json(problem, verb, tool, str(start)), indent=2) + "\n")
    return problem.status


def tool_info(tool_path: Path) -> ToolInfo:
    """The running tool. The plugin it belongs to is where its script lives, so a symlink on
    `PATH` resolves to the checkout or cache directory that carries the templates."""
    plugin_root = tool_path.resolve().parent.parent
    return ToolInfo(
        _plugin_version(plugin_root),
        CONTRACT_VERSION,
        str(tool_path.resolve()),
        "plugin" if PLUGIN_CACHE in f"{plugin_root.as_posix()}/" else "checkout",
    )


def _plugin_version(plugin_root: Path) -> str:
    try:
        version = json.loads((plugin_root / PLUGIN_MANIFEST).read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return UNKNOWN_VERSION
    return version if isinstance(version, str) else UNKNOWN_VERSION


def _run(args: argparse.Namespace, tool_path: Path, tool: ToolInfo, terminal: Terminal) -> Outcome:
    if args.verb not in _VERBS:
        raise NotYetAvailable(f"praxion-project {args.verb}")
    start = (terminal.start / args.directory).resolve() if args.directory else terminal.start
    if PLUGIN_CACHE in f"{start.as_posix()}/":
        raise PluginCacheRoot(start)
    plugin_root = tool_path.resolve().parent.parent
    contract = load_contract(plugin_root)
    world = World(
        tool, plugin_root, contract, gather(start, contract), start, terminal, _prefix(args)
    )
    return _VERBS[args.verb](args, world)


def _prefix(args: argparse.Namespace) -> str:
    """The command as this run was addressed, so a printed command is runnable as printed."""
    return (
        f"praxion-project -C {shlex.quote(args.directory)}" if args.directory else "praxion-project"
    )


# --- What a verb reads: the world, gathered once ---------------------------------------------


@dataclass(frozen=True)
class World:
    tool: ToolInfo
    plugin_root: Path
    contract: Contract
    snapshot: ProjectSnapshot
    start: Path
    terminal: Terminal
    command: str


def _status(args: argparse.Namespace, world: World) -> Outcome:
    snapshot = world.snapshot
    answers, source = _recorded_answers(snapshot)
    renders = build_renders(world.contract, world.plugin_root, snapshot.hooks.directory)
    states: Mapping[str, SurfaceState] = {}
    if answers is not None:
        states = status(
            snapshot, answers, world.contract, renders, committed_only=args.committed_only
        )
    project = describe_project(
        snapshot,
        world.start,
        world.contract,
        answers,
        source,
        states,
        committed_only=args.committed_only,
    )
    report = StatusReport(
        project,
        answers,
        _recorded_contract(snapshot),
        world.contract.version,
        _status_rows(world, states),
        None if args.committed_only else clone_pieces(states),
        world.terminal.environ.get("HOME", ""),
        world.command,
    )
    style = world.terminal.style(verbose=args.verbose)
    return Outcome(
        render_status(report, world.tool, style),
        status_json(report, world.tool),
        report.exit_status,
        hooks_warnings(project.hooks),
    )


def _plan(args: argparse.Namespace, world: World) -> Outcome:
    return _preview(args, world, Command.APPLY)


def _apply(args: argparse.Namespace, world: World) -> Outcome:
    return _converge(args, world, Command.APPLY)


def _upgrade(args: argparse.Namespace, world: World) -> Outcome:
    return _converge(args, world, Command.UPGRADE)


def _converge(args: argparse.Namespace, world: World, command: Command) -> Outcome:
    if args.dry_run:
        return _preview(args, world, command)
    first_onboarding = _first_onboarding(world.tool.version, world.terminal.started_at)
    planned = _planned(args, world, command, first_onboarding, allow_dirty=args.allow_dirty)
    _carry_out_plan(args, world, planned)
    return _performed(args, world, planned)


def _preview(args: argparse.Namespace, world: World, command: Command) -> Outcome:
    """What the plan would change, printed the same for `plan` and for `--dry-run`. A preview
    only reports: the dirty-file refusal belongs to the run that would write."""
    first = _first_onboarding(world.tool.version, None)
    planned = _planned(args, world, command, first, allow_dirty=True)
    report = _plan_report(args, world, planned, planned.plan.actions, dry_run=True)
    style = world.terminal.style(verbose=args.verbose)
    return Outcome(render_plan(report, style), plan_json(report, world.tool), report.exit_status)


_VERBS = {"status": _status, "plan": _plan, "apply": _apply, "upgrade": _upgrade}

# The options of the interface that this build does not carry out, by the name argparse gives them.
_NOT_YET_AVAILABLE = {
    "all": "--all",
    "diff": "--diff",
    "restore_record": "--restore-record",
    "shadow": "--shadow",
    "share": "--share",
    "brief": "--brief",
}


def _refuse_unbuilt_options(args: argparse.Namespace) -> None:
    for dest, flag in _NOT_YET_AVAILABLE.items():
        if getattr(args, dest, None) not in (None, [], False):
            raise NotYetAvailable(f"{flag} of praxion-project {args.verb}")


# --- A run that plans: the answers it chose and the plan that reaches them -------------------


@dataclass(frozen=True)
class Planned:
    """What `plan` and `apply` work from: the answers chosen and where they came from, the state
    of every surface they call for, and the plan that brings the project to them."""

    answers: Answers
    source: AnswersSource
    states: Mapping[str, SurfaceState]
    plan: Plan


def _planned(
    args: argparse.Namespace,
    world: World,
    command: Command,
    first_onboarding: FirstOnboarding,
    *,
    allow_dirty: bool,
) -> Planned:
    _refuse_unbuilt_options(args)
    snapshot, contract = world.snapshot, world.contract
    flags = AnswerFlags(
        args.mode, args.placement, tuple(args.with_ids), tuple(args.without_ids), args.profile
    )
    answers, source = _answers_to_apply(snapshot, flags)
    renders = build_renders(contract, world.plugin_root, snapshot.hooks.directory)
    plan = build(
        command,
        snapshot,
        answers,
        contract,
        renders,
        _plan_options(args, world, allow_dirty=allow_dirty),
        first_onboarding=first_onboarding,
    )
    return Planned(answers, source, status(snapshot, answers, contract, renders), plan)


def _plan_report(
    args: argparse.Namespace,
    world: World,
    planned: Planned,
    actions: Sequence[Action],
    *,
    dry_run: bool,
    with_kept: bool = True,
) -> PlanReport:
    """The report of `actions`: all the plan's for a preview, those performed for a real run.
    `with_kept` adds the surfaces the user changed that Praxion has nothing new to say about."""
    snapshot, contract, answers = world.snapshot, world.contract, planned.answers
    project = describe_project(
        snapshot,
        world.start,
        contract,
        answers,
        planned.source,
        planned.states,
        committed_only=False,
    )
    added, removed = _capability_change(snapshot, answers)
    return PlanReport(
        project,
        answers,
        _recorded_contract(snapshot),
        contract.version,
        (*_plan_rows(world, actions), *(_kept_rows(world, planned) if with_kept else ())),
        _count_current(contract, planned.states, local_only=_local_only(args)),
        f"sha256:{planned.plan.digest}",
        args.verb,
        _carry_out(args),
        snapshot.stamp is None,
        added,
        removed,
        dry_run,
        world.command,
        _new_capabilities(contract, snapshot, answers),
    )


# --- Use: write the plan, committed files first and this clone's machinery after -------------


def _carry_out_plan(args: argparse.Namespace, world: World, planned: Planned) -> None:
    """Write what `planned.plan` calls for. The `--expect` digest is judged before the first
    write. The stamp lands with the committed files: it records baselines for those alone, so a
    run that stops before the local machinery claims nothing it did not reach."""
    root = world.snapshot.root
    apply_committed(
        planned.plan, world.contract, root, template_reader(world.plugin_root), expect=args.expect
    )
    # Managed is the one profile whose rows exist; the plugin-source profile brings its own.
    rows = world.contract.select(planned.answers, Profile.MANAGED)
    # No capability row carries a commit-gate block yet; each arrives with its row.
    apply_local(planned.plan, rows, root, world.plugin_root, block_bodies={})


def _performed(args: argparse.Namespace, world: World, planned: Planned) -> Outcome:
    """What a real run reports: the actions it performed and the digest of the plan it carried
    out. Its exit status is 1 only while a decision of the user's is still pending."""
    changes = planned.plan.changes
    pending = tuple(
        action
        for action in planned.plan.actions
        if action.verb is ActionVerb.KEEP and not action.writes
    )
    performed = _plan_report(args, world, planned, changes, dry_run=False, with_kept=False)
    listing = _plan_report(args, world, planned, planned.plan.actions, dry_run=False)
    status_code = EXIT_ACTIONABLE if pending else EXIT_OK
    document = plan_json(performed, world.tool)
    document["outcome"] = outcome_of(status_code)
    document["next"] = [_plan_diff(performed, pending[0])] if pending else []
    style = world.terminal.style(verbose=args.verbose)
    text = _performed_text(listing, changes, pending, style, local_only=_local_only(args))
    return Outcome(text, document, status_code)


def _plan_diff(report: PlanReport, action: Action) -> str:
    return f"{report.tool} plan --diff {action.path}"


def _performed_text(
    report: PlanReport,
    changes: Sequence[Action],
    pending: Sequence[Action],
    style: Style,
    *,
    local_only: bool,
) -> str:
    """The defaults line, the listing `plan` prints, then the trailer of a run that wrote."""
    blocks: list[list[str]] = []
    if report.project.answers_source is AnswersSource.DEFAULTS:
        blocks.append([_named_defaults(report.answers)])
    blocks.extend(plan_listing(report, style))
    if changes:
        blocks.append([_done_line(changes, local_only=local_only)])
    elif not pending:
        blocks.append([f"Up to date: nothing to change (contract {report.current})."])
    if pending:
        decisions = plural(len(pending), "decision")
        first = _plan_diff(report, pending[0])
        blocks.append([f"{decisions} pending: {first}, then --take or --keep"])
    return join_blocks(blocks)


def _named_defaults(answers: Answers) -> str:
    chosen = ", ".join(capability_values(answers.capabilities))
    return (
        "No answers were recorded here, so this repository's defaults are used and recorded: "
        f"{answers.mode.value}{SEPARATOR}{answers.placement.value}{SEPARATOR}capabilities {chosen}"
    )


# What a real run calls each verb it performed; a verb not listed is said by its own name.
_DONE_WORDS: Mapping[ActionVerb, str] = {
    ActionVerb.ADD: "added",
    ActionVerb.UPDATE: "updated",
    ActionVerb.CHAIN: "chained",
    ActionVerb.TAKE: "replaced",
    ActionVerb.KEEP: "kept",
}


def _done_line(changes: Sequence[Action], *, local_only: bool) -> str:
    verbs = [verb for verb in ActionVerb if any(action.verb is verb for action in changes)]
    counts = [
        f"{sum(action.verb is verb for action in changes)} {_DONE_WORDS.get(verb, verb.value)}"
        for verb in verbs
    ]
    ending = "No committed file changed." if local_only else NOTHING_STAGED
    return f"Done: {SEPARATOR.join(counts)}. {ending}"


# --- Compute: answers, rows and the values the views take ------------------------------------


def _recorded_answers(snapshot: ProjectSnapshot) -> tuple[Answers | None, AnswersSource]:
    """The answers `status` judges against: the stamp's, or the defaults of a project set up
    before stamps recorded any. A project never set up, or set up by a newer Praxion, has none."""
    stamp = snapshot.stamp
    if isinstance(stamp, Stamp):
        return stamp.answers, AnswersSource.STAMP
    if isinstance(stamp, LegacyStamp) and snapshot.signals is not None:
        return Answers.parse(AnswerFlags(), NotSetUp(snapshot.signals)), AnswersSource.DEFAULTS
    return None, AnswersSource.NONE


def _answers_to_apply(
    snapshot: ProjectSnapshot, flags: AnswerFlags
) -> tuple[Answers, AnswersSource]:
    stamp = snapshot.stamp
    if isinstance(stamp, Stamp):
        return Answers.parse(flags, stamp.answers), AnswersSource.STAMP
    if snapshot.signals is None:
        # A project set up by a newer Praxion: `build` refuses it before these answers are read.
        return Answers(
            Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE})
        ), AnswersSource.NONE
    return Answers.parse(flags, NotSetUp(snapshot.signals)), AnswersSource.DEFAULTS


def _recorded_contract(snapshot: ProjectSnapshot) -> str | None:
    stamp = snapshot.stamp
    return stamp.contract if isinstance(stamp, (Stamp, Ahead)) else None


def _plan_options(args: argparse.Namespace, world: World, *, allow_dirty: bool) -> PlanOptions:
    take = _resolve_surfaces(args.take, world)
    keep = _resolve_surfaces(args.keep, world)
    if take & keep:
        raise UsageProblem("illegal-combination", "--take and --keep cannot name the same surface.")
    return PlanOptions(take, keep, local_only=_local_only(args), allow_dirty=allow_dirty)


def _resolve_surfaces(names: Sequence[str], world: World) -> frozenset[str]:
    return frozenset(_resolve_surface(name, world) for name in names)


def _resolve_surface(name: str, world: World) -> str:
    """The id a person named by id or by path; a path holding several surfaces is ambiguous."""
    specs = world.contract.surfaces
    if any(spec.id == name for spec in specs):
        return name
    named = [spec.id for spec in specs if surface_path(spec, world.snapshot) == name]
    if len(named) == 1:
        return named[0]
    if not named:
        raise UsageProblem(
            "unknown-surface",
            f"no surface named '{name}'.",
            f"{world.command} status --json",
            why="That command lists every surface id.",
        )
    raise UsageProblem(
        "ambiguous-surface", f"{name} holds {len(named)} surfaces; name one: {', '.join(named)}."
    )


def _first_onboarding(plugin_version: str, at: str | None) -> FirstOnboarding:
    """What a first stamp records of this run. A preview passes no instant: the digest it prints
    must equal the one the real run computes later, and the stamp's sha leaves the instant out."""
    try:
        return FirstOnboarding(plugin_version, at)
    except ValueError:
        return NOT_RECORDED


def _capability_change(
    snapshot: ProjectSnapshot, answers: Answers
) -> tuple[tuple[Capability, ...], tuple[Capability, ...]]:
    if not isinstance(snapshot.stamp, Stamp):
        return (), ()
    before = snapshot.stamp.answers.capabilities
    order = list(Capability)
    added = sorted(answers.capabilities - before, key=order.index)
    removed = sorted(before - answers.capabilities, key=order.index)
    return tuple(added), tuple(removed)


def _local_only(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "local_only", False))  # `upgrade` has no such option


def _carry_out(args: argparse.Namespace) -> str:
    """The command that does what this plan shows: the same answers, choices and scope. A plan
    is carried out by `apply`, and an `upgrade` preview by `upgrade`."""
    words = ["upgrade" if args.verb == "upgrade" else "apply"]
    for dest, flag in {**ANSWER_FLAGS, **SURFACE_FLAGS}.items():
        value = getattr(args, dest)
        for each in value if isinstance(value, list) else [value]:
            if each:
                words += [flag, each]
    if _local_only(args):
        words.append("--local-only")
    return " ".join(shlex.quote(word) for word in words)


def _count_current(
    contract: Contract, states: Mapping[str, SurfaceState], *, local_only: bool
) -> int:
    scopes = {spec.id: spec.scope for spec in contract.surfaces}
    return sum(
        isinstance(state, Ok) and (not local_only or scopes[surface_id] is Scope.LOCAL)
        for surface_id, state in states.items()
    )


def _status_rows(world: World, states: Mapping[str, SurfaceState]) -> tuple[StatusRow, ...]:
    return tuple(
        StatusRow(
            _surface_row(spec, surface_path(spec, world.snapshot)), states[spec.id], spec.changed_in
        )
        for spec in world.contract.surfaces
        if spec.id in states
    )


def _plan_rows(world: World, actions: Sequence[Action]) -> tuple[PlanRow, ...]:
    specs = {spec.id: spec for spec in world.contract.surfaces}
    return tuple(
        PlanRow(
            STAMP_ROW
            if action.surface_id == STAMP_SURFACE_ID
            else _surface_row(specs[action.surface_id], action.path),
            action.verb,
        )
        for action in actions
    )


def _kept_rows(world: World, planned: Planned) -> tuple[PlanRow, ...]:
    """The surfaces the user changed that Praxion has nothing new to say about: no action, but
    a run says it left them be."""
    acted = {action.surface_id for action in planned.plan.actions}
    return tuple(
        PlanRow(_surface_row(spec, surface_path(spec, world.snapshot)), ActionVerb.KEEP, True)
        for spec in world.contract.surfaces
        if spec.id not in acted and _is_settled_keep(planned.states.get(spec.id))
    )


def _is_settled_keep(state: SurfaceState | None) -> bool:
    return isinstance(state, Modified) and state.decision is Decision.KEPT


def _new_capabilities(
    contract: Contract, snapshot: ProjectSnapshot, answers: Answers
) -> tuple[NewCapability, ...]:
    """Capabilities the project has not selected that the contract added after its own setup."""
    recorded = _recorded_contract(snapshot)
    if recorded is None:
        return ()
    first_seen: dict[Capability, str] = {}
    for spec in contract.surfaces:
        known = first_seen.get(spec.capability, spec.since)
        first_seen[spec.capability] = min(known, spec.since, key=_version_key)
    return tuple(
        NewCapability(capability.value, since, CAPABILITY_SUMMARIES[capability])
        for capability, since in first_seen.items()
        if capability is not Capability.CORE
        and capability not in answers.capabilities
        and _version_key(since) > _version_key(recorded)
    )


def _surface_row(spec: SurfaceSpec, path: str) -> SurfaceRow:
    policy = spec.policy
    if isinstance(policy, GitConfig):
        # A setting lives in a file Praxion does not own, the clone's own config. Naming the key
        # in the path keeps the row from reading as a file that can be rewritten or deleted whole.
        return SurfaceRow(
            spec.id, f"{path}#{policy.key}", "", spec.capability, spec.scope, spec.klass
        )
    return SurfaceRow(spec.id, path, _label(policy), spec.capability, spec.scope, spec.klass)


def _label(policy: Policy) -> str:
    """What qualifies a shared file's row: the block, the lines or the entries Praxion owns in it."""
    if isinstance(policy, ManagedBlock):
        return f'"{policy.fence_id.removeprefix("## ")}" block'
    if isinstance(policy, EnsureLines):
        return f'"{policy.block_id}" lines'
    if isinstance(policy, JsonEntries):
        return f"{policy.pointer.rsplit('/', 1)[-1]} entries"
    return ""
