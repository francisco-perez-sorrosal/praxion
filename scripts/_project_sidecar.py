"""Sidecar placement as the project command carries it out: the project repository gets nothing
to commit, and the state lives in a sidecar repository `praxion-sidecar` creates and links.

Read top-down:

- `placed_contract(contract, root, choices)` is the contract as a sidecar project sees it, the
  capability table of sidecar placement applied to its rows (`SidecarChoices` is what the run
  asked: its `--placement`, `--share` and `--shadow`):
  - the `.gitattributes` row is gone (the sidecar carries its own), the rows on
    `.claude/settings.json` land in the shadowed `.claude/settings.local.json`, and when the
    project's `CLAUDE.md` is the team's own file its blocks land in `CLAUDE.local.md`;
  - a capability's `.gitignore` block goes to `.git/info/exclude`;
  - `aac` gets the `architecture/` and `fitness/` shadows and `ml` the `program.md` one, so their
    files land in the sidecar;
  - any other tracked file is written only when its path is named with `--share` (or the stamp
    records it, shared by an earlier run); the rest are withheld and listed as not installed.
    `docs/architecture.md` is the sidecar's own default share, which `--shadow` opts out of.
- `refuse_unplaceable(answers)` refuses `ci`, which has no invisible variant.
- `place_in_sidecar(...)` runs `praxion-sidecar init` (the first setup, with the shadows and
  shares) or `link` (repair of a project already set up), then writes the ignore entries the
  sidecar does not own; `set_up_sidecar` answers the sidecar's exit statuses with the
  `_exit_contract` types. A plan that is not the approved one sets up nothing.

- `refuse_unkept_seeds(...)`, `keep_mount_changes(...)`, `take_out_links(...)` and
  `take_out_ignores(...)` are the removal's reverse: a refusal, before anything changes, while a
  file Praxion seeded in the mount holds uncommitted edits; then the mount's other changes
  committed to the sidecar, the shadow links and the state mount `praxion-sidecar` made in the
  checkout taken away, and the sidecar's ignore fence and this clone's other `.git/info/exclude`
  blocks. The sidecar repository itself is not touched; a later `apply` links the checkout to it
  again.

Checklist: the sidecar writes the links and its ignore entries, so a plan that calls for them is
carried out before any committed file is written, which then lands through the links.

Declared limit: the shadows and the linked shares are chosen at the first setup, since `link`
takes none and the sidecar cannot add one to a manifest. A later run may repeat what the sidecar
already holds, but a `--shadow` of a path that is no link into the mount, or a `--share` of one
that is, is refused; `aac` or `ml` added to such a project reports its links missing.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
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
from _git_runner import run_git
from _project_answers import Answers
from _project_apply import DIGEST_PREFIX, apply_committed
from _project_args import UsageProblem
from _project_contract import Contract
from _project_plan import Plan, PlanRefused
from _project_render_plan import NotInstalledRow
from _project_snapshot import parse_porcelain_z, project_root
from _project_stamp import STAMP_PATH, Profile, Stamp, parse_stamp
from _project_surface import (
    Capability,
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
from _sidecar_link import (
    BLOCK_END,
    BLOCK_START,
    LinkToThisSidecar,
    classify_shadow_slot,
    project_common_git_dir,
    remove_exclude_block,
    shadow_target,
)
from _sidecar_manifest import SHADOWABLE_PATHS
from _state_repo import Dangling, NotYetLinked, SidecarOwned, resolve_placement

SIDECAR_TOOL = "praxion-sidecar"
FIRST_SETUP, REPAIR, COMMIT = "init", "link", "commit"
SIDECAR_ONLY = frozenset({Placement.SIDECAR})

MOUNT_DIRECTORY = ".praxion-state"
MOUNT_EXCLUDE = f"/{MOUNT_DIRECTORY}/"
EXCLUDE_PATH = ".git/info/exclude"
EXCLUDE_BLOCK_ID = "praxion:sidecar"  # the markers `praxion-sidecar` fences its own lines with
EXCLUDE_ROW_ID = "sidecar-exclude"
ROWS_SINCE = "0.70.0"

ATTRIBUTES_ROW_ID = "gitattributes"
IGNORE_PATH = ".gitignore"
SETTINGS_PATH = ".claude/settings.json"
LOCAL_SETTINGS_PATH = ".claude/settings.local.json"
INSTRUCTIONS_PATH = "CLAUDE.md"
LOCAL_INSTRUCTIONS_PATH = "CLAUDE.local.md"

# Each capability's top-level paths shadowed into the sidecar, spelled as the sidecar's own
# allowlist has them; a path named with `--share` is written in the project instead.
CAPABILITY_SHADOWS = {
    Capability.AAC: ("architecture/", "fitness/"),
    Capability.ML: ("program.md",),
}
# Where a sidecar project's writes land without reaching the project's index: the sidecar's
# shadows, the instruction file `praxion-sidecar init` claims, and the clone's git directory.
OUT_OF_THE_INDEX = (
    ".ai-state/",
    ".git/",
    INSTRUCTIONS_PATH,
    LOCAL_INSTRUCTIONS_PATH,
    LOCAL_SETTINGS_PATH,
)

# A state placement that `praxion-sidecar` made: the project's record is not in the repository.
_SIDECAR_STATES = (SidecarOwned, NotYetLinked, Dangling)


# --- The contract as a sidecar project sees it -------------------------------------------------


@dataclass(frozen=True)
class SidecarChoices:
    """What a run asked of sidecar placement: the `--placement` it was given and its `--share`
    and `--shadow` paths, which only a sidecar project takes."""

    asked: str | None = None
    shares: tuple[str, ...] = ()
    shadows: tuple[str, ...] = ()

    @classmethod
    def of(cls, args: argparse.Namespace) -> SidecarChoices:
        """The choices of a parsed command line; a verb without these options asks nothing."""
        return cls(
            getattr(args, "placement", None),
            tuple(getattr(args, "share", ())),
            tuple(getattr(args, "shadow", ())),
        )


def placed_contract(contract: Contract, start: Path, choices: SidecarChoices) -> Contract:
    """`contract` for the project containing `start`: unchanged unless it is, or is being set up
    as, a sidecar project."""
    root = project_root(start)
    set_up = isinstance(resolve_placement(root), _SIDECAR_STATES)
    if choices.asked != Placement.SIDECAR.value and not set_up:
        _refuse_in_repository(choices)
        return contract
    if set_up:
        _refuse_after_setup(choices, root)
    view = sidecar_view(
        contract,
        team_instructions=_is_team_file(root / INSTRUCTIONS_PATH),
        shares=frozenset(choices.shares),
        recorded=_recorded_surfaces(root, contract),
    )
    _refuse_unknown_shares(choices.shares, view)
    return view


def sidecar_view(
    contract: Contract,
    *,
    team_instructions: bool,
    shares: frozenset[str] = frozenset(),
    recorded: frozenset[str] = frozenset(),
) -> Contract:
    """`contract` under sidecar placement. `shares` are the paths written in the project as the
    team's own files, `recorded` the surfaces the stamp records, which an earlier run shared."""
    placed = tuple(
        _redirected(spec, team_instructions)
        for spec in contract.surfaces
        if spec.id != ATTRIBUTES_ROW_ID
    )
    landing = (*OUT_OF_THE_INDEX, *_shadows(CAPABILITY_SHADOWS, shares), *shares)
    withheld_ids = {
        spec.id for spec in placed if spec.id not in recorded and not _lands_in(spec, landing)
    }
    kept = tuple(spec for spec in placed if spec.id not in withheld_ids)
    withheld = tuple(spec for spec in placed if spec.id in withheld_ids)
    rows = (*kept, _exclude_row(), *_shadow_link_rows(shares))
    return replace(contract, surfaces=rows, withheld=withheld)


