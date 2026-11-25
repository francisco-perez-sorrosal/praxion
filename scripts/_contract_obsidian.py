"""The `obsidian` and `observability` capabilities of the project contract: what a repository that
doubles as an Obsidian vault needs so vault tooling cannot corrupt project links or reach the
dangerous `obsidian` subcommands, and the one setting that turns observability off.

`obsidian_surfaces(plugin_root)` and `observability_surfaces()` are the entry points. The ignore
block, the link-safety keys and the deny entries are built from their templates' text, so what
Praxion ships has one source. The block keeps the heading `# Obsidian` an earlier onboarding
wrote, so a project onboarded then already holds it.

Each link-safety key of `.obsidian/app.json` is a `JsonSetting` row of its own, so a vault
Obsidian has already filled with its own keys still gets both, and a key the team set otherwise
is kept and reported.

The two probes an installation depends on, the `claude` CLI and the marketplace plugin, are
`External` rows: reported, never planned. Both are installed on the operator's machine by
`install.sh code`, never in a project.

Surfaces of the contract that this module declares no row for:

- The `CLAUDE.md` block is the `claude-md-obsidian-integration` row of `_contract_blocks.py`,
  which already carries this capability.

Observability is on without any key in the project, so the capability's one row is the opt-out:
`PRAXION_DISABLE_OBSERVABILITY` set to `"1"` in the settings, applied while the capability is not
chosen. The core settings row retires the `"0"` an earlier release wrote. Choosing the capability
again does not yet take the `"1"` away: a plan acts only on the rows the answers select, and
taking back a row that stopped applying is the removal work's (TODO, owned by `remove`).

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import json
from pathlib import Path

from _contract_core import SETTINGS_PATH, commented_block
from _project_surface import (
    EVERY_PLACEMENT,
    Capability,
    Condition,
    EnsureLines,
    External,
    JsonEntries,
    JsonSetting,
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
OBSERVABILITY_OPT_OUT = JsonSetting(SETTINGS_PATH, "/env/PRAXION_DISABLE_OBSERVABILITY", "1")
DENY_POINTER = "/permissions/deny"
PLUGIN_INSTALLER = "install.sh code"
RELEASE = "0.70.0"


def obsidian_surfaces(plugin_root: Path) -> tuple[SurfaceSpec, ...]:
    ignore_text = (plugin_root / IGNORE_TEMPLATE).read_text(encoding="utf-8")
    link_safety_text = (plugin_root / LINK_SAFETY_TEMPLATE).read_text(encoding="utf-8")
    deny_text = (plugin_root / DENY_TEMPLATE).read_text(encoding="utf-8")
    return (
        _ignore_row(ignore_text),
        *_link_safety_rows(link_safety_text),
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


def observability_surfaces() -> tuple[SurfaceSpec, ...]:
    """The `observability` capability's rows: the opt-out, applied while it is not chosen."""
    return (
        SurfaceSpec(
            id="observability-opt-out",
            scope=Scope.COMMITTED,
            klass=Klass.MACHINERY,
            policy=OBSERVABILITY_OPT_OUT,
            since=RELEASE,
            changed_in=RELEASE,
            capability=Capability.OBSERVABILITY,
            when=Condition.NOT_CHOSEN,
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


def _link_safety_rows(template_text: str) -> tuple[SurfaceSpec, ...]:
    settings = json.loads(template_text)
    return tuple(
        _row(
            f"obsidian-link-safety-{key}",
            Klass.ASSET,
            JsonSetting(LINK_SAFETY_PATH, f"/{key}", value),
        )
        for key, value in settings.items()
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
