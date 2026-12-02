"""The clone installer enables the plugin where the person chose: every project, or one project.

`prompt_plugin_install` in `install_claude.sh` asks for a scope. A project or local scope is
written by Claude Code into the settings of the directory it runs in, and the installer runs from
the Praxion checkout, so for those scopes it asks which project and installs from inside it. Each
scenario runs the step's own text under bash with a stand-in `claude` that records its arguments
and working directory. Nothing here touches a home directory, a plugin or the network.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parent.parent / "install_claude.sh"
_FUNCTIONS = ("ask", "prompt_plugin_project_dir", "prompt_plugin_install")
_STUBS = """
B= R= D=
PLUGIN_NAME=praxion MARKETPLACE_NAME=bit-agora MARKETPLACE_SOURCE=owner/marketplace
header() { :; }
step() { :; }
info() { echo "info: $*"; }
warn() { echo "warn: $*"; }
fail() { echo "fail: $*" >&2; exit 1; }
require_cmd() { :; }
plugin_is_orphaned() { return 1; }
plugin_is_installed() { return 0; }
install_plugin_permissions() { :; }
claude() { if [ "$2" = install ]; then printf '%s|%s\\n' "$*" "$(pwd -P)" >> "$CALLS"; fi; }
"""


def _function(name: str, text: str) -> str:
    match = re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", text, re.MULTILINE | re.DOTALL)
    assert match, f"{name} is not defined at column 0 in install_claude.sh"
    return match.group(0)


def _run(
    answers: str, cwd: Path, checkout: Path, home: Path
) -> tuple[subprocess.CompletedProcess, list[str]]:
    """Run the plugin step from `cwd` with `checkout` as the installer's own directory."""
    text = INSTALLER.read_text(encoding="utf-8")
    calls = cwd.parent / "claude-calls.log"
    script = (
        "set -euo pipefail\n"
        + _STUBS
        + "".join(_function(name, text) for name in _FUNCTIONS)
        + "prompt_plugin_install\n"
    )
    done = subprocess.run(
        ["bash", "-c", script],
        input=answers,
        cwd=cwd,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(home),
            "SCRIPT_DIR": str(checkout),
            "CALLS": str(calls),
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    return done, calls.read_text().splitlines() if calls.exists() else []


@pytest.fixture
def places(tmp_path: Path) -> dict[str, Path]:
    named = {name: tmp_path / name for name in ("checkout", "project", "home", "elsewhere")}
    for path in named.values():
        path.mkdir()
    return {name: path.resolve() for name, path in named.items()}


def test_user_scope_installs_for_the_user_without_asking_for_a_project(places) -> None:
    done, calls = _run("1\n1\n", places["checkout"], places["checkout"], places["home"])

    assert done.returncode == 0, done.stderr
    assert calls == [f"plugin install praxion@bit-agora --scope user|{places['checkout']}"]
    assert "Project directory" not in done.stderr


@pytest.mark.parametrize(("choice", "scope"), [("2", "project"), ("3", "local")])
def test_a_project_or_local_scope_installs_from_inside_the_named_project(
    places, choice, scope
) -> None:
    done, calls = _run(
        f"1\n{choice}\n{places['project']}\n",
        places["checkout"],
        places["checkout"],
        places["home"],
    )

    assert done.returncode == 0, done.stderr
    assert calls == [f"plugin install praxion@bit-agora --scope {scope}|{places['project']}"]


def test_a_project_path_under_the_home_may_be_written_with_a_tilde(places) -> None:
    (places["home"] / "app").mkdir()

    done, calls = _run("1\n2\n~/app\n", places["checkout"], places["checkout"], places["home"])

    assert done.returncode == 0, done.stderr
    assert calls == [f"plugin install praxion@bit-agora --scope project|{places['home'] / 'app'}"]


def test_the_current_directory_is_the_default_project_when_it_is_not_the_checkout(places) -> None:
    done, calls = _run("1\n2\n\n", places["elsewhere"], places["checkout"], places["home"])

    assert done.returncode == 0, done.stderr
    assert calls == [f"plugin install praxion@bit-agora --scope project|{places['elsewhere']}"]


def test_from_the_checkout_no_default_project_is_offered_and_nothing_is_installed(places) -> None:
    done, calls = _run("1\n2\n\n", places["checkout"], places["checkout"], places["home"])

    assert done.returncode == 1
    assert calls == []
    assert "No project directory given" in done.stderr, done.stderr


def test_the_praxion_checkout_named_as_the_project_is_refused_and_nothing_is_installed(
    places,
) -> None:
    done, calls = _run(
        f"1\n2\n{places['checkout']}\n", places["elsewhere"], places["checkout"], places["home"]
    )

    assert done.returncode == 1
    assert calls == []
    assert "is the Praxion checkout, not a project" in done.stderr, done.stderr


def test_a_project_directory_that_does_not_exist_is_refused_and_nothing_is_installed(
    places,
) -> None:
    missing = places["elsewhere"] / "nowhere"

    done, calls = _run(f"1\n3\n{missing}\n", places["checkout"], places["checkout"], places["home"])

    assert done.returncode == 1
    assert calls == []
    assert str(missing) in done.stderr, done.stderr


def test_the_scope_prompt_offers_user_project_and_local(places) -> None:
    done, _ = _run("1\n1\n", places["checkout"], places["checkout"], places["home"])

    assert all(f"{scope} scope" in done.stdout.lower() for scope in ("user", "project", "local")), (
        done.stdout
    )