def refuse_unplaceable(answers: Answers) -> None:
    """`ci` writes what GitHub shows by construction, so a sidecar project cannot have it."""
    if answers.placement is Placement.SIDECAR and Capability.CI in answers.capabilities:
        raise UsageProblem(
            "ci-under-sidecar",
            "ci cannot be set up under sidecar placement: its workflows, labels and secrets "
            "are visible on GitHub by construction.",
            "praxion-project apply --without ci",
            why="The local hook chain is the nearest equivalent: it runs the checks on every "
            "commit, in this clone only.",
        )


def not_installed_rows(
    contract: Contract, answers: Answers, profile: Profile
) -> tuple[NotInstalledRow, ...]:
    """The tracked files the chosen capabilities would write that this placement withholds, one
    row per file (the first row that writes it names it)."""
    rows: dict[str, NotInstalledRow] = {}
    for spec in contract.select_withheld(answers, profile):
        rows.setdefault(_path_of(spec), NotInstalledRow(spec.id, spec.capability, _path_of(spec)))
    return tuple(rows.values())


def _redirected(spec: SurfaceSpec, team_instructions: bool) -> SurfaceSpec:
    policy = spec.policy
    if isinstance(policy, (JsonEntries, JsonSetting)) and policy.path == SETTINGS_PATH:
        return replace(spec, policy=replace(policy, path=LOCAL_SETTINGS_PATH))
    if team_instructions and isinstance(policy, ManagedBlock) and policy.path == INSTRUCTIONS_PATH:
        return replace(spec, policy=replace(policy, path=LOCAL_INSTRUCTIONS_PATH))
    # Core's own ignore lines are not moved: they name `.ai-state/`, which is a link here, and
    # paths the sidecar's own entries already cover.
    if (
        isinstance(policy, EnsureLines)
        and policy.path == IGNORE_PATH
        and spec.capability is not Capability.CORE
    ):
        return replace(
            spec,
            scope=Scope.LOCAL,
            policy=replace(policy, path=EXCLUDE_PATH),
            placements=SIDECAR_ONLY,
        )
    return spec


