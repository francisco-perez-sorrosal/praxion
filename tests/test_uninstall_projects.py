"""The machine uninstall removes this machine's machinery from the projects the registry names.

Before anything is removed it lists each registered project; it then runs
`praxion-project remove --local-only --yes` in each. A project keeps its committed files, its
history and the hook the setup replaced (restored byte-identical). A registered path the uninstall
cannot confirm (no longer there, not a git repository, only inside another one, a registry that
cannot be read) is listed and skipped, and nothing in it is touched. A project that is not
registered keeps its machinery, and the uninstall says so.

Every scenario runs `install_claude.sh code --uninstall --yes` from a stand-in copy of the shipped
tree with a scratch `HOME` (and `CLAUDE_CONFIG_DIR`, `XDG_CONFIG_HOME`, `GIT_CONFIG_GLOBAL` inside
it) under `tmp_path`, so the registry names only scratch repositories there.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc
from tests.e2e.drivers import machine_uninstall as mu

HAND_WRITTEN_HOOK = "#!/bin/sh\necho 'my own pre-commit'\n"
REGISTRY = Path(".praxion") / "projects.json"
LISTING_MARK = "local machinery will be removed"
OWNED_QUESTION = "Remove everything listed above?"


@pytest.fixture
def m(tmp_path: Path) -> mu.Machine:
    machine = mu.machine(tmp_path)
    home = machine.home
    assert home.is_relative_to(tmp_path), "the uninstall must get a scratch home"
    sandboxed = machine.sb.with_env(
        CLAUDE_CONFIG_DIR=str(home / ".claude"), XDG_CONFIG_HOME=str(home / ".config")
    )
    assert sandboxed.env["GIT_CONFIG_GLOBAL"].startswith(str(tmp_path))
    return mu.Machine(sandboxed, machine.checkout)


def _set_up_project(m: mu.Machine, tmp_path: Path, name: str) -> Path:
    """A committed repository the shipped tool set up, with a hook of the person's own replaced."""
    repo = lc.new_repository(m.sb, tmp_path / name)
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text(HAND_WRITTEN_HOOK)
    hook.chmod(0o755)
    lc.praxion_project(m.sb, repo, "apply", tool=m.checkout / "scripts" / "praxion-project")
    lc.commit_all(m.sb, repo, "chore: set up Praxion")
    return repo


def _register_only(m: mu.Machine, *roots: Path) -> None:
    registry = m.home / REGISTRY
    registry.parent.mkdir(parents=True, exist_ok=True)
    projects = [{"root": str(root), "added": "2026-11-27T10:00:00Z"} for root in roots]
    registry.write_text(json.dumps({"schema": 1, "projects": projects}))


def _registered_roots(m: mu.Machine) -> list[str]:
    """The registry's roots; none for a registry a scenario made unreadable on purpose."""
    try:
        return lc.registered_roots(m.sb)
    except ValueError:
        return []


