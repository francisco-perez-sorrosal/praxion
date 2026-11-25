"""The `ml` capability of the project contract: the scaffold a model-training project needs before
its first experiment run.

`ml_surfaces(plugin_root)` is the one entry point. The checkpoint ignore block is built from its
template's text, so the lines Praxion ships have one source. The other rows are `Seed`s copied
whole from `claude/project-contract/templates/ml/`: an experiment's README, the GPU budget and the
`program.md` meta-prompt are the project's to fill in, so after the first write only their
presence is judged and a project's own edit is never read as drift.

The budget file is written declared-later (`0`), where the interview this replaces asked for a
number: a plan is the same bytes wherever it is computed, so no row waits on an answer. The
operational-modes callout the interview printed is no surface, and the tool has no place to say it.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from pathlib import Path

from _contract_core import commented_block
from _project_surface import (
    EVERY_PLACEMENT,
    Capability,
    EnsureLines,
    Klass,
    Placement,
    Scope,
    Seed,
    SurfaceSpec,
)

ML_TEMPLATES = "claude/project-contract/templates/ml"
CHECKPOINT_IGNORE_TEMPLATE = f"{ML_TEMPLATES}/gitignore-block.txt.tmpl"
RELEASE = "0.70.0"

# (id, klass, path in the project, template)
SEEDED_FILES = (
    (
        "ml-experiments-readme",
        Klass.RECORD,
        ".ai-state/experiments/README.md",
        "experiments-README.md.tmpl",
    ),
    ("ml-gpu-budget", Klass.RECORD, ".ai-state/gpu_budget.yaml", "gpu_budget.yaml.tmpl"),
    ("ml-program", Klass.ASSET, "program.md", "program.md.tmpl"),
)


def ml_surfaces(plugin_root: Path) -> tuple[SurfaceSpec, ...]:
    checkpoint_text = (plugin_root / CHECKPOINT_IGNORE_TEMPLATE).read_text(encoding="utf-8")
    return (
        *(
            _row(surface_id, klass, Seed(path, f"{ML_TEMPLATES}/{template}"))
            for surface_id, klass, path, template in SEEDED_FILES
        ),
        _checkpoint_ignore_row(checkpoint_text),
    )


def _checkpoint_ignore_row(template_text: str) -> SurfaceSpec:
    heading, lines = commented_block(template_text)
    # Under sidecar placement the tracked ignore file stays untouched, as for the core block.
    return _row(
        "ml-checkpoint-gitignore",
        Klass.MACHINERY,
        EnsureLines(".gitignore", heading, lines, retired=()),
        placements=frozenset({Placement.IN_REPO}),
    )


def _row(
    surface_id: str,
    klass: Klass,
    policy: Seed | EnsureLines,
    *,
    placements: frozenset[Placement] = EVERY_PLACEMENT,
) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=Scope.COMMITTED,
        klass=klass,
        policy=policy,
        since=RELEASE,
        changed_in=RELEASE,
        capability=Capability.ML,
        placements=placements,
    )
