"""Everything `praxion-project` says that is not a report: the help text, the short usage, the
`--version` line, and the three-part message of a run that stopped (what, why, the command to run)
with its single JSON object.

A `Problem` is the one value every stopped run is turned into, whatever raised it, so the grammar
of a usage error, a refusal and an environment error exists once. Like the report views, nothing
here reads the world.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from _exit_contract import EXIT_ENVIRONMENT, EXIT_REFUSED, EXIT_USAGE
from _project_plan import PlanRefused
from _project_render import INDENT, ToolInfo, absolute, envelope

MAX_PATHS_SHOWN = 10
NOTHING_CHANGED = "Nothing was changed."

SHORT_USAGE = (
    "Usage: praxion-project {init|status|plan|apply|upgrade|remove|list} [options]\n"
    "Run 'praxion-project --help' for examples and the full option reference."
)

HELP = """\
praxion-project — set up, upgrade and remove Praxion in a project.

USAGE
  praxion-project <command> [options]

EXAMPLES
  # Is this project's Praxion setup current? (exit 0 = yes)
  praxion-project status

  # What would bring it current — changes nothing
  praxion-project plan

  # Bring it current (never commits or stages; review with git status)
  praxion-project apply

  # A fresh clone of a managed repository: install this clone's hooks only
  praxion-project apply --local-only

  # Start a new project
  praxion-project init ~/dev/my-app --brief "A CLI that syncs dotfiles"

  # After a plugin update: which projects are behind, then upgrade them all
  praxion-project list --behind
  praxion-project upgrade --all

  # Remove Praxion from this project (its record stays in git history)
  praxion-project remove

COMMANDS
  init <dir>  Create a project in <dir> (absent or empty) and set Praxion up in it
  status      Each Praxion surface: current, missing, out of date, changed by you  [--json]
  plan        What apply would change; changes nothing  [--json]
  apply       Bring this project to the current contract: add and update only what
              Praxion installed and you have not changed
  upgrade     apply for a project already set up, keeping its answers  [--all]
  remove      Remove Praxion's machinery; archive .ai-state/ to git history
  list        Projects registered on this machine and their state  [--behind]

ANSWER OPTIONS  (init, plan, apply; upgrade takes --with only)
  --mode <full|hackathon>          Default full; full on a hackathon project promotes it
  --profile <minimal|standard|all> Named capability preset (default: standard)
  --with <ids>, --without <ids>    Capabilities: observability, arch, quality, tests, ci,
                                   aac, ml, obsidian (core is always on)
  --placement <in-repo|sidecar>    First setup only (default: in-repo)
  --shadow, --share <relpath>      Sidecar placement paths, as for praxion-sidecar init
  --brief "<text>"                 What the project is for; seeds a new CLAUDE.md

SURFACE OPTIONS  (plan, apply, upgrade)
  --take <surface>   Replace your changed copy with Praxion's. Repeatable.
  --keep <surface>   Keep your changed copy; stop asking until Praxion's changes again.
  --diff <surface>   (plan) Show your copy against Praxion's
                     <surface> is an id from 'status --json', or a path naming one surface

SCOPE OPTIONS
  --local-only               (apply, remove) Only this clone's hooks, git config and links
  --committed-only           (status) Skip this clone's local machinery, e.g. in CI
  --restore-record[=<rev>]   (apply) Bring .ai-state/ back from git history
  --all                      (upgrade) Every registered project that is behind
  --scan <folder>            (list) Find projects set up with Praxion under <folder> and
                             register them; the only way a project joins without an apply
  --depth <n>                (list --scan) Folder levels to search (default 4, at most 8)

SAFETY OPTIONS
  --dry-run          Print what would change; change nothing (init, apply, upgrade, remove)
  --allow-dirty      (apply, upgrade) Write into files with uncommitted changes
  --purge            (remove) Also delete an uncommitted .ai-state/, the project files
                     Praxion created that you have not changed (docs/architecture.md,
                     fitness/, baselines), and this project's sidecar repository
  --yes, -y          (remove) Confirm without a prompt; required without a terminal
  --expect <digest>  Refuse unless the plan still has this digest (from plan --json)

