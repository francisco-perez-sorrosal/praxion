"""Tests for what a restore leaves behind and for a disturbance found after an earlier one.

A restore that took answers `Restored`, not `Clean`: the verdict names the disturbance, the entries
put back, the check point, the time and the two fingerprints. The adapter also appends them to the
pipeline's `LEARNINGS.md` and prints one line on stderr. A disturbance found when one was found
before restores nothing and its report names the first and asks for a root-cause step.

Each test builds a machine under `tmp_path`: a git checkout holding a pipeline directory and a
scratch HOME the process sees through its environment, so nothing outside `tmp_path` is read or
written.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import shared_state  # noqa: E402
from _hook_files import PLUGIN_ROOT, planned_hook_files  # noqa: E402
from _project_contract import load_contract  # noqa: E402
from _step_loop_environment import (  # noqa: E402
    Clean,
    Disturbed,
    Restored,
    check_commit,
    check_return,
    ensure_reference,
)
from install_git_hooks import ALL_HOOK_NAMES, FINALIZE_HOOK_NAMES  # noqa: E402

SLUG = "pipeline-two"
STEP, REQUEST, AGENT = "28", "s28-a1-implement", "implementer"
HOOK = FINALIZE_HOOK_NAMES[0]
FOREIGN_HOOK, FOREIGN_BODY = "pre-rebase", b"#!/bin/sh\necho a hook some other tool wrote\n"
TIMEOUT_SECONDS = 120
EXECUTABLE, READ_ONLY_DIRECTORY, WRITABLE_DIRECTORY = 0o755, 0o555, 0o755
FINGERPRINT = re.compile(r"\b[0-9a-f]{64}\b")
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


@dataclass(frozen=True)
class Task:
    slug: str
    work: Path


@dataclass(frozen=True)
class Machine:
    repo: Path
    task: Task

    @property
    def hooks(self) -> Path:
        return self.repo / ".git" / "hooks"

    @property
    def learnings(self) -> Path:
        return self.repo / ".ai-work" / SLUG / "LEARNINGS.md"


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Machine:
    home = tmp_path / "home"
    (home / ".praxion").mkdir(parents=True)
    (home / ".claude").mkdir()
    (home / ".gitconfig").write_text("[commit]\n\tgpgsign = false\n", encoding="utf-8")
    for key in [name for name in os.environ if name.startswith("PRAXION_")]:
        monkeypatch.delenv(key)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True, timeout=TIMEOUT_SECONDS)
    (repo / ".ai-work" / SLUG).mkdir(parents=True)
    return Machine(repo, Task(SLUG, repo))


def authorise(machine: Machine) -> None:
    assert shared_state.main(["authorise", SLUG, "--repo-root", str(machine.repo)]) == 0


@pytest.fixture
def authorised(machine: Machine) -> Machine:
    authorise(machine)
    return machine


def write_hook(machine: Machine, name: str, body: bytes) -> Path:
    path = machine.hooks / name
    path.write_bytes(body)
    path.chmod(EXECUTABLE)
    return path


def add_praxion_hook(machine: Machine) -> Path:
    """A finalize slot holding the bytes the installed release's writer puts there."""
    planned = planned_hook_files(
        load_contract(PLUGIN_ROOT).gate_blocks, hook_names=ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT
    )
    return write_hook(machine, HOOK, planned[HOOK][0])


def returned(machine: Machine) -> Clean | Restored | Disturbed:
    return check_return(machine.task, STEP, REQUEST, AGENT)


def restored(machine: Machine) -> Restored:
    add_praxion_hook(machine)
    found = returned(machine)
    assert isinstance(found, Restored), found
    return found


# --- A restore that took says so ----------------------------------------------------------------


def test_a_restore_that_took_answers_restored_with_what_it_put_back(authorised: Machine) -> None:
    found = restored(authorised)

    assert found.number == 1
    assert any(HOOK in entry for entry in found.entries)
    assert "step 28" in found.check_point
    assert TIMESTAMP.fullmatch(found.at)
    assert len({found.reference_fp, found.disturbed_fp}) == 2


