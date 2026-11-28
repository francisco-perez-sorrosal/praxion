"""The use stage for this clone's machinery: carry out the local actions of a `Plan` through the
hook writer.

`apply_local(plan, rows, root, plugin_root, block_bodies)` installs the hooks, the commit gate
composed from the project's chosen capabilities and the merge driver by handing them to
`install_git_hooks.install_or_heal`, the one writer of those surfaces, naming only the hook slots
the selected rows name. It never writes a committed file or the stamp: `apply_committed` owns
those, and what a clone has locally is read from markers in the snapshot, never from the stamp.

The hook writer is idempotent and renders the whole set each time, so one call stands for every
hook, hook-block and git-config action of the plan; a plan with none of them makes no call at all.
Links (the sidecar's shadows) and the sidecar's ignore entries are not the hook writer's surface:
`_project_sidecar.set_up_sidecar` brings them about, before any committed file is written.

`remove_local(plan, rows, root, plugin_root)` is the writer's other direction: the same call
stands for every hook, hook-block and git-config removal of a removal plan. The hooks directory
ends as it was found: a hook Praxion replaced is put back from its `.pre-praxion` copy, and a
hook chained under another manager is unchained.

Checklist: the capability set handed to the writer is the project's full set. A call that omits a
chosen capability makes the writer rewrite the commit gate without its block.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from _contract_machinery import SHIM_NAME
from _hook_composition import COMPOSED_SLOT
from _project_plan import Action, ActionVerb, Plan, PlanRefused
from _project_surface import GitConfig, HookBlock, HookSlot, Scope, SurfaceSpec
from install_git_hooks import install_or_heal, uninstall

# Surfaces the hook writer installs; a `Link` is the sidecar's.
_HOOK_WRITER_POLICIES = (HookSlot, HookBlock, GitConfig)


def refuse_held_shim(plan: Plan, rows: Iterable[SurfaceSpec]) -> None:
    """Refuse, before anything is written, a run whose hook writer would put the shim over
    something that is not Praxion's: the writer overwrites a file there and fails on a directory,
    and the plan holds the place instead of chaining it, since git never runs the shim."""
    specs = {spec.id: spec for spec in rows}
    held = tuple(
        action.path
        for action in plan.actions
        if action.verb is ActionVerb.UNTOUCHED and _is_shim(specs.get(action.surface_id))
    )
    if held and any(_needs_hook_writer(action, specs) for action in plan.actions):
        raise PlanRefused(
            "shim-held",
            f"{held[0]} holds something that is not Praxion's run-time shim.",
            "Praxion's hooks and merge driver run through it, and installing them would "
            "overwrite it.",
            "move it aside, then: praxion-project apply",
            paths=held,
        )


def _is_shim(spec: SurfaceSpec | None) -> bool:
    return spec is not None and isinstance(spec.policy, HookSlot) and spec.policy.name == SHIM_NAME


def apply_local(
    plan: Plan,
    rows: Iterable[SurfaceSpec],
    root: Path,
    plugin_root: Path,
    block_bodies: Mapping[str, str],
) -> tuple[str, ...]:
    """Install this clone's machinery when `plan` calls for any; the writer's own report, empty
    when nothing was called for. `rows` are the rows the project's answers select and
    `block_bodies` holds one commit-gate block body per capability the contract can name."""
    selected = tuple(rows)
    specs = {spec.id: spec for spec in selected}
    if not any(_needs_hook_writer(action, specs) for action in plan.actions):
        return ()
    result = install_or_heal(
        root,
        "install",
        plugin_root,
        chosen_blocks(selected, block_bodies),
        hook_names=_chosen_hook_names(selected),
    )
    if result.refused:
        raise PlanRefused(
            "hooks-refused",
            f"the git hooks cannot be installed here ({result.reason}).",
            "Praxion's checks would never run on a commit.",
            "fix core.hooksPath, then: praxion-project apply --local-only",
        )
    return tuple(result.messages)


def remove_local(
    plan: Plan, rows: Iterable[SurfaceSpec], root: Path, plugin_root: Path
) -> tuple[str, ...]:
    """Take this clone's hooks, commit gate, shim and merge driver away when `plan` calls for any;
    the writer's own report, empty when nothing was called for. Only the hook slots `rows` name
    are looked at: a slot no row names is another manager's."""
    selected = tuple(rows)
    specs = {spec.id: spec for spec in selected}
    if not any(_needs_hook_writer(action, specs) for action in plan.actions):
        return ()
    return tuple(uninstall(root, plugin_root, _chosen_hook_names(selected)).messages)


def chosen_blocks(rows: Iterable[SurfaceSpec], block_bodies: Mapping[str, str]) -> dict[str, str]:
    """The commit gate's block body of each capability a selected row names."""
    blocks: dict[str, str] = {}
    for spec in rows:
        policy = spec.policy
        if not isinstance(policy, HookBlock):
            continue
        if policy.slot != COMPOSED_SLOT:
            raise ValueError(f"surface {spec.id} names {policy.slot}, which takes no blocks")
        if policy.capability_block not in block_bodies:
            raise ValueError(f"no block body for capability {policy.capability_block!r}")
        blocks[policy.capability_block] = block_bodies[policy.capability_block]
    return blocks


def _chosen_hook_names(rows: Iterable[SurfaceSpec]) -> frozenset[str]:
    """The hook slots a selected row names: a slot no row names is another manager's."""
    return frozenset(spec.policy.name for spec in rows if isinstance(spec.policy, HookSlot))


def _needs_hook_writer(action: Action, specs: Mapping[str, SurfaceSpec]) -> bool:
    spec = specs.get(action.surface_id)
    return (
        spec is not None
        and action.scope is Scope.LOCAL
        and action.writes
        and isinstance(spec.policy, _HOOK_WRITER_POLICIES)
    )
