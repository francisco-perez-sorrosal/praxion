"""Sidecar placement as the project command carries it out: the project repository gets nothing
to commit, and the state lives in a sidecar repository `praxion-sidecar` creates and links.

Three parts, read top-down:

- `placed_contract(contract, root, asked=...)` is the contract as a sidecar project sees it. The
  rows are the contract's own with three differences: the `.gitattributes` row is gone (the
  sidecar carries its own), the rows on `.claude/settings.json` land in the shadowed
  `.claude/settings.local.json`, and one row, `sidecar-exclude`, declares the ignore entries that
  keep the links out of the project's index. When the project's `CLAUDE.md` is the team's own
  file, its blocks land in `CLAUDE.local.md`: `praxion-sidecar init` leaves that file alone.
- `calls_for_sidecar(plan, rows)` says whether a plan has links or ignore entries to bring about.
- `set_up_sidecar(root, plugin_root, first_setup=...)` runs `praxion-sidecar init` (the first
  setup) or `link` (repair of a project already set up) and answers its exit statuses with the
  `_exit_contract` types.

Checklist: the sidecar writes the links and the ignore entries, so a plan that calls for them is
carried out before any committed file is written, which then lands through the links.

Declared limit: the capabilities that write ordinary tracked files (`quality`, `tests`, `obsidian`,
`aac`, `ml`) are not redirected; they still write in the project.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

import _sidecar_identity
from _contract_machinery import SIDECAR_LINKS
from _exit_contract import (
    EXIT_OK,
    EXIT_REFUSED,
    EXIT_USAGE,
    ContractError,
    EnvironmentProblem,
    Refused,
    UsageError,
)
from _project_contract import Contract
from _project_plan import Plan
from _project_snapshot import main_repository_root
from _project_surface import (
    EnsureLines,
    JsonEntries,
    JsonSetting,
    Klass,
    Link,
    ManagedBlock,
    Placement,
    Scope,
    SurfaceSpec,
)
from _state_repo import Dangling, NotYetLinked, SidecarOwned, resolve_placement

SIDECAR_TOOL = "praxion-sidecar"
FIRST_SETUP, REPAIR = "init", "link"

MOUNT_EXCLUDE = "/.praxion-state/"
EXCLUDE_PATH = ".git/info/exclude"
EXCLUDE_BLOCK_ID = "praxion:sidecar"  # the markers `praxion-sidecar` fences its own lines with
EXCLUDE_ROW_ID = "sidecar-exclude"
ROWS_SINCE = "0.70.0"

ATTRIBUTES_ROW_ID = "gitattributes"
SETTINGS_PATH = ".claude/settings.json"
LOCAL_SETTINGS_PATH = ".claude/settings.local.json"
INSTRUCTIONS_PATH = "CLAUDE.md"
LOCAL_INSTRUCTIONS_PATH = "CLAUDE.local.md"

# A state placement that `praxion-sidecar` made: the project's record is not in the repository.
_SIDECAR_STATES = (SidecarOwned, NotYetLinked, Dangling)


# --- The contract as a sidecar project sees it -------------------------------------------------


def placed_contract(contract: Contract, start: Path, *, asked: str | None) -> Contract:
    """`contract` for the project containing `start`: unchanged unless it is, or is being set up
    as, a sidecar project. `asked` is the `--placement` the run was given."""
    root = main_repository_root(start)
    if asked != Placement.SIDECAR.value and not isinstance(
        resolve_placement(root), _SIDECAR_STATES
    ):
        return contract
    return sidecar_view(contract, team_instructions=_is_team_file(root / INSTRUCTIONS_PATH))


def sidecar_view(contract: Contract, *, team_instructions: bool) -> Contract:
    kept = (spec for spec in contract.surfaces if spec.id != ATTRIBUTES_ROW_ID)
    redirected = tuple(_redirected(spec, team_instructions) for spec in kept)
    return replace(contract, surfaces=(*redirected, _exclude_row()))


def _redirected(spec: SurfaceSpec, team_instructions: bool) -> SurfaceSpec:
    policy = spec.policy
    if isinstance(policy, (JsonEntries, JsonSetting)) and policy.path == SETTINGS_PATH:
        return replace(spec, policy=replace(policy, path=LOCAL_SETTINGS_PATH))
    if team_instructions and isinstance(policy, ManagedBlock) and policy.path == INSTRUCTIONS_PATH:
        return replace(spec, policy=replace(policy, path=LOCAL_INSTRUCTIONS_PATH))
    return spec


def _exclude_row() -> SurfaceSpec:
    """The ignore entries `praxion-sidecar` adds for the mount and the three links it makes."""
    lines = (MOUNT_EXCLUDE, *(f"/{path}" for _, path, _ in SIDECAR_LINKS))
    return SurfaceSpec(
        EXCLUDE_ROW_ID,
        Scope.LOCAL,
        Klass.MACHINERY,
        EnsureLines(EXCLUDE_PATH, EXCLUDE_BLOCK_ID, lines, ()),
        since=ROWS_SINCE,
        changed_in=ROWS_SINCE,
        placements=frozenset({Placement.SIDECAR}),
    )


def _is_team_file(path: Path) -> bool:
    """The team's own file: a real one, where a shadow the sidecar made is a link."""
    return path.is_file() and not path.is_symlink()


