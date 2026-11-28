"""The machine uninstall removes what the install put in the home and nothing else.

A link is Praxion's only when it points into a Praxion tree; a link pointing elsewhere, a file the
install backed up beside its link (`<path>.pre-praxion`) and the entries of `settings.json` the
person owns are theirs. What the install replaced comes back from its backup, Praxion's own
services go through their own uninstallers, and a shared tool the install may have added (the
Obsidian plugin, the plugin marketplace, scc) is removed only after a typed yes, asked separately
for each: `--yes` accepts what Praxion owns and never answers for those.

Each scenario installs from a stand-in copy of the shipped tree into a scratch `HOME` under
`tmp_path`, then runs `install_claude.sh code --uninstall` from that copy. `claude`, `launchctl`
and the dashboard's platform check are stand-ins, so no run reaches the machine's own home,
launchd or plugin registry.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc
from tests.e2e.drivers import machine_uninstall as mu

BACKUP_SUFFIX = ".pre-praxion"
HAND_WRITTEN = b"# my own instructions\n\xe2\x9c\x93 bytes that must survive\n"
A_RULE = "swe/coding-style.md"
A_SCRIPT = "praxion-project"
PLUGIN_GRANT = "~/.claude/plugins/**"
OBSIDIAN_PLUGIN = "obsidian@obsidian-skills"
PLUGIN_REMOVAL = "plugin uninstall praxion"
OBSIDIAN_REMOVAL = f"plugin uninstall {OBSIDIAN_PLUGIN} --yes"
MARKETPLACE_REMOVAL = "plugin marketplace remove bit-agora"


@pytest.fixture
def m(tmp_path: Path) -> mu.Machine:
    assert tmp_path.is_dir()
    machine = mu.machine(tmp_path)
    assert machine.home.is_relative_to(tmp_path), "the installer must get a scratch home"
    return machine


@pytest.fixture
def installed(m) -> mu.Machine:
    result = mu.install(m)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    return m


def _uninstall(m: mu.Machine, stdin: str = "", **env: str) -> subprocess.CompletedProcess[str]:
    """Runs the uninstall with `--yes`, the answer to its one question about what Praxion owns."""
    assert m.home.is_relative_to(m.sb.scratch), "the uninstall must get a scratch home"
    return subprocess.run(
        ["bash", str(m.checkout / "install_claude.sh"), "code", "--uninstall", "--yes"],
        input=stdin,
        cwd=m.sb.scratch,
        env={**m.sb.env, **env},
        capture_output=True,
        text=True,
        timeout=300,
    )


def _own_file(path: Path, content: bytes = HAND_WRITTEN) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _foreign_target(tmp_path: Path, name: str) -> Path:
    return _own_file(tmp_path / "team" / name, b"# not Praxion's\n")


def _with_shared_tools(m: mu.Machine) -> mu.Machine:
    """Marks the marketplace as registered and has `claude plugin list` show the Obsidian plugin."""
    known = m.home / ".claude" / "plugins" / "known_marketplaces.json"
    _own_file(known, b'{"bit-agora": {}}\n')
    bin_dir = m.sb.scratch / "claude-with-obsidian"
    bin_dir.mkdir()
    stub = bin_dir / "claude"
    stub.write_text(
        "#!/bin/sh\n"
        f'echo "$@" >> "{m.sb.scratch}/claude-calls.log"\n'
        f'[ "$*" = "plugin list" ] && echo "{OBSIDIAN_PLUGIN}"\n'
        "exit 0\n"
    )
    stub.chmod(0o755)
    return mu.Machine(m.sb.with_env(PATH=f"{bin_dir}{os.pathsep}{m.sb.env['PATH']}"), m.checkout)


def _removal_calls(m: mu.Machine, since: int) -> list[str]:
    return lc.claude_calls(m.sb)[since:]


def _shared_tool_removals(m: mu.Machine, since: int) -> list[str]:
    """Removal calls other than the plugin's own, which the uninstall always ends with."""
    return [
        c
        for c in _removal_calls(m, since)
        if ("uninstall" in c or "remove" in c) and c != PLUGIN_REMOVAL
    ]


