"""A relink removes only the links `~/.local/bin` keeps into a Praxion tree for a script that no
longer ships. A link into this checkout or the plugin cache whose name is retired goes; a link
that points elsewhere, a regular file, and a cached copy of a script that still ships are kept.

Each run is `install.sh code --relink` from a stand-in checkout into a scratch HOME under
`tmp_path`, with stand-ins first on `PATH` for `claude`, `brew` and `npm`, as the machine
uninstall journey does. No run reaches the operator's home.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.e2e.drivers import machine_uninstall as mu

# The retired name is assembled, as the other suites that scan for it do.
RETIRED = "onboard" + "-project"
SHIPPED = "praxion-project"
CACHED_VERSION = "0.68.0"


@pytest.fixture
def m(tmp_path: Path) -> mu.Machine:
    machine = mu.machine(tmp_path)
    assert machine.home.is_relative_to(tmp_path), f"HOME {machine.home} is outside {tmp_path}"
    assert machine.sb.env["HOME"] == str(machine.home)
    (machine.home / ".local" / "bin").mkdir(parents=True)
    return machine


def _bin_link(m: mu.Machine, name: str) -> Path:
    return m.home / ".local" / "bin" / name


def _cached_script(m: mu.Machine, name: str) -> Path:
    script = m.home / ".claude" / "plugins" / "cache" / "bit-agora" / "praxion" / CACHED_VERSION
    script = script / "scripts" / name
    script.parent.mkdir(parents=True)
    script.write_text("#!/bin/sh\n")
    script.chmod(0o755)
    return script


def _relink(m: mu.Machine) -> None:
    result = mu.install(m)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]


def test_a_relink_removes_a_retired_link_into_this_checkout(m):
    link = _bin_link(m, RETIRED)
    link.symlink_to(m.checkout / "scripts" / RETIRED)

    _relink(m)

    assert not link.is_symlink()


def test_a_relink_removes_a_retired_link_into_a_cached_plugin_version(m):
    link = _bin_link(m, RETIRED)
    link.symlink_to(_cached_script(m, RETIRED))

    _relink(m)

    assert not link.is_symlink()


def test_a_link_of_a_retired_name_pointing_elsewhere_is_kept(m, tmp_path):
    elsewhere = tmp_path / "elsewhere" / RETIRED
    elsewhere.parent.mkdir(parents=True)
    elsewhere.write_text("#!/bin/sh\n")
    link = _bin_link(m, RETIRED)
    link.symlink_to(elsewhere)

    _relink(m)

    assert link.is_symlink()
    assert link.resolve() == elsewhere.resolve()


def test_a_regular_file_of_a_retired_name_is_kept(m):
    owned = _bin_link(m, RETIRED)
    owned.write_text("the person's own script\n")

    _relink(m)

    assert not owned.is_symlink()
    assert owned.read_text() == "the person's own script\n"


def test_a_cached_link_to_a_script_that_still_ships_is_relinked_to_this_checkout(m):
    link = _bin_link(m, SHIPPED)
    link.symlink_to(_cached_script(m, SHIPPED))

    _relink(m)

    assert link.is_symlink()
    assert link.readlink() == m.checkout / "scripts" / SHIPPED
