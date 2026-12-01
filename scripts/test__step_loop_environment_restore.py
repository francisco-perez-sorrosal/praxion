"""Tests for the adapter's unattended restore of a first disturbance made of Praxion's own writes.

Each test builds a machine under `tmp_path`: a git checkout holding a pipeline directory, a Praxion
home, a Claude directory and a scratch HOME that the process sees through its environment, so the
library reads and writes nothing outside `tmp_path`. Git is the real one, started against that
HOME. Praxion's own write is a hook slot holding the bytes the installed release's writer puts
there; a foreign write is a hook with bytes no release writes.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import shared_state  # noqa: E402
from _hook_composition import COMPOSED_SLOT  # noqa: E402
from _hook_files import PLUGIN_ROOT, planned_hook_files  # noqa: E402
from _project_answers import Answers  # noqa: E402
from _project_contract import load_contract  # noqa: E402
from _project_stamp import NOT_RECORDED, STAMP_PATH, Profile, Stamp, render_stamp  # noqa: E402
from _project_surface import Capability, Mode, Placement  # noqa: E402
from _step_loop_environment import (  # noqa: E402
    Clean,
    Disturbed,
    Restored,
    check_commit,
    check_return,
    ensure_reference,
    open_disturbance,
)
from install_git_hooks import ALL_HOOK_NAMES, FINALIZE_HOOK_NAMES  # noqa: E402

SLUG = "pipeline-one"
STEP, REQUEST, AGENT = "27", "s27-a1-implement", "implementer"
TIMEOUT_SECONDS = 120
FOREIGN_HOOK = "pre-rebase"
FOREIGN_BODY = "#!/bin/sh\necho a hook some other tool wrote\n"
EXECUTABLE, READ_ONLY_DIRECTORY, WRITABLE_DIRECTORY = 0o755, 0o555, 0o755
ARCH_ONLY = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE, Capability.ARCH}))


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
    def store(self) -> Path:
        return self.repo / ".ai-work" / SLUG / "shared-state"

    def events(self) -> list[dict]:
        text = (self.store / "events.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    def event_names(self) -> list[str]:
        return [event["event"] for event in self.events()]


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Machine:
    home = tmp_path / "home"
    (home / ".praxion").mkdir(parents=True)
    (home / ".claude").mkdir()
    (home / ".claude" / "settings.json").write_text('{"theme": "dark"}\n', encoding="utf-8")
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


@pytest.fixture
def authorised(machine: Machine) -> Machine:
    assert shared_state.main(["authorise", SLUG, "--repo-root", str(machine.repo)]) == 0
    return machine


def write_hook(machine: Machine, name: str, body: bytes) -> Path:
    path = machine.hooks / name
    path.write_bytes(body)
    path.chmod(EXECUTABLE)
    return path


def add_praxion_hook(machine: Machine) -> Path:
    """A finalize slot holding the bytes the installed release's writer puts there."""
    name = FINALIZE_HOOK_NAMES[0]
    planned = planned_hook_files(
        load_contract(PLUGIN_ROOT).gate_blocks, hook_names=ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT
    )
    return write_hook(machine, name, planned[name][0])


def add_foreign_hook(machine: Machine) -> Path:
    return write_hook(machine, FOREIGN_HOOK, FOREIGN_BODY.encode())


def arch_only_gate() -> bytes:
    """The commit gate a project that chose the arch capability alone was given: bytes the whole
    capability set never composes."""
    contract = load_contract(PLUGIN_ROOT)
    arch = {"arch": contract.gate_blocks["arch"]}
    chosen = planned_hook_files(arch, hook_names=ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT)
    whole = planned_hook_files(
        contract.gate_blocks, hook_names=ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT
    )
    (only,) = set(chosen[COMPOSED_SLOT]) - set(whole[COMPOSED_SLOT])
    return only


def stamp_choosing_arch_only(machine: Machine) -> None:
    stamp = Stamp(load_contract(PLUGIN_ROOT).version, Profile.MANAGED, NOT_RECORDED, ARCH_ONLY)
    path = machine.repo / STAMP_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(render_stamp(stamp))


def returned(machine: Machine) -> Clean | Restored | Disturbed:
    return check_return(machine.task, STEP, REQUEST, AGENT)


# --- What is restored ---------------------------------------------------------------------------


def test_an_authorised_first_disturbance_of_praxions_own_write_is_restored_at_the_return(
    authorised: Machine,
) -> None:
    hook = add_praxion_hook(authorised)

    assert isinstance(returned(authorised), Restored)
    assert not hook.exists()
    assert authorised.event_names()[-2:] == ["disturbance", "restored"]
    assert authorised.events()[-1]["mode"] == "unattended"