def test_a_rule_link_pointing_outside_praxion_is_kept_and_praxions_own_go(installed, tmp_path):
    foreign = installed.home / ".claude" / "rules" / "team-rule.md"
    foreign.symlink_to(_foreign_target(tmp_path, "team-rule.md"))

    result = _uninstall(installed)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert foreign.is_symlink()
    assert "team-rule.md" in result.stdout
    assert not (installed.home / ".claude" / "rules" / A_RULE).exists()


def test_a_script_link_pointing_outside_praxion_is_kept(installed, tmp_path):
    foreign = installed.home / ".local" / "bin" / A_SCRIPT
    foreign.unlink()
    foreign.symlink_to(_foreign_target(tmp_path, A_SCRIPT))

    result = _uninstall(installed)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert foreign.is_symlink()
    assert foreign.resolve() == (tmp_path / "team" / A_SCRIPT).resolve()


def test_a_script_the_person_replaced_with_a_file_is_kept_and_named(installed):
    own = installed.home / ".local" / "bin" / A_SCRIPT
    own.unlink()
    _own_file(own)

    result = _uninstall(installed)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert own.read_bytes() == HAND_WRITTEN
    assert f"Kept {A_SCRIPT} in ~/.local/bin/: it is not a link" in result.stdout


def test_a_rule_file_the_install_backed_up_comes_back_byte_identical(m, tmp_path):
    rule = _own_file(m.home / ".claude" / "rules" / A_RULE)
    assert mu.install(m).returncode == 0

    result = _uninstall(m)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert not rule.is_symlink()
    assert rule.read_bytes() == HAND_WRITTEN
    assert not rule.with_name(rule.name + BACKUP_SUFFIX).exists()


def test_a_link_the_install_backed_up_comes_back_as_the_same_link(m, tmp_path):
    dotfile = _own_file(tmp_path / "dotfiles" / "claude.md")
    link = m.home / ".claude" / "CLAUDE.md"
    link.parent.mkdir(parents=True)
    link.symlink_to(dotfile)
    assert mu.install(m).returncode == 0

    result = _uninstall(m)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert link.is_symlink()
    assert link.resolve() == dotfile.resolve()
    assert not link.with_name("CLAUDE.md" + BACKUP_SUFFIX).is_symlink()


def test_the_plugin_access_grant_goes_and_the_persons_own_settings_stay(installed):
    settings = installed.home / ".claude" / "settings.json"
    persons = {
        "theme": "dark",
        "permissions": {
            "additionalDirectories": ["~/notes/**", PLUGIN_GRANT],
            "allow": ["Bash(ls)"],
        },
    }
    settings.write_text(json.dumps(persons))

    result = _uninstall(installed)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert json.loads(settings.read_text()) == {
        "theme": "dark",
        "permissions": {"additionalDirectories": ["~/notes/**"], "allow": ["Bash(ls)"]},
    }


def test_the_grant_the_uninstall_removes_is_the_one_the_install_adds():
    install_script = (Path(__file__).resolve().parents[1] / "install_claude.sh").read_text()

    assert f'entry = "{PLUGIN_GRANT}"' in install_script


def test_a_settings_file_holding_only_the_grant_loses_the_emptied_containers(installed):
    settings = installed.home / ".claude" / "settings.json"
    settings.write_text(json.dumps({"permissions": {"additionalDirectories": [PLUGIN_GRANT]}}))

    _uninstall(installed)

    assert json.loads(settings.read_text()) == {}


def test_a_settings_file_that_is_not_json_is_left_as_it_was(installed):
    settings = _own_file(installed.home / ".claude" / "settings.json", b"{ not json")

    result = _uninstall(installed)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert settings.read_bytes() == b"{ not json"


def test_shared_tools_are_kept_without_a_yes(installed):
    machine = _with_shared_tools(installed)
    calls_before = len(lc.claude_calls(machine.sb))

    result = _uninstall(machine)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert _shared_tool_removals(machine, calls_before) == []