def _lands_in(spec: SurfaceSpec, roots: Iterable[str]) -> bool:
    """Whether `spec` writes no tracked file, or writes under one of `roots` (a directory ends
    in `/`). A row a sidecar project never selects is left to the selection."""
    path = _path_of(spec)
    if spec.scope is not Scope.COMMITTED or not path or Placement.SIDECAR not in spec.placements:
        return True
    return any(path == root or (root.endswith("/") and path.startswith(root)) for root in roots)


def _path_of(spec: SurfaceSpec) -> str:
    """The repository path `spec` writes; empty for a surface that is not a file."""
    path = getattr(spec.policy, "path", None)
    return path if isinstance(path, str) else ""


def _shadows(
    by_capability: Mapping[Capability, tuple[str, ...]], shares: frozenset[str]
) -> tuple[str, ...]:
    """The shadow paths of `by_capability`, less those named with `--share`."""
    return tuple(path for paths in by_capability.values() for path in paths if path not in shares)


def _exclude_row() -> SurfaceSpec:
    """The ignore entries `praxion-sidecar` adds for the mount and the three links it makes."""
    lines = (MOUNT_EXCLUDE, *(f"/{path}" for _, path, _ in SIDECAR_LINKS))
    return _local_row(EXCLUDE_ROW_ID, EnsureLines(EXCLUDE_PATH, EXCLUDE_BLOCK_ID, lines, ()))


def _shadow_link_rows(shares: frozenset[str]) -> tuple[SurfaceSpec, ...]:
    """The links `praxion-sidecar init` makes for each capability's shadows: a top-level path
    points straight into the mount, and the sidecar's own exclude block keeps the link out of
    the index."""
    return tuple(
        _local_row(f"sidecar-link-{name}", Link(name, f"{MOUNT_DIRECTORY}/{name}"), capability)
        for capability, paths in CAPABILITY_SHADOWS.items()
        for name in (path.rstrip("/") for path in paths if path not in shares)
    )


def _local_row(
    surface_id: str, policy: EnsureLines | Link, capability: Capability = Capability.CORE
) -> SurfaceSpec:
    return SurfaceSpec(
        surface_id,
        Scope.LOCAL,
        Klass.MACHINERY,
        policy,
        since=ROWS_SINCE,
        changed_in=ROWS_SINCE,
        capability=capability,
        placements=SIDECAR_ONLY,
    )


def _is_team_file(path: Path) -> bool:
    """The team's own file: a real one, where a shadow the sidecar made is a link."""
    return path.is_file() and not path.is_symlink()


