"""The command line of `praxion-project`: its arguments, its exit contract and the verbs `init`,
`status`, `plan`, `apply` and `upgrade`.

Each verb is gather -> compute -> render. The edge reads the world once (the contract's
templates, the repository as a `ProjectSnapshot`, a handful of git facts); the core classifies
and plans from those values alone (`_project_classify`, `_project_plan`); the views turn the
result into text or one JSON object (`_project_report`, `_project_render`,
`_project_render_plan`). `apply` is `plan` followed by the one use stage: the committed files, then
this clone's machinery. `upgrade` is `apply` for a project already set up, under the answers it
recorded. `init` is `apply` on a repository it has just made in a directory with no files. A run that
writes ends by registering the project in the machine's registry (`_project_registry`). Every
stop leaves through one `except` that maps the error's exit status, so no verb invents its own code.

`list` reads no project of its own: it needs no repository, and each registered project is read the
way `status` reads it (`_project_list`).

Not available yet, and said so rather than ignored: the verb `remove`, `init --dry-run`, and the
options `--all`, `--diff`, `--restore-record` and `--brief`.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

from _contract_fills import filled_templates, read_template_facts
from _contract_quality import detect_stacks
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
    DetectedSignals,
    NotSetUp,
)
from _project_apply import TemplateText, WriteFailed, apply_committed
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
from _project_init import ask_answers, create_repository, first_steps, refuse_unless_new
from _project_list import (
    DEFAULT_SCAN_DEPTH,
    Listed,
    PruneReason,
    exit_status,
    list_projects,
    listed_from,
    listing_json,
    render_listing,
    scan_folder,
    warnings_of,
)
from _project_messages import HELP, Problem, error_json, render_refusal, version_line
from _project_plan import (
    Action,
    ActionVerb,
    Command,
    Plan,
    PlanOptions,
    build,
    status,
    surface_path,
)
from _project_registry import RegistryUnreadable, add, registry_file
from _project_render import (
    AnswersSource,
    StatusReport,
    Style,
    ToolInfo,
    Verdict,
    outcome_of,
    render_status,
    status_json,
    terminal_columns,
    use_color,
)
from _project_render_plan import (
    PlanReport,
    plan_json,
    render_plan,
)
from _project_renders import build_renders, read_past_digests
from _project_report import (
    count_current,
    external_rows,
    kept_rows,
    new_capabilities,
    performed_text,
    plan_diff,
    plan_rows,
    status_rows,
)
from _project_sidecar import (
    SidecarChoices,
    not_installed_rows,
    place_in_sidecar,
    placed_contract,
    refuse_unplaceable,
    sidecar_id_for,
    sidecar_options,
)
from _project_snapshot import (
    NotARepository,
    ProjectSnapshot,
    gather,
)
from _project_stamp import (
    NOT_RECORDED,
    Ahead,
    FirstOnboarding,
    LegacyStamp,
    Profile,
    Stamp,
)
from _project_surface import (
    Capability,
    External,
    Mode,
    Placement,
    Remote,
    SurfaceState,
)

INIT_VERB = "init"  # starts before there is a repository to gather
LIST_VERB = "list"  # reads every registered project, so it starts from no repository
DEFAULT_VERB = "status"  # the verb named in the JSON of a run that never got as far as one
PLUGIN_MANIFEST = ".claude-plugin/plugin.json"
UNKNOWN_VERSION = "unknown"
INSTANT_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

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
    stdin: IO[str]
    stdout: IO[str]

    @property
    def can_ask(self) -> bool:
        """Questions go to a person only when both ends are a terminal."""
        return self.is_terminal and bool(getattr(self.stdin, "isatty", lambda: False)())

    def ask(self, prompt: str) -> str:
        self.stdout.write(prompt)
        self.stdout.flush()
        return self.stdin.readline().strip()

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
    stdin: IO[str] | None = None,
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
        stdin or sys.stdin,
        out,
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
    if args.verb not in (INIT_VERB, LIST_VERB) and args.verb not in _VERBS:
        raise NotYetAvailable(f"praxion-project {args.verb}")
    start = _start_of(args, terminal)
    plugin_root = tool_path.resolve().parent.parent
    contract = load_contract(plugin_root)
    if args.verb == INIT_VERB:
        return _init(args, tool, plugin_root, contract, start, terminal)
    if args.verb == LIST_VERB:
        return _list(args, tool, plugin_root, contract, terminal)
    world = _world_of(
        tool, plugin_root, contract, start, terminal, SidecarChoices.of(args), _prefix(args)
    )
    return _VERBS[args.verb](args, world)


def _world_of(
    tool: ToolInfo,
    plugin_root: Path,
    contract: Contract,
    start: Path,
    terminal: Terminal,
    choices: SidecarChoices,
    command: str,
) -> World:
    """The project containing `start`, read once against `contract`."""
    contract = placed_contract(contract, start, choices)
    snapshot = gather(start, contract)
    return World(
        tool,
        plugin_root,
        _for_project(contract, snapshot),
        snapshot,
        start,
        terminal,
        command,
    )


def _for_project(contract: Contract, snapshot: ProjectSnapshot) -> Contract:
    """`contract` bound to the stacks the project's manifests show, which select its stack rows."""
    return contract.for_stacks(detect_stacks(snapshot.root))


