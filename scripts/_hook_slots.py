"""What one git hook slot holds: Praxion's own hook, or somebody else's.

`classify_hook_slot(hooks_dir, name, past_digests)` reads one `<hooks dir>/<name>` and says
which of four things it is. The install and the removal of `install_git_hooks.py` both act on
that answer, so it lives here rather than in either of them.

    HookSlotState = Absent | PraxionSymlink | PraxionWrapperFile | ForeignOccupied

A slot that is a link is judged by `judge_link`, and by nothing else: the upgrade plan
(`_project_classify.py`) calls the same function on what the snapshot read, so the plan and the
writer cannot disagree about a link.

A slot holding, byte for byte, a hook an earlier release's onboarding wrote is Praxion's own:
those hooks carried no header marker this module knows, so they are recognised by the digests the
contract history records (`past_digests`). A past hook the team edited matches none of them and
reads as somebody else's.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from _contract_machinery import SHIM_NAME
from _hook_composition import FINALIZE_DISPATCHER, MARKER_SCAN_LINES, WRAPPER_MARKER

PRECOMMIT_MARKER = "Praxion commit gate (installed by /onboard-project)"


@dataclass(frozen=True)
class Absent:
    pass


@dataclass(frozen=True)
class PraxionSymlink:
    """A plain, non-chaining Praxion install: symlink or inline script."""


@dataclass(frozen=True)
class PraxionWrapperFile:
    """A chaining wrapper file, identified by ``WRAPPER_MARKER``."""


@dataclass(frozen=True)
class ForeignOccupied:
    path: Path


# `Union`, not `X | Y`: a runtime alias in that form needs Python 3.10, and the ambient `python3`
# of a consumer project does not have to be that new (`scripts/**` targets 3.9+).
HookSlotState = Union[Absent, PraxionSymlink, PraxionWrapperFile, ForeignOccupied]  # noqa: UP007


class LinkVerdict(enum.Enum):
    """What a finalize slot that is a link means. `REPAIR` is Praxion's own link, replaced in
    place with no copy kept: the finalize hook is the shim's three lines, which run a Praxion
    checkout's own scripts, so a link to the dispatcher is redundant wherever it points."""

    FOREIGN = "foreign"
    REPAIR = "repair"


def judge_link(target: str) -> LinkVerdict:
    """The one judgement of a slot that is a link to `target`, live or not. Pure: the plan and
    the writer each read the target and ask it. A link is Praxion's only when its target is named
    for the dispatcher, whatever directory it sits in (a self-hosted checkout is typically one
    named `praxion`, so a directory name is never part of the test)."""
    return LinkVerdict.REPAIR if Path(target).name == FINALIZE_DISPATCHER else LinkVerdict.FOREIGN


def classify_hook_slot(
    hooks_dir: Path, name: str, past_digests: frozenset[str] = frozenset()
) -> HookSlotState:
    """Classify one ``.git/hooks/<name>`` slot. Pure and read-only. ``past_digests`` are the
    sha256 of the hooks earlier releases wrote in this slot; an exact copy of one is Praxion's."""
    slot = hooks_dir / name
    if slot.is_symlink():
        if judge_link(os.readlink(slot)) is LinkVerdict.REPAIR:
            return PraxionSymlink()
        return ForeignOccupied(path=slot)
    if not slot.exists():
        return Absent()
    if not slot.is_file():
        return ForeignOccupied(path=slot)
    if has_marker(slot, WRAPPER_MARKER):
        return PraxionWrapperFile()
    if has_marker(slot, PRECOMMIT_MARKER) or runs_through_shim(slot):
        return PraxionSymlink()
    if _file_digest(slot) in past_digests:
        return PraxionSymlink()
    return ForeignOccupied(path=slot)


def has_marker(path: Path, marker: str) -> bool:
    return any(marker in line for line in _head_lines(path))


def runs_through_shim(path: Path) -> bool:
    """True for the three-line finalize hook, which hands the dispatcher to the shim."""
    return any(SHIM_NAME in line and FINALIZE_DISPATCHER in line for line in _head_lines(path))


def _file_digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _head_lines(path: Path) -> list[str]:
    try:
        with path.open(encoding="utf-8", errors="replace") as fh:
            return [next(fh, "") for _ in range(MARKER_SCAN_LINES)]
    except OSError:
        return []
