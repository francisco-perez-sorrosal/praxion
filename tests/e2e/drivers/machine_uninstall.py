"""Driver for the machine install-then-uninstall journey over a scratch home directory.

The installer runs from a stand-in copy of this checkout's shipped tree (the installer renders
into the checkout it runs from, so it never runs from this one), as `bash install.sh code
--relink`, then `bash install.sh --uninstall --yes [--purge]`, with the sandbox of
`project_lifecycle` (scratch `HOME`, no inherited `CLAUDE*`/`PRAXION_*`/`GIT_*`). `claude` is a
stand-in that records every call; when asked to uninstall or remove the plugin it also records
which Praxion rule links were still in the home at that moment, so the journey can tell whether
the plugin went last. `brew`, `npm` and `launchctl` are stand-ins too, so no journey installs or
removes a tool, or stops an agent, on the machine running it.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from tests.acceptance.drivers import project_lifecycle as lc
from tests.acceptance.drivers.model_routing_move import stand_in_root
from tests.acceptance.drivers.plugin_update import shipped_tree

# Declared user data: kept by a plain uninstall, removed only with --purge.
USER_DATA = (".praxion/", ".phoenix/", ".config/praxion-parallel/")


@dataclass(frozen=True)
class Machine:
    sb: lc.Sandbox
    checkout: Path

    @property
    def home(self) -> Path:
        return self.sb.home


def machine(tmp_path: Path) -> Machine:
    sb = lc.sandbox(tmp_path)
    checkout = stand_in_root(sb.scratch)
    if not (checkout / "install.sh").exists():
        shipped_tree(checkout)
    bin_dir = sb.scratch / "recording-claude"
    bin_dir.mkdir(parents=True, exist_ok=True)
    stand_in = bin_dir / "claude"
    stand_in.write_text(
        "#!/bin/sh\n"
        f'echo "$@" >> "{sb.scratch}/claude-calls.log"\n'
        'case "$*" in *uninstall*|*remove*)\n'
        f'  ls -l "$HOME/.claude/rules" 2>/dev/null | grep -c "{checkout}" '
        f'> "{sb.scratch}/praxion-rule-links-at-plugin-removal"; exit 0;;\n'
        "esac\nexit 1\n"
    )
    stand_in.chmod(0o755)
    # The installers reach the machine's package manager for shared tools (scc); a journey runs
    # on the host's `PATH`, so a stand-in records every call and installs or removes nothing.
    brew = bin_dir / "brew"
    brew.write_text(f'#!/bin/sh\necho "$@" >> "{sb.scratch}/brew-calls.log"\nexit 1\n')
    brew.chmod(0o755)
    # The legacy cleanup asks npm whether an earlier release's global package is there; a stand-in
    # answers that it is not, so the host's npm neither runs nor writes its cache into the home.
    npm = bin_dir / "npm"
    npm.write_text(f'#!/bin/sh\necho "$@" >> "{sb.scratch}/npm-calls.log"\nexit 1\n')
    npm.chmod(0o755)
    # The Phoenix agent is loaded and unloaded by its launchd label, which names the machine's
    # running agent whatever HOME is; a stand-in records the call and touches no agent.
    launchctl = bin_dir / "launchctl"
    launchctl.write_text(f'#!/bin/sh\necho "$@" >> "{sb.scratch}/launchctl-calls.log"\nexit 0\n')
    launchctl.chmod(0o755)
    return Machine(sb.with_env(PATH=f"{bin_dir}{os.pathsep}{sb.env['PATH']}"), checkout)


def install(m: Machine) -> subprocess.CompletedProcess[str]:
    return _installer(m, "code", "--relink", stdin="Y\nY\nY\n")


def uninstall(m: Machine, *args: str) -> subprocess.CompletedProcess[str]:
    return _installer(m, "--uninstall", "--yes", *args, stdin="")


def _installer(m: Machine, *args: str, stdin: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(m.checkout / "install.sh"), *args],
        input=stdin,
        cwd=m.sb.scratch,
        env=m.sb.env,
        capture_output=True,
        text=True,
        timeout=900,
    )


def home_state(m: Machine) -> dict[str, str]:
    """Every path under the home with its bytes' text or link target."""
    state = {}
    for path in sorted(m.home.rglob("*")):
        key = path.relative_to(m.home).as_posix()
        if path.is_symlink():
            state[key] = "-> " + os.readlink(path)
        elif path.is_file():
            state[key] = path.read_text(encoding="utf-8", errors="replace")
    return state


def changed_paths(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def is_user_data(relative: str) -> bool:
    return relative.startswith(USER_DATA)


def plugin_removal_calls(m: Machine, since: int) -> list[str]:
    calls = lc.claude_calls(m.sb)[since:]
    return [c for c in calls if "uninstall" in c or "remove" in c]


def praxion_rule_links_when_the_plugin_was_removed(m: Machine) -> int | None:
    record = m.sb.scratch / "praxion-rule-links-at-plugin-removal"
    return int(record.read_text().strip() or 0) if record.exists() else None