def _recorded_surfaces(root: Path, contract: Contract) -> frozenset[str]:
    """The committed surfaces the project's stamp records; none for a project without one. A
    stamp that cannot be read is left for the snapshot to report."""
    try:
        text = (root / STAMP_PATH).read_text(encoding="utf-8")
        stamp = parse_stamp(text, contract.every_row, contract.version)
    except (OSError, UnicodeDecodeError, ContractError):
        return frozenset()
    return frozenset(stamp.surfaces) if isinstance(stamp, Stamp) else frozenset()


def _refuse_in_repository(choices: SidecarChoices) -> None:
    given = [
        *(f"--share {path}" for path in choices.shares),
        *(f"--shadow {path}" for path in choices.shadows),
    ]
    if given:
        raise UsageProblem(
            "needs-sidecar",
            f"{given[0]} chooses what a sidecar project shares; this project is placed in its "
            "repository.",
            f"praxion-project apply --placement sidecar {given[0]}",
        )


def _refuse_after_setup(choices: SidecarChoices, root: Path) -> None:
    """Refuse a change only a first setup can make: `praxion-sidecar link` takes no shadow and
    no share, so a later run may repeat what the sidecar already holds but not change it."""
    given = [
        *(f"--shadow {path}" for path in choices.shadows if not _linked_into_mount(root, path)),
        *(
            f"--share {path}"
            for path in choices.shares
            if path in SHADOWABLE_PATHS and _linked_into_mount(root, path)
        ),
    ]
    if given:
        raise UsageProblem(
            "sidecar-set-up",
            f"{given[0]} is chosen when a sidecar is first set up; this project's sidecar is set "
            "up already.",
            "praxion-project apply",
            why="A sidecar project is linked again on a later run, and linking takes no new "
            "shadows or shares.",
        )


def _linked_into_mount(root: Path, relpath: str) -> bool:
    """Whether `relpath` in the checkout is a link the sidecar made into its mount."""
    path = root / relpath.rstrip("/")
    return path.is_symlink() and MOUNT_DIRECTORY in Path(os.readlink(path)).parts


def _refuse_unknown_shares(shares: Sequence[str], view: Contract) -> None:
    writable = {_path_of(spec) for spec in view.every_row} | SHADOWABLE_PATHS
    unknown = [path for path in shares if path not in writable]
    if unknown:
        raise UsageProblem(
            "unknown-share",
            f"--share {unknown[0]} names no file a sidecar setup writes in the project.",
            "praxion-project plan --placement sidecar",
            why="The plan lists the files left to share under Not installed.",
        )


# --- What a plan calls for ---------------------------------------------------------------------


def calls_for_sidecar(plan: Plan, rows: Iterable[SurfaceSpec]) -> bool:
    """Whether `plan` writes a link or an ignore entry of the sidecar."""
    wanted = {
        spec.id
        for spec in rows
        if spec.scope is Scope.LOCAL
        and (isinstance(spec.policy, Link) or spec.id == EXCLUDE_ROW_ID)
    }
    return any(action.surface_id in wanted and action.writes for action in plan.actions)


def sidecar_id_for(root: Path, placement: Placement) -> str | None:
    """The name of the project's sidecar under `~/.praxion/sidecars`, for a sidecar project."""
    if placement is not Placement.SIDECAR:
        return None
    return _sidecar_identity.slug(_sidecar_identity.derive_project_id(root))


def sidecar_options(answers: Answers, choices: SidecarChoices) -> tuple[str, ...]:
    """The options of `praxion-sidecar init` for this setup: the shadows given and those of each
    chosen capability, and the shares among the paths the sidecar itself links."""
    shares = frozenset(choices.shares)
    by_chosen = {
        capability: paths
        for capability, paths in CAPABILITY_SHADOWS.items()
        if capability in answers.capabilities
    }
    chosen = _shadows(by_chosen, shares)
    shadowed = dict.fromkeys((*choices.shadows, *chosen))
    linked = [path for path in choices.shares if path in SHADOWABLE_PATHS]
    return (
        *(word for path in shadowed for word in ("--shadow", path)),
        *(word for path in linked for word in ("--share", path)),
    )


# --- Use: the sidecar first, then the ignore entries it does not own ---------------------------


