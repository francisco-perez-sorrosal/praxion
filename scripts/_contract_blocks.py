"""The `CLAUDE.md` blocks of the project contract: the Praxion sections a project's instruction
file carries between the user's own text.

`block_surfaces(plugin_root)` is the one entry point for the rows, and `block_baselines(plugin_root)`
exposes what a classifier judges each row against: the block's current bytes and the hashes of the
bodies earlier releases shipped. Both read `claude/canonical-blocks/<slug>.md` and
`block-history.json` directly, so the block text has one home and the history is never a copy.

A row carries the conditions under which a project holds its block, so a block a project never
opted into is not a missing surface. The Project Essentials fill-in and the bootstrapped file
around the blocks are written by the model per project: they are not surfaces. The commit-process
block is embedded in two commands and never written to a project file, so it has no row either.

Checklist: a block added to `BLOCKS` in `scripts/sync_canonical_blocks.py` that a project's
instruction file receives needs a row in `BLOCK_CONDITIONS`.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from _contract_core import ORIGINAL_VERSION
from _project_surface import (
    Capability,
    Klass,
    ManagedBlock,
    Mode,
    Placement,
    Scope,
    SurfaceSpec,
)
from canonical_block_identity import MANIFEST_SLUGS, hash_block_body

CANONICAL_BLOCKS = "claude/canonical-blocks"
HISTORY_MANIFEST = f"{CANONICAL_BLOCKS}/block-history.json"

# Where the blocks are written. A project whose own file is a team's tracked one holds them in
# the shadowed local file instead; the placement lookup that resolves that is the classifier's.
INSTRUCTION_FILE = "CLAUDE.md"
ROW_ID_PREFIX = "claude-md-"
HEADING_PREFIX = "## "

# slug -> the conditions that make a project hold the block. The four blocks with no condition are
# the unconditional core of Phase 6.
BLOCK_CONDITIONS: Mapping[str, Mapping[str, Any]] = {
    "agent-pipeline": {},
    "compaction-guidance": {},
    "behavioral-contract": {},
    "praxion-process": {},
    "hackathon-mode": {"modes": frozenset({Mode.HACKATHON})},
    "testing": {"capability": Capability.TESTS},
    "obsidian-integration": {"capability": Capability.OBSIDIAN},
    "sidecar-placement": {"placements": frozenset({Placement.SIDECAR})},
}


@dataclass(frozen=True)
class BlockBaseline:
    """What a project's live block is judged against: the body this release writes, and the
    hashes of the bodies earlier releases wrote (the current one excluded).

    A block with a per-project placeholder cannot match any hash once filled in; it has no
    history here, so only its presence is decidable.
    """

    current_text: str
    past_hashes: frozenset[str]

    def __post_init__(self) -> None:
        if not self.current_text.startswith(HEADING_PREFIX):
            raise ValueError(
                f"a block opens with its '{HEADING_PREFIX}heading' line, got {self.current_text[:40]!r}"
            )

    @property
    def heading(self) -> str:
        return self.current_text.splitlines()[0]

    @property
    def current_hash(self) -> str:
        return hash_block_body(self.current_text)


def block_surfaces(plugin_root: Path) -> tuple[SurfaceSpec, ...]:
    """The `CLAUDE.md` rows, one per block a project's file receives."""
    baselines = block_baselines(plugin_root)
    return tuple(
        _block_spec(slug, baselines[row_id(slug)].heading, conditions)
        for slug, conditions in BLOCK_CONDITIONS.items()
    )


def block_baselines(plugin_root: Path) -> dict[str, BlockBaseline]:
    """Each row's baseline, keyed by surface id, read from the canonical files under `plugin_root`."""
    history = _parse_history((plugin_root / HISTORY_MANIFEST).read_text(encoding="utf-8"))
    texts = {slug: _read_block(plugin_root, slug) for slug in BLOCK_CONDITIONS}
    return _baselines_from(texts, history)


def row_id(slug: str) -> str:
    return f"{ROW_ID_PREFIX}{slug}"


def _baselines_from(
    texts: Mapping[str, str], history: Mapping[str, frozenset[str]]
) -> dict[str, BlockBaseline]:
    unrecorded = sorted(slug for slug in texts if slug in MANIFEST_SLUGS and slug not in history)
    if unrecorded:
        raise ValueError(f"block history has no entry for {unrecorded}")
    return {
        row_id(slug): BlockBaseline(text, history.get(slug, frozenset()))
        for slug, text in texts.items()
    }


def _parse_history(text: str) -> dict[str, frozenset[str]]:
    """Per slug, the hashes earlier releases shipped: the manifest's history without its current."""
    blocks = json.loads(text).get("blocks")
    if not isinstance(blocks, dict):
        raise ValueError("block history holds no 'blocks' mapping")
    return {slug: _past_hashes(slug, entry) for slug, entry in blocks.items()}


def _past_hashes(slug: str, entry: object) -> frozenset[str]:
    if not isinstance(entry, dict):
        raise ValueError(f"block history entry for {slug!r} is not a mapping")
    current, history = entry.get("current"), entry.get("history")
    if not isinstance(current, str) or not isinstance(history, list):
        raise ValueError(f"block history entry for {slug!r} needs a 'current' and a 'history' list")
    return frozenset(history) - {current}


def _read_block(plugin_root: Path, slug: str) -> str:
    return (plugin_root / CANONICAL_BLOCKS / f"{slug}.md").read_text(encoding="utf-8")


def _block_spec(slug: str, heading: str, conditions: Mapping[str, Any]) -> SurfaceSpec:
    return SurfaceSpec(
        id=row_id(slug),
        scope=Scope.COMMITTED,
        klass=Klass.MACHINERY,
        policy=ManagedBlock(INSTRUCTION_FILE, heading, f"{CANONICAL_BLOCKS}/{slug}.md"),
        since=ORIGINAL_VERSION,
        changed_in=ORIGINAL_VERSION,
        **conditions,
    )