COMMON OPTIONS
  -C <path>          Run as if started in <path>
  --json             One JSON object on stdout; implies --quiet
  --quiet, -q        No report on stdout; errors still go to stderr
  --verbose, -v      Also list current surfaces and detection evidence
  --version          Tool, contract and plugin versions
  --help, -h         Show this help

ENVIRONMENT
  NO_COLOR           Disable color (also off when stdout is not a terminal)

EXIT CODES
  0  done, current, or nothing to do
  1  actionable: status found work, a plan has changes, list --behind listed
     a project, upgrade --all skipped a project or left a decision
  2  usage error
  3  refused on safety grounds; the message names the fix, and nothing changed
  4  environment: not a git repository, git missing, a Praxion file unreadable

praxion-project never commits and never stages. Review what it did with git status.
"""


def version_line(tool: ToolInfo) -> str:
    return f"praxion-project {tool.version} · contract {tool.contract} · {tool.path}"


@dataclass(frozen=True)
class Problem:
    """A run that stopped: `status` is its exit code (2 usage, 3 refused, 4 environment), `cause`
    the reason without the verb, `why` its consequence. The first of `fixes` is the fix, each
    later one an alternative. `changes_made` is set only by a write that failed part-way."""

    code: str
    status: int
    cause: str
    why: str = ""
    paths: tuple[str, ...] = ()
    fixes: tuple[str, ...] = ()
    changes_made: int | None = None

    def __post_init__(self) -> None:
        if self.status not in (EXIT_USAGE, EXIT_REFUSED, EXIT_ENVIRONMENT):
            raise ValueError(f"a problem exits 2, 3 or 4, got {self.status}")

    @classmethod
    def of(cls, refused: PlanRefused) -> Problem:
        return cls(
            refused.code, refused.status, refused.cause, refused.why, refused.paths, refused.fixes
        )


_HEADLINES: Mapping[int, str] = {
    EXIT_USAGE: "Usage error: {cause}",
    EXIT_REFUSED: "Refusing to {verb}: {cause}",
    EXIT_ENVIRONMENT: "Cannot {verb}: {cause}",
}


def _headline(problem: Problem, verb: str) -> str:
    return _HEADLINES[problem.status].format(verb=verb, cause=problem.cause)


def render_refusal(problem: Problem, verb: str) -> str:
    """The three-part message of a stopped run: what, why, and the command to run. `verb` is
    spliced as given, so the caller words `status here` where the grammar needs it."""
    lines = [_headline(problem, verb)]
    if problem.why:
        lines.append(problem.why)
    shown = problem.paths[:MAX_PATHS_SHOWN]
    lines.extend(f"{INDENT}{path}" for path in shown)
    if len(problem.paths) > len(shown):
        lines.append(f"{INDENT}…and {len(problem.paths) - len(shown)} more")
    if problem.fixes:
        lines.append(f"Fix: {problem.fixes[0]}")
        lines.extend(f"Or:  {alternative}" for alternative in problem.fixes[1:])
    if problem.status != EXIT_ENVIRONMENT:
        lines.append(NOTHING_CHANGED)
    return "\n".join(lines) + "\n"


def error_json(problem: Problem, verb: str, tool: ToolInfo, root: str) -> dict[str, Any]:
    """The single JSON object of a run that stopped; every path in it is absolute."""
    document = envelope(tool, verb, problem.status, [])
    error: dict[str, Any] = {
        "code": problem.code,
        "message": _headline(problem, verb),
        "why": problem.why,
        "paths": [absolute(root, path) for path in problem.paths],
        "fix": list(problem.fixes[:1]),
        "alternatives": list(problem.fixes[1:]),
    }
    if problem.changes_made is not None:
        error["changes_made"] = problem.changes_made
    document["error"] = error
    return document