def place_in_sidecar(
    plan: Plan,
    contract: Contract,
    rows: Sequence[SurfaceSpec],
    root: Path,
    plugin_root: Path,
    *,
    expect: str | None,
    first_setup: bool,
    options: Sequence[str] = (),
    environ: Mapping[str, str] | None = None,
) -> None:
    """Bring about what `plan` calls for of the sidecar, then write this clone's other ignore
    entries. Those go through the committed-file writer, the one line-set writer, in a plan
    with no stamp action: the stamp records nothing of a clone's own lines."""
    # `apply_committed` refuses a plan whose digest is not the `expect`ed one before it writes:
    # leave the sidecar uncreated too, so a refused run has changed nothing.
    if expect is not None and expect.removeprefix(DIGEST_PREFIX) != plan.digest:
        return
    if calls_for_sidecar(plan, rows):
        set_up_sidecar(root, plugin_root, first_setup=first_setup, options=options, environ=environ)
    own_entries = {
        spec.id
        for spec in rows
        if spec.scope is Scope.LOCAL
        and isinstance(spec.policy, EnsureLines)
        and spec.id != EXCLUDE_ROW_ID
    }
    entries = tuple(
        replace(action, scope=Scope.COMMITTED)
        for action in plan.actions
        if action.surface_id in own_entries and action.writes
    )
    if entries:
        local_plan = Plan(entries, None, plan.contract_version, plan.contract_digest)
        apply_committed(local_plan, contract, root, _no_template)


def takes_checkout_from_sidecar(plan: Plan) -> bool:
    """Whether `plan` takes out the sidecar's ignore fence, which is what takes the checkout away
    from its sidecar."""
    return any(action.surface_id == EXCLUDE_ROW_ID and action.writes for action in plan.actions)


def take_out_links(plan: Plan, root: Path) -> None:
    """Take the checkout away from its sidecar when `plan` takes out the sidecar's ignore fence:
    each shadow link the fence names, then the state mount. What the mount holds is committed in
    the sidecar's repository, which is left as it is; the caller has already run
    `keep_mount_changes`. Run it before `take_out_ignores`, which removes the fence this reads."""
    if not takes_checkout_from_sidecar(plan):
        return
    for relpath in _fenced_paths(project_common_git_dir(root) / "info" / "exclude"):
        if isinstance(
            classify_shadow_slot(root, relpath, shadow_target(relpath)), LinkToThisSidecar
        ):
            (root / relpath).unlink()
    mount = root / MOUNT_DIRECTORY
    if mount.is_dir() and not mount.is_symlink():
        shutil.rmtree(mount)


def _fenced_paths(exclude_path: Path) -> tuple[str, ...]:
    """The anchored paths of the sidecar's fence in the exclude file: its shadows, and whatever
    else the manifest excludes, which no link answers to."""
    try:
        text = exclude_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ()
    fenced = text.partition(BLOCK_START)[2].partition(BLOCK_END)[0]
    return tuple(
        line[1:].rstrip("/")
        for line in fenced.splitlines()
        if line.startswith("/") and line.strip("/") != MOUNT_DIRECTORY
    )


def take_out_ignores(
    plan: Plan, rows: Sequence[SurfaceSpec], contract: Contract, root: Path
) -> None:
    """The reverse of what `place_in_sidecar` writes into `.git/info/exclude`: the fence
    `praxion-sidecar` keeps, which is its own to name, and this clone's other entries, each only
    while a removal `plan` names it. The sidecar repository and the links into it stay as they
    are."""
    ignore_rows = {
        spec.id
        for spec in rows
        if spec.scope is Scope.LOCAL and isinstance(spec.policy, EnsureLines)
    }
    acting = [
        action for action in plan.actions if action.surface_id in ignore_rows and action.writes
    ]
    if any(action.surface_id == EXCLUDE_ROW_ID for action in acting):
        remove_exclude_block(project_common_git_dir(root) / "info" / "exclude")
    entries = tuple(
        replace(action, scope=Scope.COMMITTED)
        for action in acting
        if action.surface_id != EXCLUDE_ROW_ID
    )
    if entries:
        local_plan = Plan(entries, None, plan.contract_version, plan.contract_digest)
        apply_committed(local_plan, contract, root, _no_template)


def _no_template(spec: SurfaceSpec) -> str:
    raise ValueError(f"surface {spec.id} has no template")


# --- `praxion-sidecar`, as a subprocess --------------------------------------------------------