def _start_of(args: argparse.Namespace, terminal: Terminal) -> Path:
    """The directory the run is about: `init`'s target, else `-C`, else where it was started."""
    named = args.target if args.verb == INIT_VERB else args.directory
    start = (terminal.start / named).resolve() if named else terminal.start
    if PLUGIN_CACHE in f"{start.as_posix()}/":
        raise PluginCacheRoot(start)
    return start


def _prefix(args: argparse.Namespace) -> str:
    """The command as this run was addressed, so a printed command is runnable as printed."""
    return _prefix_for(args.directory)


def _prefix_for(directory: str | Path | None) -> str:
    return f"praxion-project -C {shlex.quote(str(directory))}" if directory else "praxion-project"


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
    report = _status_report(world, committed_only=args.committed_only)
    style = world.terminal.style(verbose=args.verbose)
    return Outcome(
        render_status(report, world.tool, style),
        status_json(report, world.tool),
        report.exit_status,
        # A Praxion checkout is a development checkout: its hooks running one is the design.
        ()
        if world.snapshot.profile is Profile.PLUGIN_SOURCE
        else hooks_warnings(report.project.hooks),
    )


def _status_report(world: World, *, committed_only: bool) -> StatusReport:
    snapshot = world.snapshot
    answers, source = _recorded_answers(snapshot)
    renders = build_renders(world.contract, world.plugin_root, snapshot.hooks.directory)
    states: Mapping[str, SurfaceState] = {}
    if answers is not None:
        states = status(snapshot, answers, world.contract, renders, committed_only=committed_only)
    project = describe_project(
        snapshot,
        world.start,
        world.contract,
        answers,
        source,
        states,
        committed_only=committed_only,
    )
    return StatusReport(
        project,
        answers,
        _recorded_contract(snapshot),
        world.contract.version,
        status_rows(world.contract, snapshot, states),
        None if committed_only else clone_pieces(states),
        world.terminal.environ.get("HOME", ""),
        world.command,
        () if answers is None else external_rows(world.contract, answers, snapshot),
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
    return replace(_performed(args, world, planned), warnings=_register(world))


def _register(world: World) -> tuple[str, ...]:
    """Add the project to this machine's registry; the warning to print when that cannot be done.
    A Praxion checkout is the plugin's source, not a project it manages, so it never joins. A
    registry that cannot be used must not fail a setup that has already been carried out."""
    if world.snapshot.profile is Profile.PLUGIN_SOURCE:
        return ()
    try:
        add(_registry_of(world.terminal), world.snapshot.root, world.terminal.started_at)
    except RegistryUnreadable as error:
        return (f"warning: {error.cause} This project was not added to it.",)
    return ()


def _registry_of(terminal: Terminal) -> Path:
    """This machine's registry: under the `HOME` the run was given, so a sandbox has its own."""
    return registry_file(Path(terminal.environ.get("HOME") or Path.home()))


# --- `list`: every registered project, read the way `status` reads one ----------------------------


def _list(
    args: argparse.Namespace,
    tool: ToolInfo,
    plugin_root: Path,
    contract: Contract,
    terminal: Terminal,
) -> Outcome:
    folder = scan_folder(args.scan, terminal.start)
    depth = int(args.depth) if args.depth is not None else DEFAULT_SCAN_DEPTH

    def read_project(root: Path) -> Listed | PruneReason:
        return _read_listed(root, tool, plugin_root, contract, terminal)

    listing = list_projects(
        _registry_of(terminal),
        folder=folder,
        depth=depth,
        at=terminal.started_at,
        read_project=read_project,
    )
    status = exit_status(listing, behind_only=args.behind)
    return Outcome(
        render_listing(listing, tool.contract, behind_only=args.behind),
        listing_json(listing, tool, behind_only=args.behind, status=status),
        status,
        warnings_of(listing),
    )


def _read_listed(
    root: Path, tool: ToolInfo, plugin_root: Path, contract: Contract, terminal: Terminal
) -> Listed | PruneReason:
    """One project as the list shows it, or why it is not a managed project: its directory is
    gone, or Praxion is not set up in it (a Praxion checkout is the plugin's source, not a
    project it manages)."""
    if not root.is_dir():
        return PruneReason.MISSING
    try:
        world = _world_of(
            tool, plugin_root, contract, root, terminal, SidecarChoices(), _prefix_for(root)
        )
    except NotARepository:
        return PruneReason.NOT_SET_UP
    if world.snapshot.profile is Profile.PLUGIN_SOURCE:
        return PruneReason.NOT_SET_UP
    report = _status_report(world, committed_only=False)
    return PruneReason.NOT_SET_UP if report.verdict is Verdict.NOT_SET_UP else listed_from(report)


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
    "brief": "--brief",
}


