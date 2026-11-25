"""What the installed plugin writes for each surface, in the form the snapshot reads the live surface
in: the single place a template's bytes become the digests a classification compares against.

A baseline the stamp records and a live file are therefore never hashed two ways. Every row judged
against bytes gets a `Render`; a block holding per-project text gets `PresenceOnly`; the rest (a
record seeded once, lines, entries, links) are judged without one.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from _contract_blocks import BlockBaseline, block_baselines, row_id
from _contract_machinery import (
    FINALIZE_HOOK_TEMPLATE,
    MERGE_DRIVER_KEY,
    SHIM_NAME,
    SHIM_PATH_PLACEHOLDER,
    SHIM_TEMPLATE,
)
from _hook_composition import COMPOSED_SLOT, PRECOMMIT_STEP_TEMPLATE, compose
from _project_classify import Expected, PresenceOnly, Render
from _project_contract import Contract
from _project_snapshot import (
    block_digest,
    bytes_digest,
    declared_region,
    text_digest,
)
from _project_surface import (
    CreateIfAbsent,
    GitConfig,
    HookSlot,
    ManagedBlock,
    ManagedHeader,
    SurfaceSpec,
)

# Each block a project holds with per-project text filled in (`<layout>`, `<sidecar-id>`) can only
# be judged by its presence. Cross-file obligation: a block with a placeholder gets its slug here.
PRESENCE_ONLY_ROWS = frozenset({row_id("testing"), row_id("sidecar-placement")})


def build_renders(
    contract: Contract, plugin_root: Path, hooks_directory: Path
) -> Mapping[str, Expected]:
    """A render for every row judged against bytes, in the form the snapshot reads the live
    surface in, so a baseline the stamp records and a live file are never hashed two ways."""
    blocks = block_baselines(plugin_root)
    renders: dict[str, Expected] = {}
    for spec in contract.surfaces:
        render = _render_of(spec, plugin_root, blocks, hooks_directory)
        if render is not None:
            renders[spec.id] = render
    return renders


def _render_of(
    spec: SurfaceSpec, plugin_root: Path, blocks: Mapping[str, BlockBaseline], hooks_directory: Path
) -> Expected | None:
    policy = spec.policy
    if isinstance(policy, CreateIfAbsent):
        return Render(bytes_digest(_template(plugin_root, policy.template)))
    if isinstance(policy, ManagedBlock):
        if spec.id in PRESENCE_ONLY_ROWS:
            return PresenceOnly()
        baseline = blocks[spec.id]
        digest = block_digest(baseline.current_text, policy.fence_id)
        if digest is None:
            raise ValueError(f"template {policy.template} lacks its heading {policy.fence_id!r}")
        return Render(digest, baseline.past_hashes)
    if isinstance(policy, ManagedHeader):
        text = _template(plugin_root, policy.template).decode("utf-8")
        region = declared_region(text, policy.region)
        if region is None:
            raise ValueError(f"template {policy.template} lacks its region {policy.region!r}")
        return Render(text_digest(region))
    if isinstance(policy, HookSlot):
        return Render(bytes_digest(_hook_bytes(policy.name, plugin_root)))
    if isinstance(policy, GitConfig):
        return Render(_merge_driver_value(policy, hooks_directory))
    return None


def _template(plugin_root: Path, relative: str) -> bytes:
    return (plugin_root / relative).read_bytes()


def _hook_bytes(name: str, plugin_root: Path) -> bytes:
    if name == SHIM_NAME:
        return _template(plugin_root, SHIM_TEMPLATE)
    if name == COMPOSED_SLOT:
        base = _template(plugin_root, f"scripts/assets/{PRECOMMIT_STEP_TEMPLATE}")
        # No capability contributes a block to the commit gate yet; each arrives with its row.
        return compose(COMPOSED_SLOT, base.decode("utf-8"), {})
    return _template(plugin_root, FINALIZE_HOOK_TEMPLATE)


def _merge_driver_value(policy: GitConfig, hooks_directory: Path) -> str:
    """The driver line with this clone's own shim path, since a bare `praxion-run` is on no
    `PATH` and a linked worktree has no `.git/hooks/` of its own."""
    if policy.key != MERGE_DRIVER_KEY:
        raise ValueError(f"no value is known for git setting {policy.key}")
    return policy.value_template.replace(SHIM_PATH_PLACEHOLDER, str(hooks_directory / SHIM_NAME))