def set_up_sidecar(
    root: Path,
    plugin_root: Path,
    *,
    first_setup: bool,
    options: Sequence[str] = (),
    environ: Mapping[str, str] | None = None,
) -> None:
    """Create the sidecar with `options` (its shadows and shares) and link it into `root`, or,
    for a project already set up, link it again. It starts in the process's environment with the
    run's `environ` laid over it, so a run with its own `HOME` keeps its sidecar there. Its
    refusals and failures stop the run with the status it answered with."""
    command = [FIRST_SETUP, *options] if first_setup else [REPAIR]
    _run_sidecar(root, plugin_root, command, environ)


def keep_mount_changes(
    root: Path,
    plugin_root: Path,
    environ: Mapping[str, str] | None,
    praxions_own: Mapping[str, bytes | None],
) -> None:
    """Commit what the state mount holds that the sidecar repository does not, so taking the mount
    away loses nothing. `praxions_own` names, per mount path, the bytes Praxion wrote there: a
    file reading so is Praxion's own and needs no commit, so a mount whose only changes are those
    is left alone and a sidecar nobody edited is not touched. A commit that fails stops the run
    with the status `praxion-sidecar` answered with, and the mount stays. A seeded file with
    edits never gets here: `refuse_unkept_seeds` stopped the run before anything was changed."""
    uncommitted = _uncommitted_in(root / MOUNT_DIRECTORY)
    if uncommitted is None or any(
        not _is_as_written(root / MOUNT_DIRECTORY / path, praxions_own.get(path))
        for path in uncommitted
    ):
        _run_sidecar(root, plugin_root, [COMMIT], environ)


def refuse_unkept_seeds(root: Path, praxions_own: Mapping[str, bytes | None], command: str) -> None:
    """Refuse, before anything is changed, a removal that would delete the mount while a file
    Praxion seeded in it holds changes the sidecar repository does not: committing them is the
    person's to do, since the removal never touches the sidecar's history on their behalf."""
    mount = root / MOUNT_DIRECTORY
    edited = edited_seeds_in_mount(mount, praxions_own)
    if not edited:
        return
    raise PlanRefused(
        "mount-uncommitted",
        f"{MOUNT_DIRECTORY}/ holds changes to files Praxion seeded that the sidecar repository "
        "does not have.",
        "Removal deletes the mount, and the sidecar repository is left as it is.",
        f"praxion-sidecar commit   (run from {root}), then: {command} remove",
        paths=tuple(f"{MOUNT_DIRECTORY}/{path}" for path in edited),
    )


def edited_seeds_in_mount(mount: Path, praxions_own: Mapping[str, bytes | None]) -> tuple[str, ...]:
    """The mount's uncommitted paths that Praxion seeded (`praxions_own` names them) and that do
    not read as Praxion wrote them; a path whose bytes are `None` is one Praxion keeps whatever
    it holds, so any change to it is an edit. Empty for a mount that is not a repository to ask."""
    uncommitted = _uncommitted_in(mount) or ()
    return tuple(
        path
        for path in uncommitted
        if path in praxions_own and not _is_as_written(mount / path, praxions_own[path])
    )


def _uncommitted_in(mount: Path) -> list[str] | None:
    """What the mount's index and tree hold that its last commit does not; `None` when git cannot
    say (the commit then says why it cannot be made)."""
    # `--no-optional-locks`: the probe must not refresh the mount's index, which is the sidecar's.
    done = run_git(
        mount, "--no-optional-locks", "status", "--porcelain=v1", "-z", "--untracked-files=all"
    )
    return None if done.returncode != 0 else list(parse_porcelain_z(done.stdout))


def _is_as_written(file: Path, written: bytes | None) -> bool:
    if written is None:
        return False
    try:
        return file.read_bytes() == written
    except OSError:
        return False


def _run_sidecar(
    root: Path, plugin_root: Path, command: Sequence[str], environ: Mapping[str, str] | None
) -> None:
    tool = plugin_root / "scripts" / SIDECAR_TOOL
    try:
        done = subprocess.run(
            [str(tool), *command, "--quiet"],
            cwd=str(root),
            capture_output=True,
            text=True,
            env={**os.environ, **(environ or {})},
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