def _run_installer(
    m: mu.Machine, *flags: str, answer: str = ""
) -> subprocess.CompletedProcess[str]:
    """The scratch installer's uninstall with `flags`; `scc` is a recording stand-in on PATH."""
    assert m.home.is_relative_to(m.sb.scratch.parent), "the uninstall must get a scratch home"
    bin_dir = m.sb.scratch / "recording-claude"
    scc = bin_dir / "scc"
    scc.write_text(f'#!/bin/sh\necho "$@" >> "{m.sb.scratch}/scc-calls.log"\nexit 1\n')
    scc.chmod(0o755)
    return subprocess.run(
        ["bash", str(m.checkout / "install_claude.sh"), "code", "--uninstall", *flags],
        input=answer,
        cwd=m.sb.scratch,
        env=m.sb.env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def _uninstall(m: mu.Machine, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    for root in _registered_roots(m):
        assert Path(root).is_relative_to(tmp_path.resolve()), "only scratch repositories"
    result = _run_installer(m, "--yes")
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    return result


def test_a_registered_project_loses_its_local_machinery_and_gets_its_own_hook_back(m, tmp_path):
    repo = _set_up_project(m, tmp_path, "before")
    hook = repo / ".git" / "hooks" / "pre-commit"
    assert hook.read_text() != HAND_WRITTEN_HOOK, "the setup must have replaced the hook"

    _uninstall(m, tmp_path)

    assert hook.read_text() == HAND_WRITTEN_HOOK
    assert not (repo / ".git" / "hooks" / "praxion-run").exists()


def test_a_registered_project_keeps_its_files_and_its_history(m, tmp_path):
    repo = _set_up_project(m, tmp_path, "keeps")
    files = lc.repo_state(m.sb, repo).files
    head = lc.git(m.sb, repo, "rev-parse", "HEAD")

    _uninstall(m, tmp_path)

    assert lc.repo_state(m.sb, repo).files == files
    assert lc.git(m.sb, repo, "rev-parse", "HEAD") == head
    assert lc.porcelain(m.sb, repo) == ""


def test_every_registered_project_is_listed_before_the_first_one_is_removed(m, tmp_path):
    first = _set_up_project(m, tmp_path, "first-project")
    second = _set_up_project(m, tmp_path, "second-project")

    result = _uninstall(m, tmp_path).stdout

    last_listed = max(
        result.index(f"{first}: {LISTING_MARK}"), result.index(f"{second}: {LISTING_MARK}")
    )
    assert last_listed < result.index("Remove ("), result[-2500:]


def test_a_registered_folder_that_no_longer_exists_is_listed_and_skipped(m, tmp_path):
    gone = tmp_path / "gone-project"
    _register_only(m, gone)

    result = _uninstall(m, tmp_path)

    assert f"{gone}: skipped, the folder no longer exists" in result.stdout + result.stderr
    assert not gone.exists()


def test_a_registered_folder_that_is_not_a_git_repository_is_skipped_untouched(m, tmp_path):
    plain = tmp_path / "plain-folder"
    note = lc.write(plain, "notes.txt", "not a repository\n")
    _register_only(m, plain)

    result = _uninstall(m, tmp_path)

    assert f"{plain}: skipped, it is not a git repository" in result.stdout + result.stderr
    assert sorted(path.name for path in plain.iterdir()) == [note.name]


def test_a_registered_folder_inside_another_repository_is_skipped_and_the_outer_one_untouched(
    m, tmp_path
):
    outer = _set_up_project(m, tmp_path, "outer")
    inner = outer / "packages" / "inner"
    inner.mkdir(parents=True)
    hooks_with_praxion = lc.repo_state(m.sb, outer).hooks
    _register_only(m, inner)

    result = _uninstall(m, tmp_path)

    assert "inside another repository" in result.stdout + result.stderr
    assert lc.repo_state(m.sb, outer).hooks == hooks_with_praxion


def test_a_registry_that_cannot_be_read_touches_no_project_and_is_left_as_it_is(m, tmp_path):
    repo = _set_up_project(m, tmp_path, "unlisted")
    hooks_with_praxion = lc.repo_state(m.sb, repo).hooks
    registry = m.home / REGISTRY
    registry.write_text("{ this is not a registry")

    result = _uninstall(m, tmp_path)

    assert "registry is not readable" in result.stdout + result.stderr
    assert lc.repo_state(m.sb, repo).hooks == hooks_with_praxion
    assert registry.read_text() == "{ this is not a registry"


def test_a_project_missing_from_the_registry_keeps_its_machinery_and_the_uninstall_says_so(
    m, tmp_path
):
    repo = _set_up_project(m, tmp_path, "unregistered")
    hooks_with_praxion = lc.repo_state(m.sb, repo).hooks
    _register_only(m)

    result = _uninstall(m, tmp_path).stdout

    assert lc.repo_state(m.sb, repo).hooks == hooks_with_praxion
    assert "praxion-project list --scan" in result
    assert "missing plugin" in result


def test_the_projects_and_the_scan_advice_come_before_the_one_question(m, tmp_path):
    repo = _set_up_project(m, tmp_path, "asked-about")
    hooks_with_praxion = lc.repo_state(m.sb, repo).hooks

    result = _run_installer(m, answer="")

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    out = result.stdout
    question = out.index(OWNED_QUESTION)
    assert out.index(f"{repo}: {LISTING_MARK}") < question, out[-2500:]
    assert out.index("praxion-project list --scan") < question, out[-2500:]
    assert out.index("missing plugin") < question, out[-2500:]
    assert lc.repo_state(m.sb, repo).hooks == hooks_with_praxion, "a no leaves the project as it is"


def test_a_skipped_project_is_listed_before_the_question_with_its_reason(m, tmp_path):
    gone = tmp_path / "gone-project"
    _register_only(m, gone)

    result = _run_installer(m, answer="").stdout

    assert result.index(f"{gone}: skipped, the folder no longer exists") < result.index(
        OWNED_QUESTION
    )


def test_the_dry_run_lists_the_projects_and_gives_the_scan_advice(m, tmp_path):
    repo = _set_up_project(m, tmp_path, "previewed")
    hooks_with_praxion = lc.repo_state(m.sb, repo).hooks

    result = _run_installer(m, "--dry-run")

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert f"{repo}: {LISTING_MARK}" in result.stdout
    assert "praxion-project list --scan" in result.stdout
    assert "missing plugin" in result.stdout
    assert lc.repo_state(m.sb, repo).hooks == hooks_with_praxion