def test_each_shared_tool_is_asked_separately(installed):
    machine = _with_shared_tools(installed)
    calls_before = len(lc.claude_calls(machine.sb))

    result = _uninstall(machine, stdin="y\nn\n")

    calls = _removal_calls(machine, calls_before)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert OBSIDIAN_REMOVAL in calls
    assert MARKETPLACE_REMOVAL not in calls


def test_a_typed_yes_removes_every_shared_tool_offered(installed):
    machine = _with_shared_tools(installed)
    calls_before = len(lc.claude_calls(machine.sb))

    result = _uninstall(machine, stdin="y\ny\n")

    calls = _removal_calls(machine, calls_before)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert OBSIDIAN_REMOVAL in calls
    assert MARKETPLACE_REMOVAL in calls


def test_the_yes_flag_does_not_answer_for_a_shared_tool(installed):
    machine = _with_shared_tools(installed)
    calls_before = len(lc.claude_calls(machine.sb))

    result = _uninstall(machine, "")

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert _shared_tool_removals(machine, calls_before) == []


def _with_scc_in_brew(m: mu.Machine) -> tuple[mu.Machine, Path]:
    """An `scc` on PATH that `brew list` reports as installed; returns the brew call log."""
    bin_dir = m.sb.scratch / "scc-bin"
    bin_dir.mkdir()
    log = m.sb.scratch / "scc-brew-calls.log"
    for name, body in {
        "scc": "exit 0\n",
        "brew": f'echo "$@" >> "{log}"\nexit 0\n',
    }.items():
        stub = bin_dir / name
        stub.write_text("#!/bin/sh\n" + body)
        stub.chmod(0o755)
    env = m.sb.with_env(PATH=f"{bin_dir}{os.pathsep}{m.sb.env['PATH']}")
    return mu.Machine(env, m.checkout), log


def _machine_uninstall(m: mu.Machine, stdin: str) -> subprocess.CompletedProcess[str]:
    assert m.home.is_relative_to(m.sb.scratch), "the uninstall must get a scratch home"
    return subprocess.run(
        ["bash", str(m.checkout / "install.sh"), "--uninstall", "--yes"],
        input=stdin,
        cwd=m.sb.scratch,
        env=m.sb.env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def test_scc_is_kept_when_the_yes_flag_is_the_only_answer(installed):
    machine, brew_log = _with_scc_in_brew(installed)

    result = _machine_uninstall(machine, "")

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert "uninstall" not in (brew_log.read_text() if brew_log.exists() else "")


def test_scc_is_removed_after_a_typed_yes(installed):
    machine, brew_log = _with_scc_in_brew(installed)

    result = _machine_uninstall(machine, "y\n")

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert "uninstall scc" in brew_log.read_text()


def test_the_phoenix_agent_and_the_dashboard_go_through_their_own_uninstallers(installed):
    plist = _own_file(installed.home / "Library" / "LaunchAgents" / "com.praxion.phoenix.plist")
    dashboard = _own_file(installed.home / ".praxion-dashboard" / "app" / "marker")
    bin_dir = installed.sb.scratch / "launchctl-bin"
    bin_dir.mkdir()
    stub = bin_dir / "launchctl"
    stub.write_text(f'#!/bin/sh\necho "$@" >> "{installed.sb.scratch}/launchctl-calls.log"\n')
    stub.chmod(0o755)
    machine = mu.Machine(
        installed.sb.with_env(PATH=f"{bin_dir}{os.pathsep}{installed.sb.env['PATH']}"),
        installed.checkout,
    )

    result = _uninstall(machine, PRAXION_DASHBOARD_TEST_MODE="1")

    launchctl_calls = (machine.sb.scratch / "launchctl-calls.log").read_text().splitlines()
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert any(call.startswith("unload") for call in launchctl_calls)
    assert not plist.exists()
    assert not dashboard.exists()