# --- What a plan calls for ---------------------------------------------------------------------


def calls_for_sidecar(plan: Plan, rows: Iterable[SurfaceSpec]) -> bool:
    """Whether `plan` writes a link or an ignore entry of the sidecar."""
    wanted = {
        spec.id
        for spec in rows
        if spec.scope is Scope.LOCAL and isinstance(spec.policy, (Link, EnsureLines))
    }
    return any(action.surface_id in wanted and action.writes for action in plan.actions)


def sidecar_id_for(root: Path, placement: Placement) -> str | None:
    """The name of the project's sidecar under `~/.praxion/sidecars`, for a sidecar project."""
    if placement is not Placement.SIDECAR:
        return None
    return _sidecar_identity.slug(_sidecar_identity.derive_project_id(root))


# --- `praxion-sidecar`, as a subprocess --------------------------------------------------------


def set_up_sidecar(root: Path, plugin_root: Path, *, first_setup: bool) -> None:
    """Create the sidecar and link it into `root`, or, for a project already set up, link it
    again. Its refusals and failures stop the run with the status it answered with."""
    verb = FIRST_SETUP if first_setup else REPAIR
    tool = plugin_root / "scripts" / SIDECAR_TOOL
    try:
        done = subprocess.run(
            [str(tool), verb, "--quiet"], cwd=str(root), capture_output=True, text=True
        )
    except OSError as error:
        raise SidecarUnavailable(f"{SIDECAR_TOOL} cannot be run: {error}") from error
    if done.returncode != EXIT_OK:
        raise stopped_by(done.returncode, done.stderr or done.stdout)


class _SidecarStop(ContractError):  # noqa: N818 -- a stop the sidecar answered with, as `Refused` is
    """A stop `praxion-sidecar` answered with: its first line is the cause, its second the
    consequence and the rest the commands to run, in the order it printed them."""

    code = "sidecar-stopped"
    _HEADLINE = re.compile(r"^(Usage error|Refusing to \w+|Cannot \w+): ")

    def __init__(self, message: str) -> None:
        super().__init__(message)
        lines = [line.strip() for line in message.splitlines() if line.strip()] or [message]
        self.cause = self._HEADLINE.sub("", lines[0])
        self.why = lines[1] if len(lines) > 1 else ""
        self.fixes = tuple(lines[2:])


class SidecarUsageError(_SidecarStop, UsageError):
    code = "sidecar-usage"


class SidecarRefused(_SidecarStop, Refused):
    code = "sidecar-refused"


class SidecarUnavailable(_SidecarStop, EnvironmentProblem):
    code = "sidecar-unavailable"


_STOPS_BY_STATUS = {EXIT_USAGE: SidecarUsageError, EXIT_REFUSED: SidecarRefused}


def stopped_by(status: int, message: str) -> ContractError:
    """The error that carries `praxion-sidecar`'s exit `status` and `message`; any status but its
    usage and refusal ones is a broken environment, as it is for the sidecar itself."""
    return _STOPS_BY_STATUS.get(status, SidecarUnavailable)(message.strip())
