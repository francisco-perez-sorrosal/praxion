"""The local machinery of the project contract: what Praxion keeps in one clone and never commits.

`machinery_surfaces()` is the one entry point. Every row is local scope, so a fresh clone of a
managed repository lacks them all until `apply` installs them, and installing them changes no file
the repository commits.

Nothing here pins a versioned plugin path. The git hooks and the merge driver go through the
`praxion-run` shim, which finds Praxion's scripts when it runs: a plugin update never stales this
machinery. The finalize hooks are one three-line template, copied to each hook name; each hands
its own name to the dispatcher in `PRAXION_HOOK_NAME`, because the dispatcher is no longer run
through a symlink named for the hook.

Checklist: `scripts/git-finalize-hook.sh` must read `PRAXION_HOOK_NAME` (falling back to its own
basename, which is how a project onboarded before the shim still dispatches).

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from typing import Any

from _contract_core import ORIGINAL_VERSION
from _contract_version import CONTRACT_VERSION
from _project_surface import (
    GitConfig,
    HookSlot,
    Klass,
    Link,
    Placement,
    Policy,
    Scope,
    SurfaceSpec,
)

HOOK_TEMPLATES = "claude/project-contract/templates/hooks"
SHIM_TEMPLATE = f"{HOOK_TEMPLATES}/praxion-run.sh"
FINALIZE_HOOK_TEMPLATE = f"{HOOK_TEMPLATES}/finalize-hook.sh"
# The hook files are copied by name, not through a policy, so no row names them: the contract's
# digest reads them from here.
MACHINERY_TEMPLATES = (SHIM_TEMPLATE, FINALIZE_HOOK_TEMPLATE)

SHIM_NAME = "praxion-run"
PRE_COMMIT_HOOK_NAME = "pre-commit"
FINALIZE_HOOK_NAMES = ("post-merge", "post-commit", "post-checkout", "post-rewrite")

MERGE_DRIVER_KEY = "merge.observations-jsonl.driver"
# The writer renders the placeholder with this clone's shim path; git runs the value through a
# shell, so the path is quoted.
SHIM_PATH_PLACEHOLDER = "{{PRAXION_RUN}}"
MERGE_DRIVER_VALUE_TEMPLATE = f'"{SHIM_PATH_PLACEHOLDER}" merge_driver_observations.py %O %A %B'

# (id, path, target): the shadows `praxion-sidecar init` projects by default. The targets are
# relative, so each resolves inside its own checkout.
SIDECAR_LINKS = (
    ("sidecar-link-ai-state", ".ai-state", ".praxion-state/.ai-state"),
    ("sidecar-link-claude-local", "CLAUDE.local.md", ".praxion-state/CLAUDE.local.md"),
    (
        "sidecar-link-settings-local",
        ".claude/settings.local.json",
        "../.praxion-state/settings.local.json",
    ),
)


def machinery_surfaces() -> tuple[SurfaceSpec, ...]:
    return (
        *_hook_rows(),
        _merge_driver_row(),
        *_sidecar_link_rows(),
    )


def _hook_rows() -> tuple[SurfaceSpec, ...]:
    hook_names = (PRE_COMMIT_HOOK_NAME, *FINALIZE_HOOK_NAMES)
    return (
        # The shim is a row of its own: a hook whose shim is gone fails at run time, so a clone
        # missing it must read as missing local machinery.
        _local_spec(
            "hook-shim",
            HookSlot(SHIM_NAME),
            since=CONTRACT_VERSION,
            changed_in=CONTRACT_VERSION,
        ),
        *(
            _local_spec(f"hook-{name}", HookSlot(name), changed_in=CONTRACT_VERSION)
            for name in hook_names
        ),
    )


def _merge_driver_row() -> SurfaceSpec:
    return _local_spec(
        "merge-driver",
        GitConfig(MERGE_DRIVER_KEY, MERGE_DRIVER_VALUE_TEMPLATE),
        changed_in=CONTRACT_VERSION,
    )


def _sidecar_link_rows() -> tuple[SurfaceSpec, ...]:
    return tuple(
        _local_spec(
            surface_id,
            Link(path, target),
            placements=frozenset({Placement.SIDECAR}),
        )
        for surface_id, path, target in SIDECAR_LINKS
    )


def _local_spec(surface_id: str, policy: Policy, **overrides: Any) -> SurfaceSpec:
    fields = {
        "id": surface_id,
        "scope": Scope.LOCAL,
        "klass": Klass.MACHINERY,
        "policy": policy,
        "since": ORIGINAL_VERSION,
        "changed_in": ORIGINAL_VERSION,
        **overrides,
    }
    return SurfaceSpec(**fields)