def _refuse_unbuilt_options(args: argparse.Namespace) -> None:
    for dest, flag in _NOT_YET_AVAILABLE.items():
        if getattr(args, dest, None) not in (None, [], False):
            raise NotYetAvailable(f"{flag} of praxion-project {args.verb}")


# --- `init`: apply, on a repository made here -----------------------------------------------

# What the options are judged against before anything is made: only a new project is accepted.
_NEW_PROJECT = DetectedSignals(True, False, False, False, False)


def _init(
    args: argparse.Namespace,
    tool: ToolInfo,
    plugin_root: Path,
    contract: Contract,
    target: Path,
    terminal: Terminal,
) -> Outcome:
    """Make `target` a repository, ask what the options left open when a person is there, set
    Praxion up in it and end with the first steps. A directory that holds files, or an option
    that cannot be acted on, stops the run before anything is made."""
    _refuse_unbuilt_options(args)
    if args.dry_run:
        raise NotYetAvailable("--dry-run of praxion-project init")
    flags = AnswerFlags(
        args.mode, args.placement, tuple(args.with_ids), tuple(args.without_ids), args.profile
    )
    Answers.parse(flags, NotSetUp(_NEW_PROJECT))
    refuse_unless_new(target)
    create_repository(target)
    contract = placed_contract(contract, target, SidecarChoices.of(args))
    snapshot = gather(target, contract)
    if terminal.can_ask and snapshot.signals is not None:
        flags = ask_answers(flags, snapshot.signals, terminal.ask)
    world = World(
        tool,
        plugin_root,
        _for_project(contract, snapshot),
        snapshot,
        target,
        terminal,
        _prefix_for(target),
    )
    outcome = _converge(_as_apply(args, flags), world, Command.APPLY)
    return replace(outcome, text=outcome.text + first_steps(args.target))