def test_an_authorised_first_disturbance_is_restored_at_the_commit_too(
    authorised: Machine,
) -> None:
    hook = add_praxion_hook(authorised)

    assert isinstance(check_commit(authorised.task, STEP, REQUEST), Restored)
    assert not hook.exists()


def test_a_restored_disturbance_leaves_nothing_open_and_counts_an_unattended_restore(
    authorised: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    add_praxion_hook(authorised)
    returned(authorised)
    capsys.readouterr()

    assert open_disturbance(authorised.task) is None
    assert returned(authorised) == Clean()
    shared_state.main(["status", SLUG, "--repo-root", str(authorised.repo)])
    assert "unattended-restores=1" in capsys.readouterr().out


def test_status_prints_one_restored_line_for_an_unattended_restore_and_no_content(
    authorised: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    add_praxion_hook(authorised)
    verdict = returned(authorised)
    assert isinstance(verdict, Restored)
    capsys.readouterr()

    shared_state.main(["status", SLUG, "--repo-root", str(authorised.repo)])
    lines = [x for x in capsys.readouterr().out.splitlines() if x.startswith("restored ")]

    assert lines == [
        f"restored n=1 at=step-return when={verdict.at} entries=hooks:{FINALIZE_HOOK_NAMES[0]} "
        f"reference={verdict.reference_fp} disturbed={verdict.disturbed_fp} mode=unattended"
    ]
    assert "#!/bin" not in lines[0]


def test_a_gate_composed_from_the_capabilities_the_stamp_chose_is_restored(
    authorised: Machine,
) -> None:
    stamp_choosing_arch_only(authorised)
    gate = write_hook(authorised, COMPOSED_SLOT, arch_only_gate())

    assert isinstance(returned(authorised), Restored)
    assert not gate.exists()


# --- What restores nothing -----------------------------------------------------------------------


def test_without_the_authorisation_praxions_own_write_stays_and_stops(machine: Machine) -> None:
    ensure_reference(machine.task)
    hook = add_praxion_hook(machine)

    assert isinstance(returned(machine), Disturbed)
    assert hook.exists()
    assert "restored" not in machine.event_names()


def test_praxions_own_write_beside_a_foreign_one_restores_neither(authorised: Machine) -> None:
    own = add_praxion_hook(authorised)
    foreign = add_foreign_hook(authorised)

    assert isinstance(returned(authorised), Disturbed)
    assert own.exists()
    assert foreign.exists()
    assert authorised.event_names()[-1] == "disturbance"


def test_a_second_disturbance_of_praxions_own_write_is_not_restored(authorised: Machine) -> None:
    add_praxion_hook(authorised)
    assert isinstance(returned(authorised), Restored)
    again = add_praxion_hook(authorised)

    found = returned(authorised)

    assert isinstance(found, Disturbed)
    assert found.number == 2
    assert again.exists()


def test_without_the_stamp_a_gate_composed_from_fewer_capabilities_is_not_restored(
    authorised: Machine,
) -> None:
    gate = write_hook(authorised, COMPOSED_SLOT, arch_only_gate())

    assert isinstance(returned(authorised), Disturbed)
    assert gate.exists()


# --- A restore that does not take ---------------------------------------------------------------


@pytest.fixture
def locked_hooks(authorised: Machine):
    """Praxion's own write in a hook directory no one may write, so the restore cannot take."""
    hook = add_praxion_hook(authorised)
    authorised.hooks.chmod(READ_ONLY_DIRECTORY)
    yield authorised, hook
    authorised.hooks.chmod(WRITABLE_DIRECTORY)


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes a directory whatever its mode")
def test_a_restore_that_does_not_take_stops_and_says_it_failed(locked_hooks) -> None:
    machine, hook = locked_hooks

    found = returned(machine)

    assert isinstance(found, Disturbed)
    assert hook.exists()
    assert machine.event_names()[-1] == "restore-failed"
    assert "failed" in found.report.full


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes a directory whatever its mode")
def test_a_failed_restore_is_not_tried_again_at_the_next_check(locked_hooks) -> None:
    machine, hook = locked_hooks
    returned(machine)
    machine.hooks.chmod(WRITABLE_DIRECTORY)

    again = returned(machine)

    assert isinstance(again, Disturbed)
    assert hook.exists()
    assert machine.event_names().count("restore-failed") == 1
