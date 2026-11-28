"""The Cursor target and the Claude Desktop link uninstall by ownership and leave the home as it was.

Each scenario runs a stand-in copy of the shipped installers (the uninstall deletes under the
folder it runs from, so it never runs from this checkout) against a scratch `HOME` under
`tmp_path`, with `CLAUDE_CONFIG_DIR`, `XDG_CONFIG_HOME` and `GIT_CONFIG_GLOBAL` inside it, so
Cursor's `~/.cursor` and Claude Desktop's config folder resolve inside the sandbox. `claude`,
`brew`, `npm`, `launchctl` and `scc` are recording stand-ins first on `PATH`; every run asserts
its home first. The person's own files stand where Praxion would link, and the home after an
install and an uninstall must equal the home before.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.e2e.drivers import machine_uninstall as mu

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKUP_SUFFIX = ".pre-praxion"
PERSON_MCP = '{"mcpServers": {"their-own": {"command": "mine"}}}\n'
PERSON_NOTE = "the person's own file\n"


@pytest.fixture
def m(tmp_path: Path) -> mu.Machine:
    machine = mu.machine(tmp_path)
    inside_the_home = {
        "XDG_CONFIG_HOME": str(machine.home / ".config"),
        "CLAUDE_CONFIG_DIR": str(machine.home / ".claude"),
    }
    sb = machine.sb.with_env(**inside_the_home)
    # The plugin's own tree carries no Cursor templates; a clone, which this stands in for, does.
    shutil.copytree(
        REPO_ROOT / "cursor" / "config",
        machine.checkout / "cursor" / "config",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    _stand_in(sb.scratch / "recording-claude", "scc")
    return mu.Machine(sb, machine.checkout)


def _stand_in(bin_dir: Path, name: str) -> None:
    tool = bin_dir / name
    tool.write_text(f'#!/bin/sh\necho "$@" >> "{bin_dir.parent}/{name}-calls.log"\nexit 1\n')
    tool.chmod(0o755)


def _run(m: mu.Machine, script: str, *args: str) -> subprocess.CompletedProcess[str]:
    """One installer from the stand-in checkout, after proving nothing it touches is real."""
    env = m.sb.env
    assert m.home.is_relative_to(m.sb.scratch.parent), "the run must get a scratch home"
    for variable in ("HOME", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR", "GIT_CONFIG_GLOBAL"):
        assert Path(env[variable]).is_relative_to(m.home), f"{variable} must be in the home"
    assert env["PATH"].startswith(str(m.sb.scratch / "recording-claude"))
    return subprocess.run(
        ["bash", str(m.checkout / script), *args],
        input="",
        cwd=m.sb.scratch,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def _cursor(m: mu.Machine, *args: str) -> subprocess.CompletedProcess[str]:
    return _run(m, "install_cursor.sh", *args)


def _said(result: subprocess.CompletedProcess[str]) -> str:
    return result.stdout + result.stderr


def _ok(result: subprocess.CompletedProcess[str]) -> subprocess.CompletedProcess[str]:
    assert result.returncode == 0, _said(result)[-2500:]
    return result


def _tree(root: Path) -> dict[str, str]:
    """Every folder, file and link under `root`: a folder as such, a link as its target."""
    state = {}
    for path in sorted(root.rglob("*")):
        key = path.relative_to(root).as_posix()
        if path.is_symlink():
            state[key] = "-> " + os.readlink(path)
        elif path.is_dir():
            state[key] = "folder"
        else:
            state[key] = path.read_text(encoding="utf-8", errors="replace")
    return state


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _first_skill(m: mu.Machine) -> str:
    return sorted(p.name for p in (m.checkout / "skills").iterdir() if p.is_dir())[0]


def _first_linked_rule(m: mu.Machine) -> str:
    listing = subprocess.run(
        [
            "bash",
            "-c",
            "source lib/install_shared.sh; manifest_rule_paths rules/_manifest.yaml symlink",
        ],
        cwd=m.checkout,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return listing[0]


def _desktop_config(m: mu.Machine) -> Path:
    folder = (
        "Library/Application Support/Claude" if os.uname().sysname == "Darwin" else ".config/Claude"
    )
    return m.home / folder / "claude_desktop_config.json"


def _personal_config(m: mu.Machine) -> Path:
    """The personal config the Desktop link points at, in a home whose OS already has the folder
    Claude Desktop keeps its config folder in."""
    _desktop_config(m).parent.parent.mkdir(parents=True, exist_ok=True)
    return _write(m.home / ".claude" / "claude_desktop_config.json", "{}\n")


# -- the Cursor user profile ---------------------------------------------------------------------


def test_an_install_then_an_uninstall_leaves_a_home_with_no_cursor_folder_as_it_was(m):
    before = _tree(m.home)

    _ok(_cursor(m))
    assert (m.home / ".cursor" / "mcp.json").is_file(), "the install should have written mcp.json"
    _ok(_cursor(m, "--uninstall"))

    assert _tree(m.home) == before


def test_the_originals_an_install_replaced_come_back_byte_identical(m):
    skill, rule = _first_skill(m), _first_linked_rule(m)
    _write(m.home / ".cursor" / "mcp.json", PERSON_MCP)
    _write(m.home / ".cursor" / "rules" / rule, PERSON_NOTE)
    _write(m.home / ".cursor" / "skills" / skill / "NOTES.md", PERSON_NOTE)
    before = _tree(m.home)

    _ok(_cursor(m))
    kept = list((m.home / ".cursor").rglob(f"*{BACKUP_SUFFIX}"))
    _ok(_cursor(m, "--uninstall"))

    assert len(kept) == 3, "each original should be kept beside what replaced it"
    assert _tree(m.home) == before


def test_an_install_run_again_keeps_nothing_of_its_own(m):
    _ok(_cursor(m))
    _ok(_cursor(m))

    assert list((m.home / ".cursor").rglob(f"*{BACKUP_SUFFIX}")) == []


def test_a_link_into_somewhere_else_and_an_edited_mcp_json_stay(m):
    skill = _first_skill(m)
    _ok(_cursor(m))
    elsewhere = _write(m.sb.scratch / "elsewhere" / "SKILL.md", PERSON_NOTE).parent
    skill_link = m.home / ".cursor" / "skills" / skill
    skill_link.unlink()
    skill_link.symlink_to(elsewhere)
    edited = _write(m.home / ".cursor" / "mcp.json", PERSON_MCP)

    result = _ok(_cursor(m, "--uninstall"))

    assert os.readlink(skill_link) == str(elsewhere)
    assert edited.read_text() == PERSON_MCP
    assert "Kept mcp.json" in _said(result)


def test_an_uninstall_with_no_cursor_folder_removes_nothing_and_succeeds(m):
    before = _tree(m.home)

    result = _ok(_cursor(m, "--uninstall"))

    assert "Nothing to remove" in _said(result)
    assert _tree(m.home) == before


# -- the Cursor project install ------------------------------------------------------------------


def test_a_project_install_then_an_uninstall_leaves_the_project_and_the_home_as_they_were(m):
    project = m.sb.scratch / "project"
    _write(project / "README.md", PERSON_NOTE)
    _write(project / ".cursor" / "mcp.json", PERSON_MCP)
    project_before, home_before = _tree(project), _tree(m.home)

    _ok(_cursor(m, str(project)))
    assert (project / ".cursor" / "skills").is_dir(), "the install should have linked the skills"
    _ok(_cursor(m, str(project), "--uninstall"))

    assert (_tree(project), _tree(m.home)) == (project_before, home_before)


def test_install_sh_routes_the_cursor_uninstall_to_the_same_removal(m):
    before = _tree(m.home)
    _ok(_cursor(m))

    _ok(_run(m, "install.sh", "cursor", "--uninstall"))

    assert _tree(m.home) == before


# -- the Claude Desktop link ---------------------------------------------------------------------


def test_a_desktop_install_then_an_uninstall_leaves_the_home_as_it_was(m):
    _personal_config(m)
    before = _tree(m.home)

    _ok(_run(m, "install_claude.sh", "desktop"))
    assert _desktop_config(m).is_symlink(), "the install should have linked the Desktop config"
    _ok(_run(m, "install_claude.sh", "desktop", "--uninstall"))

    assert _tree(m.home) == before


def test_a_desktop_config_the_person_had_comes_back_byte_identical(m):
    _personal_config(m)
    _write(_desktop_config(m), PERSON_MCP)
    before = _tree(m.home)

    _ok(_run(m, "install_claude.sh", "desktop"))
    kept = _desktop_config(m).with_name(f"claude_desktop_config.json{BACKUP_SUFFIX}")
    assert kept.read_text() == PERSON_MCP, "the install should keep the original beside the link"
    _ok(_run(m, "install_claude.sh", "desktop", "--uninstall"))

    assert _tree(m.home) == before


def test_a_desktop_link_into_somewhere_else_stays(m):
    elsewhere = _write(m.sb.scratch / "elsewhere.json", PERSON_NOTE)
    _desktop_config(m).parent.mkdir(parents=True)
    _desktop_config(m).symlink_to(elsewhere)

    result = _ok(_run(m, "install_claude.sh", "desktop", "--uninstall"))

    assert os.readlink(_desktop_config(m)) == str(elsewhere)
    assert "not Praxion's link" in _said(result)


def test_the_machine_uninstall_takes_the_desktop_link_with_the_rest(m):
    _personal_config(m)
    _ok(_run(m, "install_claude.sh", "desktop"))

    result = _ok(_run(m, "install.sh", "--uninstall", "--yes"))

    assert not _desktop_config(m).is_symlink(), "the Desktop link should be gone"
    assert "the Claude Desktop config link" in result.stdout


def test_the_uninstall_preview_lists_the_desktop_link_and_removes_nothing(m):
    _personal_config(m)
    _ok(_run(m, "install_claude.sh", "desktop"))
    before = _tree(m.home)

    result = _ok(_run(m, "install.sh", "--uninstall", "--dry-run"))

    assert "- the Claude Desktop config link" in result.stdout
    assert _tree(m.home) == before
