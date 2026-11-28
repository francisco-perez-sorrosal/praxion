"""Hackathon mode in the project contract: what a project set up in hackathon mode holds beyond the
full contract's core, and so what a promotion to full mode takes away again.

`hackathon_surfaces()` is the entry point. Every row applies in hackathon mode only, so the mode a
project records decides whether it holds them: a later `apply` or `upgrade` keeps the recorded
mode and with it these rows, and `apply --mode full` drops them from the selection, where the
plan removes each one still holding what Praxion wrote.

The rows are the mode's switch (`PRAXION_HACKATHON_MODE` set to `"1"` in the settings), the rules
preset that turns off the conventions a hackathon does without, and the launcher with the two
files it hands `claude` (the system-prompt directive and the session settings). The launcher and
its two files are copied from the templates the mode has shipped since it began, under
`claude/aac-templates/`.

Those templates changed since the mode's first release (the rules preset, the session settings,
the launcher's fenced maintainer header), and the contract history records no past bytes for these
rows, so a copy an earlier release wrote reads as the project's edit, not as stale: upgrade keeps
it and a promotion leaves it behind. Recording them needs `build_contract_history.py` to read
`CreateIfAbsent` rows and `_project_renders.py` to hand their past to the render (TODO, owned by
the contract history).

Surfaces of the mode that this module declares no row for:

- The `## Hackathon Mode` block of `CLAUDE.md` is the `claude-md-hackathon-mode` row of
  `_contract_blocks.py`, which already applies in hackathon mode only.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from _contract_core import SETTINGS_PATH
from _project_surface import (
    CreateIfAbsent,
    JsonSetting,
    Klass,
    Mode,
    Placement,
    Policy,
    Scope,
    SurfaceSpec,
)

HACKATHON_TEMPLATES = "claude/aac-templates"
MODE_SWITCH = JsonSetting(SETTINGS_PATH, "/env/PRAXION_HACKATHON_MODE", "1")
RULES_PRESET_PATH = ".claude/praxion-rules.yaml"
LAUNCHER_PATH = "scripts/praxion-hackathon"
DIRECTIVE_PATH = ".claude/hackathon-directive.md"
SESSION_SETTINGS_PATH = ".claude/hackathon-settings.json"
RELEASE = "0.70.0"

# Each file and the template it is copied from, in the order the mode's setup always wrote them.
HACKATHON_FILES: tuple[tuple[str, str, str], ...] = (
    (
        "hackathon-rules-preset",
        RULES_PRESET_PATH,
        f"{HACKATHON_TEMPLATES}/praxion-rules.hackathon-preset.yaml",
    ),
    ("hackathon-launcher", LAUNCHER_PATH, f"{HACKATHON_TEMPLATES}/praxion-hackathon.sh.tmpl"),
    ("hackathon-directive", DIRECTIVE_PATH, f"{HACKATHON_TEMPLATES}/hackathon-directive.md.tmpl"),
    (
        "hackathon-session-settings",
        SESSION_SETTINGS_PATH,
        f"{HACKATHON_TEMPLATES}/hackathon-settings.json.tmpl",
    ),
)


def hackathon_surfaces() -> tuple[SurfaceSpec, ...]:
    return (
        _row("hackathon-mode-switch", MODE_SWITCH),
        *(
            _row(surface_id, CreateIfAbsent(path, template))
            for surface_id, path, template in HACKATHON_FILES
        ),
    )


def _row(surface_id: str, policy: Policy) -> SurfaceSpec:
    # Hackathon mode is never set up in a sidecar (the answers refuse the pair), so the rows
    # name the one placement the mode has.
    return SurfaceSpec(
        id=surface_id,
        scope=Scope.COMMITTED,
        klass=Klass.MACHINERY,
        policy=policy,
        since=RELEASE,
        changed_in=RELEASE,
        modes=frozenset({Mode.HACKATHON}),
        placements=frozenset({Placement.IN_REPO}),
    )
