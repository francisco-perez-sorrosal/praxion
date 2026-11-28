"""The machine install keeps what it replaces beside it, so the uninstall can put it back.

`install.sh code --relink` links Praxion's config, rules and scripts into the home. A path the
person already owns at one of those places (a hand-written `~/.claude/CLAUDE.md`, a dotfile
manager's link, a script of their own in `~/.local/bin`) is moved to `<path>.pre-praxion`
before the link replaces it; the sibling is the record the uninstall restores from. Each
scenario runs the installer from a stand-in copy of the shipped tree, with a scratch `HOME`
under `tmp_path` and a recording `claude` stand-in, through the machine-uninstall driver.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.e2e.drivers import machine_uninstall as mu

BACKUP_SUFFIX = ".pre-praxion"
HAND_WRITTEN = b"# my own instructions\n\xe2\x9c\x93 bytes that must survive\n"
A_RULE = "swe/coding-style.md"
A_SCRIPT = "praxion-project"


@pytest.fixture
def m(tmp_path: Path) -> mu.Machine:
    return mu.machine(tmp_path)


def _install(m: mu.Machine, tmp_path: Path):
    assert Path(m.sb.env["HOME"]).is_relative_to(tmp_path), "the installer must get a scratch home"
    return mu.install(m)


def _installed(m: mu.Machine, tmp_path: Path):
    result = _install(m, tmp_path)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    return result


def _backups(m: mu.Machine) -> list[str]:
    return sorted(
        path.relative_to(m.home).as_posix()
        for path in m.home.rglob(f"*{BACKUP_SUFFIX}")
        if path.is_symlink() or path.is_file()
    )


def _own_file(path: Path, content: bytes = HAND_WRITTEN) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def test_a_hand_written_config_file_is_kept_byte_identical_beside_the_link(m, tmp_path):
    original = _own_file(m.home / ".claude" / "CLAUDE.md")

    _installed(m, tmp_path)

    assert original.is_symlink()
    assert original.with_name("CLAUDE.md" + BACKUP_SUFFIX).read_bytes() == HAND_WRITTEN


def test_a_rule_file_of_the_person_is_kept_byte_identical_beside_the_link(m, tmp_path):
    rule = _own_file(m.home / ".claude" / "rules" / A_RULE)

    _installed(m, tmp_path)

    assert rule.is_symlink()
    assert rule.with_name(rule.name + BACKUP_SUFFIX).read_bytes() == HAND_WRITTEN


def test_a_script_of_the_person_is_kept_byte_identical_beside_the_link(m, tmp_path):
    script = _own_file(m.home / ".local" / "bin" / A_SCRIPT)

    _installed(m, tmp_path)

    assert script.is_symlink()
    assert script.with_name(A_SCRIPT + BACKUP_SUFFIX).read_bytes() == HAND_WRITTEN


def test_a_link_into_the_persons_dotfiles_is_kept_as_the_same_link(m, tmp_path):
    dotfile = _own_file(tmp_path / "dotfiles" / "claude.md")
    link = m.home / ".claude" / "CLAUDE.md"
    link.parent.mkdir(parents=True)
    link.symlink_to(dotfile)

    _installed(m, tmp_path)

    backup = link.with_name("CLAUDE.md" + BACKUP_SUFFIX)
    assert backup.is_symlink()
    assert backup.resolve() == dotfile.resolve()


def test_a_home_with_nothing_of_the_persons_gets_no_backup_and_a_second_install_none_either(
    m, tmp_path
):
    _installed(m, tmp_path)
    _installed(m, tmp_path)

    assert _backups(m) == []


def test_an_earlier_backup_blocks_the_install_instead_of_being_overwritten(m, tmp_path):
    earlier = _own_file(m.home / ".claude" / ("CLAUDE.md" + BACKUP_SUFFIX), b"the first original\n")
    current = _own_file(m.home / ".claude" / "CLAUDE.md", b"a newer file\n")

    result = _install(m, tmp_path)

    assert result.returncode != 0, result.stdout[-1500:]
    assert str(earlier) in result.stdout + result.stderr
    assert earlier.read_bytes() == b"the first original\n"
    assert current.read_bytes() == b"a newer file\n"
