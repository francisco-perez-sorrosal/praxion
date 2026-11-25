"""The `arch` capability of the project contract: Praxion's part of the commit gate of a project
that keeps an architecture model.

`arch_surfaces()` is the one entry point for the row and `commit_gate_blocks(text)` reads the block
body the commit gate carries for it. The architecture baseline itself, `.ai-state/DESIGN.md` and
`docs/architecture.md`, is written by a model per project, so it is no surface: a project is
current with it absent. The diagram kit is no surface here either: it installs only beside no
other model (a second style kit beside an existing one breaks that model), and a row cannot say so.

The block runs inside the composed pre-commit, after the base checks, so it may use what the
base set (`REPO_ROOT`, `PLUGIN_ROOT`, `STAGED`, `gate_did_not_run`). It stays silent unless a
staged file is the model or one of its two documents, and never skips a missing checker silently.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

from _contract_machinery import PRE_COMMIT_HOOK_NAME
from _contract_version import CONTRACT_VERSION
from _project_surface import Capability, HookBlock, Klass, Scope, SurfaceSpec

ARCH_TEMPLATES = "claude/project-contract/templates/arch/templates.json"
ARCH_BLOCK_KEY = "commit-gate-block"


def arch_surfaces() -> tuple[SurfaceSpec, ...]:
    return (
        SurfaceSpec(
            id="hook-pre-commit-arch",
            scope=Scope.LOCAL,
            klass=Klass.MACHINERY,
            policy=HookBlock(PRE_COMMIT_HOOK_NAME, Capability.ARCH.value),
            since=CONTRACT_VERSION,
            changed_in=CONTRACT_VERSION,
            capability=Capability.ARCH,
        ),
    )


def commit_gate_blocks(templates_text: str) -> Mapping[str, str]:
    """Each commit-gate block body of this capability, by the capability's name."""
    lines = json.loads(templates_text).get(ARCH_BLOCK_KEY)
    if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
        raise ValueError(f"{ARCH_TEMPLATES} holds no list of lines under {ARCH_BLOCK_KEY!r}")
    return {Capability.ARCH.value: "\n".join(lines) + "\n"}
