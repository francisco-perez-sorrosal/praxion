"""The `obsidian` capability of the project contract: what a repository that doubles as an Obsidian
vault needs so vault tooling cannot corrupt project links or reach the dangerous `obsidian`
subcommands.

`obsidian_surfaces(plugin_root)` is the one entry point. The ignore block and the deny entries are
built from their templates' text, so the lines and entries Praxion ships have one source. The
block keeps the heading `# Obsidian` an earlier onboarding wrote, so a project onboarded then
already holds it.

The link-safety file is a `CreateIfAbsent`, written whole: the contract has no policy that merges
two keys into a JSON object, so a vault that already holds its own `.obsidian/app.json` reads
`foreign` and is never rewritten. Applying leaves the file to its owner, and the keys are the
team's to pin by hand.

The two probes an installation depends on, the `claude` CLI and the marketplace plugin, are
`External` rows: reported, never planned. Both are installed on the operator's machine by
`install.sh code`, never in a project.

Surfaces of the contract that this module declares no row for:

- The `CLAUDE.md` block is the `claude-md-obsidian-integration` row of `_contract_blocks.py`,
  which already carries this capability.
- The observability toggle (`PRAXION_DISABLE_OBSERVABILITY`) has no row. Observability is on
  without the key, and the core settings row retires the `"0"` an earlier release wrote. The
  opposite case, `"1"` written for a project that chose `--without observability`, is a scalar
  setting present only when a capability is absent, and no policy says that.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import json
from pathlib import Path

from _contract_core import SETTINGS_PATH, commented_block
from _project_surface import (
    EVERY_PLACEMENT,
    Capability,
    CreateIfAbsent,
    EnsureLines,
    External,
    JsonEntries,
    Klass,
    Placement,
    Policy,
    Scope,
    SurfaceSpec,
)

OBSIDIAN_TEMPLATES = "claude/project-contract/templates/obsidian"
IGNORE_TEMPLATE = f"{OBSIDIAN_TEMPLATES}/gitignore-block.txt.tmpl"
LINK_SAFETY_TEMPLATE = f"{OBSIDIAN_TEMPLATES}/app.json.tmpl"
DENY_TEMPLATE = f"{OBSIDIAN_TEMPLATES}/settings-deny.json.tmpl"
LINK_SAFETY_PATH = ".obsidian/app.json"
DENY_POINTER = "/permissions/deny"
PLUGIN_INSTALLER = "install.sh code"
RELEASE = "0.70.0"


def obsidian_surfaces(plugin_root: Path) -> tuple[SurfaceSpec, ...]:
    ignore_text = (plugin_root / IGNORE_TEMPLATE).read_text(encoding="utf-8")
    deny_text = (plugin_root / DENY_TEMPLATE).read_text(encoding="utf-8")
    return (
        _ignore_row(ignore_text),
        _row(
            "obsidian-link-safety",
            Klass.ASSET,
            CreateIfAbsent(LINK_SAFETY_PATH, LINK_SAFETY_TEMPLATE),
        ),
        _deny_row(deny_text),
        # Each is a surface of the operator's machine, not of the project.
        _row(
            "obsidian-claude-cli",
            Klass.MACHINERY,
            External("claude"),
            scope=Scope.OUTSIDE,
        ),
        _row(
            "obsidian-skills-plugin",
            Klass.MACHINERY,
            External(PLUGIN_INSTALLER),
            scope=Scope.OUTSIDE,
        ),
    )


def _ignore_row(template_text: str) -> SurfaceSpec:
    heading, lines = commented_block(template_text)
    # Under sidecar placement the tracked ignore file stays untouched, as for the core block.
    return _row(
        "obsidian-gitignore",
        Klass.MACHINERY,
        EnsureLines(".gitignore", heading, lines, retired=()),
        placements=frozenset({Placement.IN_REPO}),
    )


def _deny_row(template_text: str) -> SurfaceSpec:
    entries = tuple(json.loads(template_text)["permissions"]["deny"])
    return _row(
        "obsidian-settings-deny",
        Klass.MACHINERY,
        JsonEntries(SETTINGS_PATH, DENY_POINTER, entries, retired=()),
    )


def _row(
    surface_id: str,
    klass: Klass,
    policy: Policy,
    *,
    scope: Scope = Scope.COMMITTED,
    placements: frozenset[Placement] = EVERY_PLACEMENT,
) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=scope,
        klass=klass,
        policy=policy,
        since=RELEASE,
        changed_in=RELEASE,
        capability=Capability.OBSIDIAN,
        placements=placements,
    )
