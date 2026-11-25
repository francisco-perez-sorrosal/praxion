"""Unit tests for `_contract_blocks.py` -- the `CLAUDE.md` block rows of the project contract.

The rows and baselines are read from this checkout's canonical blocks and history manifest, so
they are judged against the very bytes Praxion ships and cannot drift from the sync tool's view.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import _contract_blocks as blocks
import _project_surface as surface
import pytest
import sync_canonical_blocks
from canonical_block_identity import MANIFEST_SLUGS, hash_block_body

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / blocks.CANONICAL_BLOCKS).is_dir()
)
# Blocks the sync tool embeds in the onboarding skill, minus the one the model fills in per project.
MODEL_WRITTEN_SLUGS = {"project-essentials"}


@pytest.fixture(scope="module")
def rows() -> dict[str, Any]:
    return {spec.id: spec for spec in blocks.block_surfaces(PLUGIN_ROOT)}


@pytest.fixture(scope="module")
def baselines() -> dict[str, blocks.BlockBaseline]:
    return blocks.block_baselines(PLUGIN_ROOT)


def _row(slug: str, rows: dict[str, Any]) -> Any:
    return rows[blocks.row_id(slug)]


def test_every_block_the_onboarding_skill_writes_has_a_row_except_the_model_written_one(
    rows: dict[str, Any],
) -> None:
    onboarding_consumers = sync_canonical_blocks.BLOCKS["agent-pipeline"].consumers
    written = {
        slug
        for slug, spec in sync_canonical_blocks.BLOCKS.items()
        if spec.consumers == onboarding_consumers
    }

    assert set(rows) == {blocks.row_id(slug) for slug in written - MODEL_WRITTEN_SLUGS}


def test_each_row_is_a_managed_block_of_the_instruction_file_named_by_its_heading(
    rows: dict[str, Any],
) -> None:
    for slug in blocks.BLOCK_CONDITIONS:
        canonical = (PLUGIN_ROOT / blocks.CANONICAL_BLOCKS / f"{slug}.md").read_text("utf-8")
        policy = _row(slug, rows).policy

        assert policy == surface.ManagedBlock(
            "CLAUDE.md", canonical.splitlines()[0], f"claude/canonical-blocks/{slug}.md"
        )
        assert (PLUGIN_ROOT / policy.template).is_file()


def test_a_conditional_block_applies_only_where_a_project_carries_it(rows: dict[str, Any]) -> None:
    every_mode, every_placement = surface.EVERY_MODE, surface.EVERY_PLACEMENT

    assert _row("hackathon-mode", rows).modes == frozenset({surface.Mode.HACKATHON})
    assert _row("testing", rows).capability is surface.Capability.TESTS
    assert _row("obsidian-integration", rows).capability is surface.Capability.OBSIDIAN
    assert _row("sidecar-placement", rows).placements == frozenset({surface.Placement.SIDECAR})
    for slug in ("agent-pipeline", "compaction-guidance", "behavioral-contract", "praxion-process"):
        unconditional = _row(slug, rows)
        assert (unconditional.capability, unconditional.modes, unconditional.placements) == (
            surface.Capability.CORE,
            every_mode,
            every_placement,
        )


def test_the_baseline_is_the_canonical_file_and_the_history_before_its_current_hash(
    baselines: dict[str, blocks.BlockBaseline],
) -> None:
    manifest = json.loads((PLUGIN_ROOT / blocks.HISTORY_MANIFEST).read_text("utf-8"))["blocks"]
    behavioral = baselines[blocks.row_id("behavioral-contract")]
    canonical = (PLUGIN_ROOT / blocks.CANONICAL_BLOCKS / "behavioral-contract.md").read_text(
        "utf-8"
    )

    assert behavioral.current_text == canonical
    assert behavioral.current_hash == manifest["behavioral-contract"]["current"]
    assert behavioral.past_hashes == set(manifest["behavioral-contract"]["history"]) - {
        behavioral.current_hash
    }
    assert len(behavioral.past_hashes) == 2


@pytest.mark.parametrize("slug", sorted(MANIFEST_SLUGS))
def test_a_block_with_recorded_history_carries_every_earlier_hash(
    slug: str, baselines: dict[str, blocks.BlockBaseline]
) -> None:
    baseline = baselines[blocks.row_id(slug)]

    assert baseline.current_hash == hash_block_body(baseline.current_text)
    assert baseline.current_hash not in baseline.past_hashes
    assert baseline.past_hashes, f"{slug} has shipped before, so its history is not empty"


def test_a_block_outside_the_history_manifest_has_no_past_hashes(
    baselines: dict[str, blocks.BlockBaseline],
) -> None:
    unrecorded = set(blocks.BLOCK_CONDITIONS) - MANIFEST_SLUGS

    assert unrecorded == {"testing", "obsidian-integration", "sidecar-placement"}
    assert {baselines[blocks.row_id(slug)].past_hashes for slug in unrecorded} == {frozenset()}


def test_a_refreshable_block_missing_from_the_history_is_refused() -> None:
    texts = {"agent-pipeline": "## Agent Pipeline\n\nbody\n"}

    with pytest.raises(ValueError, match="no entry for \\['agent-pipeline'\\]"):
        blocks._baselines_from(texts, history={})


@pytest.mark.parametrize(
    "manifest",
    [
        pytest.param("{}", id="no-blocks"),
        pytest.param('{"blocks": {"a": []}}', id="entry-not-a-mapping"),
        pytest.param('{"blocks": {"a": {"current": "x"}}}', id="no-history-list"),
    ],
)
def test_a_malformed_history_manifest_is_rejected_at_the_boundary(manifest: str) -> None:
    with pytest.raises(ValueError, match="block history"):
        blocks._parse_history(manifest)


def test_a_block_that_does_not_open_with_a_heading_is_refused() -> None:
    with pytest.raises(ValueError, match="opens with its '## heading' line"):
        blocks.BlockBaseline("1. Run `git status`\n", frozenset())