def test_a_restore_at_the_commit_answers_restored_too(authorised: Machine) -> None:
    add_praxion_hook(authorised)

    found = check_commit(authorised.task, STEP, REQUEST)

    assert isinstance(found, Restored)
    assert "commit" in found.check_point


def test_an_undisturbed_return_is_plain_clean_and_leaves_no_trace(
    authorised: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    ensure_reference(authorised.task)
    capsys.readouterr()

    assert returned(authorised) == Clean()
    assert not authorised.learnings.exists()
    assert capsys.readouterr().err == ""


# --- Logged in LEARNINGS.md and told in one line ------------------------------------------------


def test_a_restore_is_appended_to_the_pipelines_learnings(authorised: Machine) -> None:
    found = restored(authorised)

    text = authorised.learnings.read_text(encoding="utf-8")
    assert HOOK in text
    assert found.check_point in text
    assert found.at in text
    assert {found.reference_fp, found.disturbed_fp} <= set(FINGERPRINT.findall(text))


def test_a_restore_keeps_what_the_learnings_already_held(authorised: Machine) -> None:
    authorised.learnings.write_text("## Gotchas\n\n- an earlier entry\n", encoding="utf-8")

    restored(authorised)

    text = authorised.learnings.read_text(encoding="utf-8")
    assert text.startswith("## Gotchas\n\n- an earlier entry\n")
    assert HOOK in text


def test_a_restore_is_told_in_one_stderr_line_naming_the_hook(
    authorised: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    found = restored(authorised)

    told = capsys.readouterr().err.splitlines()
    assert len(told) == 1
    assert "restor" in told[0].lower()
    assert HOOK in told[0]
    assert told[0] == found.notice


def test_the_notice_names_a_few_entries_and_counts_the_rest() -> None:
    names = tuple(f"hooks:{name}" for name in ("a", "b", "c", "d", "e"))
    found = Restored(1, names, "step 28", "2026-11-30T10:00:00Z", "r" * 64, "d" * 64)

    assert "\n" not in found.notice
    assert "hooks:a" in found.notice
    assert "hooks:e" not in found.notice
    assert "2 more" in found.notice
    assert "hooks:e" in found.learnings_entry


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes a directory whatever its mode")
def test_a_restore_that_did_not_take_is_neither_logged_nor_told(
    authorised: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    add_praxion_hook(authorised)
    authorised.hooks.chmod(READ_ONLY_DIRECTORY)
    try:
        found = returned(authorised)
    finally:
        authorised.hooks.chmod(WRITABLE_DIRECTORY)

    assert isinstance(found, Disturbed)
    assert not authorised.learnings.exists()
    assert capsys.readouterr().err == ""


# --- A second disturbance restores nothing ------------------------------------------------------


def test_a_second_disturbance_after_a_restore_restores_nothing_and_names_the_first(
    authorised: Machine,
) -> None:
    restored(authorised)
    learned = authorised.learnings.read_text(encoding="utf-8")
    again = add_praxion_hook(authorised)

    found = returned(authorised)

    assert isinstance(found, Disturbed)
    assert found.number == 2
    assert again.exists()
    assert authorised.learnings.read_text(encoding="utf-8") == learned
    assert "Disturbance 1: a restore ran (unattended)" in found.report.full
    assert re.search(r"root[ -]cause", found.report.full, re.IGNORECASE)


def test_a_second_disturbance_after_an_unrestored_first_restores_nothing_either(
    machine: Machine,
) -> None:
    ensure_reference(machine.task)
    write_hook(machine, FOREIGN_HOOK, FOREIGN_BODY)
    assert isinstance(returned(machine), Disturbed)
    authorise(machine)
    own = add_praxion_hook(machine)

    found = returned(machine)

    assert isinstance(found, Disturbed)
    assert found.number == 2
    assert own.exists()
    assert "Disturbance 1: no restore ran" in found.report.full
    assert re.search(r"root[ -]cause", found.report.full, re.IGNORECASE)
