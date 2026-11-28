"""The command line of `praxion-project`: its arguments, its exit contract and the dispatch of
each verb. The verbs that act on one project (`status`, `plan`, `apply`, `upgrade`) are in
`_project_verbs`; this module starts a run, finds the project it is about, and ends every stop
through one `except` that maps the error's exit status, so no verb invents its own code.

Three verbs start from something other than the project the run was started in:

- `init` starts before there is a repository: it makes one, then runs `apply` on it.
- `list` needs no repository. Each registered project is read the way `status` reads it
  (`_project_list`).
- `upgrade --all` runs the `upgrade` verb once for each registered project that is behind, one
  after another, and carries on past a project that refuses (`_project_list` holds the outcomes).

`remove` takes back the surfaces Praxion added, this clone's hooks included (`_project_remove`).

`apply --restore-record` brings back the record `remove` archived to git history, before the plan
is made, so the plan sees the project as it was.

Not available yet, and said so rather than ignored: `init --dry-run`, the options `--diff` and
`--brief`, and `--restore-record` on `plan` or with `--dry-run`.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import IO

from _contract_quality import detect_stacks
from _contract_version import CONTRACT_VERSION
from _exit_contract import (
    EXIT_ACTIONABLE,
    EXIT_OK,
    ContractError,
    Refused,
)
from _project_answers import (
    AnswerFlags,
    Answers,
    DetectedSignals,
    NotSetUp,
)
from _project_apply import WriteFailed, restore_record, restore_source
from _project_args import (
    VERBS,
    parse_arguments,
)
from _project_contract import Contract, load_contract
from _project_detect import (
    PLUGIN_CACHE,
    _record,
)
from _project_init import ask_answers, create_repository, first_steps, refuse_unless_new
from _project_list import (
    DEFAULT_SCAN_DEPTH,
    Listed,
    Listing,
    ProjectUpgrade,
    PruneReason,
    Stopped,
    Upgraded,
    exit_status,
    list_projects,
    listed_from,
    listing_json,
    render_listing,
    render_upgrades,
    scan_folder,
    upgrade_all_status,
    upgrades_json,
    warnings_of,
)
from _project_messages import HELP, Problem, error_json, render_refusal, version_line
from _project_plan import (
    Command,
)
from _project_remove import remove
from _project_render import (
    ToolInfo,
    Verdict,
)
from _project_sidecar import (
    SidecarChoices,
    placed_contract,
)
from _project_snapshot import (
    NotARepository,
    ProjectSnapshot,
    gather,
)
from _project_stamp import (
    Profile,
)
from _project_verbs import (
    ONE_PROJECT_VERBS,
    NotYetAvailable,
    Outcome,
    Terminal,
    World,
    converge,
    refuse_unbuilt_options,
    registry_of,
    status_report,
)

PROJECT_VERBS = {**ONE_PROJECT_VERBS, "remove": remove}
INIT_VERB = "init"  # starts before there is a repository to gather
LIST_VERB = "list"  # reads every registered project, so it starts from no repository
DEFAULT_VERB = "status"  # the verb named in the JSON of a run that never got as far as one
PLUGIN_MANIFEST = ".claude-plugin/plugin.json"
UNKNOWN_VERSION = "unknown"
INSTANT_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

# --- Problems: every way a run stops ---------------------------------------------------------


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
        err,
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
    if args.verb not in (INIT_VERB, LIST_VERB) and args.verb not in PROJECT_VERBS:
        raise NotYetAvailable(f"praxion-project {args.verb}")
    start = _start_of(args, terminal)
    plugin_root = tool_path.resolve().parent.parent
    contract = load_contract(plugin_root)
    if args.verb == INIT_VERB:
        return _init(args, tool, plugin_root, contract, start, terminal)
    if args.verb == LIST_VERB:
        return _list(args, tool, plugin_root, contract, terminal)
    if args.verb == "upgrade" and args.all:
        return _upgrade_all(args, tool, plugin_root, contract, terminal)
    args, world = _with_record_restored(args, tool, plugin_root, contract, start, terminal)
    return PROJECT_VERBS[args.verb](args, world)


def _with_record_restored(
    args: argparse.Namespace,
    tool: ToolInfo,
    plugin_root: Path,
    contract: Contract,
    start: Path,
    terminal: Terminal,
) -> tuple[argparse.Namespace, World]:
    """The arguments and the world the verb runs on. A real `apply --restore-record` first writes
    the archived record back and reads the project again, so the plan is made over the record the
    project had; the option is spent then, and the verb is not asked to carry it out again."""

    def gathered() -> World:
        return _world_of(
            tool, plugin_root, contract, start, terminal, SidecarChoices.of(args), _prefix(args)
        )

    world = gathered()
    if args.verb != "apply" or args.restore_record is None or args.dry_run:
        return args, world
    root = world.snapshot.root
    restore_record(root, restore_source(_record(root), args.restore_record))
    args = argparse.Namespace(**{**vars(args), "restore_record": None})
    return args, gathered()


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
    listing = _registered(tool, plugin_root, contract, terminal, folder=folder, depth=depth)
    status = exit_status(listing, behind_only=args.behind)
    return Outcome(
        render_listing(listing, tool.contract, behind_only=args.behind),
        listing_json(listing, tool, behind_only=args.behind, status=status),
        status,
        warnings_of(listing),
    )


def _registered(
    tool: ToolInfo,
    plugin_root: Path,
    contract: Contract,
    terminal: Terminal,
    *,
    folder: Path | None,
    depth: int,
) -> Listing:
    """The registered projects, each read live, after the registry is pruned (and, with a
    `folder`, joined by the managed projects found under it)."""

    def read_project(root: Path) -> Listed | PruneReason:
        return _read_listed(root, tool, plugin_root, contract, terminal)

    return list_projects(
        registry_of(terminal),
        folder=folder,
        depth=depth,
        at=terminal.started_at,
        read_project=read_project,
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
    report = status_report(world, committed_only=False)
    return PruneReason.NOT_SET_UP if report.verdict is Verdict.NOT_SET_UP else listed_from(report)


# --- `upgrade --all`: the upgrade of each registered project the plugin would change ----------------


def _upgrade_all(
    args: argparse.Namespace,
    tool: ToolInfo,
    plugin_root: Path,
    contract: Contract,
    terminal: Terminal,
) -> Outcome:
    """Upgrade each registered project whose verdict is `behind`, one after another. A project
    that stops is named and the run goes on to the next, so one dirty checkout holds nobody else
    back. No question is asked and nothing is staged or committed."""
    listing = _registered(
        tool, plugin_root, contract, terminal, folder=None, depth=DEFAULT_SCAN_DEPTH
    )
    results = tuple(
        _upgrade_listed(args, tool, plugin_root, contract, terminal, project)
        for project in listing.behind()
    )
    registered, status = len(listing.projects), upgrade_all_status(results)
    return Outcome(
        render_upgrades(
            results, registered=registered, current=tool.contract, dry_run=args.dry_run
        ),
        upgrades_json(results, tool, registered=registered, dry_run=args.dry_run, status=status),
        status,
        warnings_of(listing),
    )


def _upgrade_listed(
    args: argparse.Namespace,
    tool: ToolInfo,
    plugin_root: Path,
    contract: Contract,
    terminal: Terminal,
    project: Listed,
) -> ProjectUpgrade:
    """One project's `upgrade`, as the verb runs it for a single project. Registering it again
    has nothing to report: it is in the registry already, which was just read."""
    root = Path(project.root)
    for_one = argparse.Namespace(**{**vars(args), "all": False})
    try:
        world = _world_of(
            tool, plugin_root, contract, root, terminal, SidecarChoices(), _prefix_for(root)
        )
        outcome = ONE_PROJECT_VERBS["upgrade"](for_one, world)
    except ContractError as error:
        return Stopped(project.root, project.recorded, problem_of(error, root))
    pending = outcome.status == EXIT_ACTIONABLE and not args.dry_run
    return Upgraded(project.root, project.recorded, outcome.document["counts"], pending)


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
    refuse_unbuilt_options(args)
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
    outcome = converge(_as_apply(args, flags), world, Command.APPLY)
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
