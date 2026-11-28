"""The machine uninstall runs as one ordered sequence that ends with the plugin.

The plugin goes last, after every link, project and shared-tool question, so it is never removed
over a half-removed home. A part that fails stops the run there, is named, and leaves the plugin
installed with a non-zero exit. The sequence runner itself is exercised in a shell that only
defines the library's functions; the machine runs use a scratch `HOME` (and `CLAUDE_CONFIG_DIR`,
`XDG_CONFIG_HOME`, `GIT_CONFIG_GLOBAL` inside it) under `tmp_path` with `claude` and `brew` stand-ins
first on `PATH`, so no run reaches the real home or plugin registry.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc
from tests.e2e.drivers import machine_uninstall as mu

REPO_ROOT = Path(__file__).resolve().parents[1]
HAND_WRITTEN_HOOK = "#!/bin/sh\necho 'my own pre-commit'\n"
PLUGIN_RECORD = "installed_plugins.json"
REFUSING_TOOL = '#!/bin/sh\ncase "$*" in *--dry-run*) exec "$(dirname "$0")/praxion-project.real" "$@";; esac\necho "removal refused" >&2\nexit 3\n'


def _shell(
    tmp_path: Path, script: str, *, stand_ins: Path | None = None, answer: str = ""
) -> subprocess.CompletedProcess[str]:
    """A bash that has only the library's functions and stub output helpers, on a scratch home.

    `stand_ins` is a directory of recording executables put first on PATH, ahead of system
    directories that hold no brew, npm or claude; `answer` is stdin.
    """
    prelude = (
        'warn() { echo "WARN $*"; }; step() { echo "STEP $*"; }; info() { echo "INFO $*"; }\n'
        f'set -eo pipefail; source "{REPO_ROOT}/lib/uninstall.sh"\n'
    )
    path = "/usr/bin:/bin" if stand_ins is None else f"{stand_ins}:/usr/bin:/bin"
    return subprocess.run(
        ["bash", "-c", prelude + script],
        env={"HOME": str(tmp_path), "PATH": path},
        input=answer,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _stand_in(directory: Path, name: str, body: str) -> None:
    directory.mkdir(exist_ok=True)
    tool = directory / name
    tool.write_text(f"#!/bin/sh\n{body}\n")
    tool.chmod(0o755)


def _brew_that_lists_scc_and_cannot_remove_it(directory: Path) -> None:
    _stand_in(directory, "brew", 'case "$1" in list) exit 0;; *) exit 1;; esac')


def test_the_parts_run_in_the_order_given(tmp_path):
    result = _shell(
        tmp_path,
        "first() { echo ran-first; }; second() { echo ran-second; }\n"
        'run_uninstall_parts "one" first "two" second',
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["ran-first", "ran-second"]


def test_a_failed_part_is_named_and_the_parts_after_it_do_not_run(tmp_path):
    result = _shell(
        tmp_path,
        "ok() { echo ran-ok; }; broken() { return 1; }; later() { echo ran-later; }\n"
        'run_uninstall_parts "the first" ok "the broken one" broken "the last" later',
    )

    assert result.returncode == 1
    assert "stopped at: the broken one" in result.stdout
    assert "ran-later" not in result.stdout


def test_a_part_that_fails_midway_stops_at_that_command(tmp_path):
    result = _shell(
        tmp_path,
        "halfway() { false; echo reached-after-the-failure; }\n"
        'run_uninstall_parts "the halfway one" halfway',
    )

    assert result.returncode == 1
    assert "reached-after-the-failure" not in result.stdout


def test_empty_folders_are_removed_however_deeply_they_nest(tmp_path):
    (tmp_path / "rules" / "common" / "deep").mkdir(parents=True)
    kept = tmp_path / "rules" / "mine" / "note.md"
    kept.parent.mkdir()
    kept.write_text("mine")

    result = _shell(tmp_path, f'remove_empty_folders "{tmp_path}/rules"')

    assert result.returncode == 0, result.stdout + result.stderr
    assert not (tmp_path / "rules" / "common").exists()
    assert kept.read_text() == "mine"


def test_an_empty_folder_that_cannot_be_removed_fails_the_part(tmp_path):
    parent = tmp_path / "rules" / "locked"
    (parent / "stuck").mkdir(parents=True)
    parent.chmod(0o555)
    try:
        result = _shell(tmp_path, f'remove_empty_folders "{tmp_path}/rules"')
    finally:
        parent.chmod(0o755)

    assert result.returncode == 1
    assert (parent / "stuck").is_dir()


def test_a_service_that_will_not_uninstall_fails_the_part_and_names_it(tmp_path):
    agents = tmp_path / "Library" / "LaunchAgents"
    agents.mkdir(parents=True)
    (agents / "com.praxion.phoenix.plist").write_text("")
    checkout = tmp_path / "checkout"
    (checkout / "scripts").mkdir(parents=True)
    ctl = checkout / "scripts" / "phoenix-ctl"
    ctl.write_text("#!/bin/sh\nexit 1\n")
    ctl.chmod(0o755)

    result = _shell(tmp_path, f'SCRIPT_DIR="{checkout}"; uninstall_phoenix_and_dashboard')

    assert result.returncode == 1
    assert "Phoenix removal failed" in result.stdout


def test_a_shared_tool_the_person_keeps_is_not_a_failure(tmp_path):
    stand_ins = tmp_path / "stand-ins"
    _stand_in(stand_ins, "scc", "exit 0")
    _brew_that_lists_scc_and_cannot_remove_it(stand_ins)

    result = _shell(tmp_path, "uninstall_scc_cli", stand_ins=stand_ins, answer="n\n")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Kept scc" in result.stdout


def test_a_shared_tool_the_person_agreed_to_remove_and_that_stays_fails_the_part(tmp_path):
    stand_ins = tmp_path / "stand-ins"
    _stand_in(stand_ins, "scc", "exit 0")
    _brew_that_lists_scc_and_cannot_remove_it(stand_ins)

    result = _shell(tmp_path, "uninstall_scc_cli", stand_ins=stand_ins, answer="y\n")

    assert result.returncode == 1
    assert "scc removal via brew failed" in result.stdout


@pytest.fixture
def m(tmp_path: Path) -> mu.Machine:
    machine = mu.machine(tmp_path)
    assert machine.home.is_relative_to(tmp_path), "the uninstall must get a scratch home"
    return machine


@pytest.fixture
def installed(m) -> mu.Machine:
    result = mu.install(m)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    return m


def _claude_stand_in(m: mu.Machine, *, on_plugin_removal: str, exit_code: int = 0) -> None:
    """Replaces the stand-in so a plugin removal runs `on_plugin_removal` first, then exits."""
    stand_in = m.sb.scratch / "recording-claude" / "claude"
    stand_in.write_text(
        "#!/bin/sh\n"
        f'echo "$@" >> "{m.sb.scratch}/claude-calls.log"\n'
        'case "$*" in *"plugin uninstall praxion"*)\n'
        f"  {on_plugin_removal}\n  exit {exit_code};;\n"
        "esac\nexit 1\n"
    )


def _set_up_project(m: mu.Machine, tmp_path: Path) -> Path:
    repo = lc.new_repository(m.sb, tmp_path / "registered-project")
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text(HAND_WRITTEN_HOOK)
    hook.chmod(0o755)
    lc.praxion_project(m.sb, repo, "apply", tool=m.checkout / "scripts" / "praxion-project")
    lc.commit_all(m.sb, repo, "chore: set up Praxion")
    return repo


def test_every_link_the_install_made_is_gone_when_the_plugin_is_removed(installed):
    m = installed
    record = m.sb.scratch / "links-at-plugin-removal"
    _claude_stand_in(
        m,
        on_plugin_removal=(
            f'find "$HOME" -type l -exec readlink {{}} \\; | grep -c "{m.checkout}" > "{record}"'
        ),
    )

    mu.uninstall(m)

    assert record.read_text().strip() == "0"


def test_a_registered_project_has_its_own_hook_back_when_the_plugin_is_removed(installed, tmp_path):
    m = installed
    repo = _set_up_project(m, tmp_path)
    record = m.sb.scratch / "hook-at-plugin-removal"
    _claude_stand_in(m, on_plugin_removal=f'cat "{repo}/.git/hooks/pre-commit" > "{record}"')

    mu.uninstall(m)

    assert record.read_text() == HAND_WRITTEN_HOOK


def test_a_project_whose_removal_failed_stops_the_uninstall_before_the_plugin(installed, tmp_path):
    m = installed
    repo = _set_up_project(m, tmp_path)
    tool = m.checkout / "scripts" / "praxion-project"
    assert not tool.is_symlink(), "the stand-in copy is rewritten, never the real tool"
    tool.rename(tool.with_name("praxion-project.real"))
    tool.write_text(REFUSING_TOOL)
    tool.chmod(0o755)
    calls_before = len(lc.claude_calls(m.sb))

    result = mu.uninstall(m)

    assert result.returncode != 0
    assert f"Could not remove Praxion's local machinery from {repo}" in result.stdout
    assert "stopped at: registered projects" in result.stdout
    assert mu.plugin_removal_calls(m, calls_before) == []


def test_a_plugin_that_was_never_installed_is_not_a_failure(installed):
    m = installed
    _claude_stand_in(m, on_plugin_removal="", exit_code=1)

    result = mu.uninstall(m)

    assert result.returncode == 0, result.stdout[-1500:]
    assert "The plugin was not installed" in result.stdout


def test_a_plugin_that_is_installed_and_will_not_go_fails_the_uninstall(installed):
    m = installed
    record = m.home / ".claude" / "plugins" / PLUGIN_RECORD
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text('{"plugins": {"praxion@bit-agora": []}}')
    _claude_stand_in(m, on_plugin_removal="", exit_code=1)

    result = mu.uninstall(m)

    assert result.returncode != 0
    assert "Plugin removal failed" in result.stdout
