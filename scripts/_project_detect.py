"""What `praxion-project` learns about a repository beyond the surfaces: where it was started,
how much of Praxion it holds, which other tools own part of the setup, whether its record is in
the tree, and where this clone's hooks run Praxion from.

Each reading is one git call or one path check, made at the edge and returned as a value the
views print. None of them decides a verdict; that stays with the report.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from _contract_machinery import (
    FINALIZE_HOOK_NAMES,
    PRE_COMMIT_HOOK_NAME,
    SIDECAR_LINKS,
)
from _git_runner import GitUnavailableError, run_git
from _project_answers import (
    Answers,
)
from _project_contract import Contract
from _project_render import (
    AnswersSource,
    ClonePiece,
    Committed,
    Detected,
    HooksInfo,
    HooksTarget,
    LocalState,
    Location,
    PieceStatus,
    ProjectInfo,
    ProjectKind,
    RecordInfo,
    RecordState,
)
from _project_snapshot import (
    Kind,
    ProjectSnapshot,
    SlotKind,
)
from _project_surface import (
    Absent,
    Mode,
    Ok,
    Scope,
    Stale,
    SurfaceState,
)
from _state_repo import normalize_origin, project_git_common_dir, remote_origin_url

# What a person calls this clone's machinery, and the rows each name stands for. Cross-file
# obligation: the row ids are `_contract_machinery`'s.
CLONE_PIECES: Mapping[str, tuple[str, ...]] = {
    "commit gate": (f"hook-{PRE_COMMIT_HOOK_NAME}",),
    "finalize hooks": ("hook-shim", *(f"hook-{name}" for name in FINALIZE_HOOK_NAMES)),
    "merge driver": ("merge-driver",),
    "sidecar links": tuple(surface_id for surface_id, _, _ in SIDECAR_LINKS),
}
# Files that show another tool already owns a part of what Praxion would set up. They are a
# presence reading: the adoption steps decide what chaining or keeping each one means.
FOREIGN_MARKERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("husky", (".husky",)),
    ("lefthook", ("lefthook.yml", "lefthook.yaml", ".lefthook.yml")),
    ("pre-commit-framework", (".pre-commit-config.yaml",)),
    ("agents-md", ("AGENTS.md",)),
)
FOREIGN_UNTIL_SET_UP: tuple[tuple[str, str], ...] = (
    ("claude-md", "CLAUDE.md"),
    ("claude-settings", ".claude/settings.json"),
)
PLUGIN_CACHE = "/plugins/cache/"
DEVELOPMENT_CHECKOUT_FIX = (
    "praxion-project apply --local-only from a session that runs the installed plugin."
)


def clone_pieces(states: Mapping[str, SurfaceState]) -> tuple[ClonePiece, ...]:
    pieces = []
    for name, row_ids in CLONE_PIECES.items():
        held = [states[surface_id] for surface_id in row_ids if surface_id in states]
        if held:
            pieces.append(ClonePiece(name, _piece_status(held)))
    return tuple(pieces)


def _piece_status(states: Sequence[SurfaceState]) -> PieceStatus:
    current = sum(isinstance(state, Ok) for state in states)
    if current == len(states):
        return PieceStatus.OK
    return PieceStatus.MISSING if current == 0 else PieceStatus.PARTIAL


def describe_project(
    snapshot: ProjectSnapshot,
    start: Path,
    contract: Contract,
    answers: Answers | None,
    source: AnswersSource,
    states: Mapping[str, SurfaceState],
    *,
    committed_only: bool,
) -> ProjectInfo:
    """The project as the views print it: its place, how much of Praxion it holds and the facts
    around its record and hooks. `states` is what the classification found, empty when the project
    is not set up."""
    checkout = _toplevel(start, snapshot.root)
    return ProjectInfo(
        root=str(snapshot.root),
        checkout=str(checkout),
        name=snapshot.root.name,
        kind=ProjectKind(snapshot.kind.value),
        origin=_origin(snapshot.root),
        registered=False,  # the registry is written by `apply`, which this build does not carry out
        detected=Detected(
            _location(start, checkout, snapshot.root),
            _committed(snapshot, answers, contract, states),
            _local(contract, states, answers, committed_only=committed_only),
            answers.placement if answers else None,
            _foreign(snapshot),
        ),
        record=_record(snapshot.root),
        hooks=_hooks_info(snapshot),
        answers_source=source,
    )


def _toplevel(start: Path, fallback: Path) -> Path:
    result = _git(start, "rev-parse", "--show-toplevel")
    return Path(result).resolve() if result else fallback


def _location(start: Path, checkout: Path, root: Path) -> Location:
    if checkout != root:
        return Location.LINKED_WORKTREE
    return Location.ROOT if start == checkout else Location.SUBDIRECTORY


def _origin(root: Path) -> str | None:
    common = project_git_common_dir(root)
    url = remote_origin_url(common) if common else None
    return normalize_origin(url) if url else None


def _committed(
    snapshot: ProjectSnapshot,
    answers: Answers | None,
    contract: Contract,
    states: Mapping[str, SurfaceState],
) -> Committed:
    if snapshot.kind is Kind.PLUGIN_SOURCE:
        return Committed.PLUGIN_SOURCE
    held = [
        states[spec.id]
        for spec in contract.surfaces
        if spec.scope is Scope.COMMITTED and spec.id in states
    ]
    if answers is None or all(isinstance(state, Absent) for state in held):
        return Committed.NONE
    if any(isinstance(state, (Absent, Stale)) for state in held):
        return Committed.PARTIAL
    return Committed.HACKATHON if answers.mode is Mode.HACKATHON else Committed.FULL


def _local(
    contract: Contract,
    states: Mapping[str, SurfaceState],
    answers: Answers | None,
    *,
    committed_only: bool,
) -> LocalState:
    if committed_only:
        return LocalState.NOT_CHECKED
    held = [
        states[spec.id]
        for spec in contract.surfaces
        if spec.scope is Scope.LOCAL and spec.id in states
    ]
    current = sum(isinstance(state, Ok) for state in held)
    if answers is None or current == 0:
        return LocalState.ABSENT
    return LocalState.CURRENT if current == len(held) else LocalState.PARTIAL


def _foreign(snapshot: ProjectSnapshot) -> tuple[str, ...]:
    root = snapshot.root
    found = [
        name for name, paths in FOREIGN_MARKERS if any((root / path).exists() for path in paths)
    ]
    if snapshot.hooks.configured_path is not None:
        found.append("core.hooksPath")
    if snapshot.stamp is None:
        found += [name for name, path in FOREIGN_UNTIL_SET_UP if (root / path).exists()]
    return tuple(sorted(found))


def _record(root: Path) -> RecordInfo:
    if (root / ".ai-state").exists():
        return RecordInfo(RecordState.PRESENT)
    newest = _git(root, "rev-list", "-1", "HEAD", "--", ".ai-state")
    if not newest:
        return RecordInfo(RecordState.ABSENT)
    # The newest commit to touch the record may be the one that deleted it.
    holds = _git(root, "cat-file", "-t", f"{newest}:.ai-state") is not None
    return RecordInfo(RecordState.ARCHIVED, newest if holds else f"{newest}^")


def _hooks_info(snapshot: ProjectSnapshot) -> HooksInfo:
    slot = snapshot.hooks.slots.get(FINALIZE_HOOK_NAMES[0])
    if slot is None or slot.kind is SlotKind.ABSENT or slot.kind is SlotKind.OTHER:
        return HooksInfo()
    if slot.symlink_target is None:
        return HooksInfo(kind=HooksTarget.PLUGIN)  # the shim finds Praxion when the hook runs
    target = (snapshot.hooks.directory / slot.symlink_target).resolve()
    if not target.exists():
        return HooksInfo(str(target), HooksTarget.MISSING)
    kind = (
        HooksTarget.PLUGIN
        if PLUGIN_CACHE in f"{target.as_posix()}/"
        else HooksTarget.DEVELOPMENT_CHECKOUT
    )
    return HooksInfo(str(target), kind)


def hooks_warnings(hooks: HooksInfo) -> tuple[str, ...]:
    if hooks.kind is not HooksTarget.DEVELOPMENT_CHECKOUT:
        return ()
    return (
        f"Warning: this clone's hooks run Praxion from {hooks.target}, a development checkout; "
        f"they stop working if it is removed. Fix: {DEVELOPMENT_CHECKOUT_FIX}",
    )


def _git(root: Path, *args: str) -> str | None:
    """git's answer, or `None` when it has none (a failure, or git itself missing)."""
    try:
        result = run_git(root, *args)
    except GitUnavailableError:
        return None
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None
