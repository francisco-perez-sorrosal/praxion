"""Runtime behavior of the commit gate shipped into managed projects.

The template at scripts/assets/praxion-precommit-hook.sh.tmpl is installed
verbatim as a managed project's `.git/hooks/pre-commit`. These tests run it the
way git does -- from the repository, with the staged set in the index -- under a
controlled HOME (the plugin registry) and PATH (which tools exist), because the
two failures they guard were both silent: with no plugin registered, or with no
`jq` on PATH, the hook used to exit non-zero before printing anything, so every
commit in the project was refused without a word.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).resolve().parent / "assets" / "praxion-precommit-hook.sh.tmpl"
BASH = shutil.which("bash")
GIT = shutil.which("git")


def _stub(path: Path, exit_code: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"import sys\nprint('ran {path.name}')\nsys.exit({exit_code})\n")


def _bin_dir(tmp_path: Path, *tools: str) -> Path:
    """A PATH holding only the named tools, so a missing tool is really missing."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    sources = {"git": GIT, "python3": sys.executable}
    for tool in tools:
        (bindir / tool).symlink_to(sources[tool])
    return bindir


def _register(home: Path, key: str, install_path: Path) -> None:
    registry = home / ".claude" / "plugins" / "installed_plugins.json"
    registry.parent.mkdir(parents=True)
    payload = {"version": 2, "plugins": {key: [{"installPath": str(install_path)}]}}
    registry.write_text(json.dumps(payload))


def _run_gate(repo: Path, home: Path, bindir: Path) -> subprocess.CompletedProcess:
    env = {"HOME": str(home), "PATH": str(bindir)}
    return subprocess.run([BASH, str(TEMPLATE)], cwd=repo, env=env, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run([GIT, "init", "-q", str(root)], check=True)
    (root / "module.py").write_text("VALUE = 1\n")
    subprocess.run([GIT, "-C", str(root), "add", "module.py"], check=True)
    return root


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    root = tmp_path / "plugin"
    _stub(root / "scripts" / "check_ruff_pin_drift.py", 0)
    _stub(root / "scripts" / "check_id_citation_discipline.py", 0)
    return root


def test_names_the_fix_when_no_plugin_is_registered(repo, home, tmp_path):
    result = _run_gate(repo, home, _bin_dir(tmp_path, "git", "python3"))

    assert result.returncode == 1
    assert "commit gate did NOT run" in result.stderr
    assert "git commit --no-verify" in result.stderr


def test_runs_the_registered_checker_without_jq_on_path(repo, home, plugin, tmp_path):
    _register(home, "praxion@bit-agora", plugin)

    result = _run_gate(repo, home, _bin_dir(tmp_path, "git", "python3"))

    assert result.returncode == 0, result.stderr
    assert "ran check_id_citation_discipline.py" in result.stdout


def test_refuses_the_commit_when_the_checker_reports_violations(repo, home, plugin, tmp_path):
    _stub(plugin / "scripts" / "check_id_citation_discipline.py", 1)
    _register(home, "praxion@bit-agora", plugin)

    result = _run_gate(repo, home, _bin_dir(tmp_path, "git", "python3"))

    assert result.returncode == 1


def test_resolves_the_plugin_under_its_pre_rename_registry_key(repo, home, plugin, tmp_path):
    _register(home, "i-am@bit-agora", plugin)

    result = _run_gate(repo, home, _bin_dir(tmp_path, "git", "python3"))

    assert result.returncode == 0, result.stderr
    assert "ran check_id_citation_discipline.py" in result.stdout


@pytest.mark.parametrize("registry_text", ["not json", "[]", '{"plugins": null}'])
def test_names_the_fix_when_the_registry_cannot_be_read(repo, home, tmp_path, registry_text):
    registry = home / ".claude" / "plugins" / "installed_plugins.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(registry_text)

    result = _run_gate(repo, home, _bin_dir(tmp_path, "git", "python3"))

    assert result.returncode == 1
    assert "commit gate did NOT run" in result.stderr


def test_names_the_fix_when_python3_is_missing(repo, home, plugin, tmp_path):
    _register(home, "praxion@bit-agora", plugin)

    result = _run_gate(repo, home, _bin_dir(tmp_path, "git"))

    assert result.returncode == 1
    assert "python3 is not on PATH" in result.stderr


def test_prefers_the_repository_own_checker_copy(repo, home, tmp_path):
    _stub(repo / "scripts" / "check_id_citation_discipline.py", 0)

    result = _run_gate(repo, home, _bin_dir(tmp_path, "git", "python3"))

    assert result.returncode == 0, result.stderr
    assert "ran check_id_citation_discipline.py" in result.stdout
