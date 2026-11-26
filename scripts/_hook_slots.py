"""What one git hook slot holds: Praxion's own hook, or somebody else's.

`classify_hook_slot(hooks_dir, name, past_digests)` reads one `<hooks dir>/<name>` and says
which of four things it is. The install and the removal of `install_git_hooks.py` both act on
that answer, so it lives here rather than in either of them.

    HookSlotState = Absent | PraxionSymlink | PraxionWrapperFile | ForeignOccupied

A slot holding, byte for byte, a hook an earlier release's onboarding wrote is Praxion's own:
those hooks carried no header marker this module knows, so they are recognised by the digests the
contract history records (`past_digests`). A past hook the team edited matches none of them and
reads as somebody else's.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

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


def classify_hook_slot(
    hooks_dir: Path, name: str, past_digests: frozenset[str] = frozenset()
) -> HookSlotState:
    """Classify one ``.git/hooks/<name>`` slot. Pure and read-only. ``past_digests`` are the
    sha256 of the hooks earlier releases wrote in this slot; an exact copy of one is Praxion's."""
    slot = hooks_dir / name
    if slot.is_symlink():
        if not slot.exists():
            # Dangling symlink: neither trusted as ours nor silently ignored.
            return ForeignOccupied(path=slot)
        target = Path(os.readlink(slot))
        if target.name == FINALIZE_DISPATCHER:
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
