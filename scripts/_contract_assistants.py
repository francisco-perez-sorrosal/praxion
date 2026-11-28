"""The `codex` and `cursor` capabilities of the project contract: what a project that other
assistants work in gets from Praxion, each set up by that assistant's own installer.

`assistants_surfaces()` is the one entry point. Each capability is one `External` row naming its
installer's install, uninstall and check commands, so `praxion-project` never writes, plans or
judges these files; it reports them from the check and hands `apply` and `remove` to the
installer. One row per installer, not per file, because each installer sets up and takes away
its files together:

- `codex`: `install_codex.sh` compiles `AGENTS.md` from the project's `AGENTS.md.tmpl` (which it
  seeds when absent) and lays the native adapter under `.codex/` and `.agents/`; its uninstall
  removes the adapter and the compiled `AGENTS.md`.
- `cursor`: `install_cursor.sh` lays `.cursor/` (rules, skills, the MCP config); its uninstall
  removes the links into Praxion and the `mcp.json` it wrote, and puts back any original the
  install kept beside them.

Both are reached through `install.sh`, the entry point a person already uses for them.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from _project_surface import PROJECT, Capability, External, Klass, Scope, SurfaceSpec

RELEASE = "0.70.0"


def assistants_surfaces() -> tuple[SurfaceSpec, ...]:
    return (
        _installed_by("codex", Capability.CODEX),
        _installed_by("cursor", Capability.CURSOR),
    )


def _installed_by(target: str, capability: Capability) -> SurfaceSpec:
    command = f"install.sh {target} {PROJECT}"
    return SurfaceSpec(
        id=target,
        scope=Scope.COMMITTED,
        klass=Klass.MACHINERY,
        policy=External(
            installer=command, uninstaller=f"{command} --uninstall", check=f"{command} --check"
        ),
        since=RELEASE,
        changed_in=RELEASE,
        capability=capability,
    )