def _as_apply(args: argparse.Namespace, flags: AnswerFlags) -> argparse.Namespace:
    """`init`'s arguments as `apply` reads them: the answers chosen, and the options `init` has
    no use for left off."""
    return argparse.Namespace(
        **{
            **vars(args),
            "mode": flags.mode,
            "with_ids": list(flags.with_capabilities),
            "without_ids": list(flags.without_capabilities),
            "take": [],
            "keep": [],
            "allow_dirty": False,
        }
    )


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
    refuse_unplaceable(answers)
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
        (
            *plan_rows(contract, actions),
            *(
                kept_rows(contract, snapshot, planned.plan.actions, planned.states)
                if with_kept
                else ()
            ),
        ),
        count_current(contract, planned.states, local_only=_local_only(args)),
        f"sha256:{planned.plan.digest}",
        args.verb,
        _carry_out(args),
        snapshot.stamp is None,
        added,
        removed,
        dry_run,
        world.command,
        new_capabilities(contract, _recorded_contract(snapshot), answers),
        external_rows(contract, answers, snapshot),
        not_installed_rows(contract, answers, snapshot.profile),
    )


# --- Use: write the plan, committed files first and this clone's machinery after -------------


def _carry_out_plan(args: argparse.Namespace, world: World, planned: Planned) -> None:
    """Write what `planned.plan` calls for. The `--expect` digest is judged before the first
    write. The stamp lands with the committed files: it records baselines for those alone, so a
    run that stops before the local machinery claims nothing it did not reach. A sidecar comes
    first, since the committed files land through its links."""
    root = world.snapshot.root
    rows = world.contract.select(planned.answers, world.snapshot.profile)
    place_in_sidecar(
        planned.plan,
        world.contract,
        rows,
        root,
        world.plugin_root,
        expect=args.expect,
        first_setup=world.snapshot.stamp is None,
        options=sidecar_options(planned.answers, SidecarChoices.of(args)),
    )
    apply_committed(
        planned.plan,
        world.contract,
        root,
        _template_text(world, planned.answers.placement),
        expect=args.expect,
        past_templates=read_past_digests(world.plugin_root).templates,
    )
    apply_local(planned.plan, rows, root, world.plugin_root, world.contract.gate_blocks)


def _template_text(world: World, placement: Placement) -> TemplateText:
    """The writer's reader of templates, each row's placeholders filled from the project as this
    run found it. The facts are read here, by a run that writes, and never for a preview."""
    snapshot = world.snapshot
    new_project = snapshot.signals is not None and snapshot.signals.new_project
    facts = read_template_facts(
        snapshot.root,
        world.contract.stacks,
        new_project=new_project,
        sidecar_id=sidecar_id_for(snapshot.root, placement),
    )
    return filled_templates(world.plugin_root, facts)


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
    document["next"] = [plan_diff(performed, pending[0])] if pending else []
    style = world.terminal.style(verbose=args.verbose)
    text = performed_text(listing, changes, pending, style, local_only=_local_only(args))
    return Outcome(text, document, status_code)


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
        return Answers.parse(flags, stamp.answers, signals=snapshot.signals), AnswersSource.STAMP
    if snapshot.signals is None:
        # A project set up by a newer Praxion: `build` refuses it before these answers are read.
        return Answers(
            Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE})
        ), AnswersSource.NONE
    return Answers.parse(flags, NotSetUp(snapshot.signals)), AnswersSource.DEFAULTS


def _recorded_contract(snapshot: ProjectSnapshot) -> str | None:
    """The contract the project was last brought current with: a legacy stamp recorded only the
    release that first onboarded it, which is that contract; a v0 record recorded none."""
    stamp = snapshot.stamp
    if isinstance(stamp, LegacyStamp):
        return stamp.first.version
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
    # A surface another installer or a remote service holds has no path to be named by.
    placed = [spec for spec in specs if not isinstance(spec.policy, (External, Remote))]
    named = [spec.id for spec in placed if surface_path(spec, world.snapshot) == name]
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
