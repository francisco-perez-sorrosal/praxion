"""Tests for the driver's adapter to the shared-state library.

Each test builds a machine under `tmp_path`: a git checkout holding a pipeline directory, a Praxion
home, a Claude directory and a scratch HOME that the process sees through its environment, so the
library reads and writes nothing outside `tmp_path`. Git is the real one, started against that
HOME. A disturbance is a hook file added to the fixture checkout's own `.git/hooks`.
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
from _hook_files import PLUGIN_ROOT, planned_hook_files  # noqa: E402
from _project_contract import load_contract  # noqa: E402
from _shared_state import TakenBy  # noqa: E402
from _shared_state_store import NoReferenceError, PipelineStore  # noqa: E402
from _step_loop_environment import (  # noqa: E402
    Clean,
    Disturbed,
    OpenDisturbance,
    check_commit,
    check_return,
    ensure_reference,
    open_disturbance,
)
from install_git_hooks import ALL_HOOK_NAMES, FINALIZE_HOOK_NAMES  # noqa: E402

SLUG = "pipeline-one"
STEP, REQUEST, AGENT = "22", "s22-a1-implement", "implementer"
TIMEOUT_SECONDS = 120
FOREIGN_HOOK = "pre-rebase"
SECOND_FOREIGN_HOOK = "pre-push"
FOREIGN_BODY = "#!/bin/sh\necho a hook some other tool wrote\n"
EXIT_DONE = 0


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


def started(machine: Machine) -> Machine:
    assert ensure_reference(machine.task) is not None
    return machine


def add_foreign_hook(machine: Machine, name: str = FOREIGN_HOOK) -> Path:
    path = machine.hooks / name
    path.write_text(FOREIGN_BODY, encoding="utf-8")
    path.chmod(0o755)
    return path


def add_praxion_hook(machine: Machine) -> Path:
    """A hook slot holding the bytes the installed release's writer puts there: Praxion's own."""
    name = FINALIZE_HOOK_NAMES[0]
    planned = planned_hook_files(
        load_contract(PLUGIN_ROOT).gate_blocks, hook_names=ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT
    )
    path = machine.hooks / name
    path.write_bytes(planned[name][0])
    path.chmod(0o755)
    return path


def shared_state_verb(machine: Machine, verb: str, *extra: str) -> int:
    return shared_state.main([verb, SLUG, "--repo-root", str(machine.repo), *extra])


# --- the first-call reference -------------------------------------------------------------------


def test_the_first_call_takes_the_reference_and_says_so(machine: Machine) -> None:
    notice = ensure_reference(machine.task)

    assert notice is not None
    assert "reference" in notice.lower()
    assert SLUG in notice
    assert (machine.store / "reference.json").is_file()
    assert machine.event_names() == ["reference-taken"]


def test_the_reference_records_that_the_driver_took_it(machine: Machine) -> None:
    started(machine)

    stored = PipelineStore.for_task(machine.repo, SLUG).read_reference()

    assert stored.reference.taken_by is TakenBy.DRIVER_FIRST_CALL


def test_a_second_call_keeps_the_reference_and_says_nothing(machine: Machine) -> None:
    started(machine)
    before = (machine.store / "reference.json").read_bytes()

    assert ensure_reference(machine.task) is None
    assert (machine.store / "reference.json").read_bytes() == before
    assert machine.event_names() == ["reference-taken"]


def test_the_intake_reference_is_kept_by_the_first_call(machine: Machine) -> None:
    assert shared_state_verb(machine, "reference") == EXIT_DONE

    assert ensure_reference(machine.task) is None
    stored = PipelineStore.for_task(machine.repo, SLUG).read_reference()
    assert stored.reference.taken_by is TakenBy.INTAKE


def test_a_change_made_before_the_first_call_is_not_a_disturbance(machine: Machine) -> None:
    add_foreign_hook(machine)
    started(machine)

    assert check_return(machine.task, STEP, REQUEST, AGENT) == Clean()


# --- the two check points -----------------------------------------------------------------------


def test_an_undisturbed_machine_is_clean_at_both_check_points(machine: Machine) -> None:
    started(machine)

    assert check_return(machine.task, STEP, REQUEST, AGENT) == Clean()
    assert check_commit(machine.task, STEP, REQUEST) == Clean()
    assert machine.event_names() == ["reference-taken"]


def test_a_disturbed_return_logs_it_and_writes_the_full_report(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)

    verdict = check_return(machine.task, STEP, REQUEST, AGENT)

    assert isinstance(verdict, Disturbed)
    assert verdict.number == 1
    assert machine.event_names() == ["reference-taken", "disturbance"]
    assert verdict.report_path == machine.store / "DISTURBANCE_1.md"
    assert verdict.report_path.read_text(encoding="utf-8") == verdict.report.full
    assert f"hooks:{FOREIGN_HOOK}" in verdict.report.full
    assert "environment-disturbed" in verdict.report.short


def test_a_disturbed_return_names_the_step_and_the_agent(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)

    verdict = check_return(machine.task, STEP, REQUEST, AGENT)

    assert isinstance(verdict, Disturbed)
    assert f"step {STEP}" in verdict.report.full
    assert AGENT in verdict.report.full
    assert machine.events()[-1]["check_point"] == {
        "at": "step-return",
        "step": STEP,
        "request": REQUEST,
        "agent": AGENT,
    }


def test_a_disturbed_commit_says_the_difference_appeared_during_the_gate(
    machine: Machine,
) -> None:
    started(machine)
    add_foreign_hook(machine)

    verdict = check_commit(machine.task, STEP, REQUEST)

    assert isinstance(verdict, Disturbed)
    assert "during the gate's run" in verdict.report.full
    assert machine.events()[-1]["check_point"] == {
        "at": "step-commit",
        "step": STEP,
        "request": REQUEST,
    }


def test_the_same_state_found_again_re_reports_instead_of_opening_a_number(
    machine: Machine,
) -> None:
    started(machine)
    add_foreign_hook(machine)
    first = check_return(machine.task, STEP, REQUEST, AGENT)

    again = check_commit(machine.task, STEP, REQUEST)

    assert isinstance(first, Disturbed)
    assert isinstance(again, Disturbed)
    assert again.number == first.number == 1
    assert machine.event_names().count("disturbance") == 1
    assert not (machine.store / "DISTURBANCE_2.md").exists()


def test_a_different_state_opens_the_next_number(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    check_return(machine.task, STEP, REQUEST, AGENT)
    add_foreign_hook(machine, SECOND_FOREIGN_HOOK)

    second = check_return(machine.task, STEP, REQUEST, AGENT)

    assert isinstance(second, Disturbed)
    assert second.number == 2
    assert (machine.store / "DISTURBANCE_2.md").is_file()
    assert "Disturbance 1:" in second.report.full


def test_a_current_entry_the_check_cannot_read_is_a_disturbance(machine: Machine) -> None:
    hook = add_foreign_hook(machine)
    assert ensure_reference(machine.task) is not None
    hook.chmod(0)
    try:
        verdict = check_return(machine.task, STEP, REQUEST, AGENT)
    finally:
        hook.chmod(0o755)

    assert isinstance(verdict, Disturbed)
    assert f"hooks:{FOREIGN_HOOK}" in verdict.report.full


def test_a_check_restores_nothing_even_for_praxions_own_write(machine: Machine) -> None:
    started(machine)
    hook = add_praxion_hook(machine)

    verdict = check_return(machine.task, STEP, REQUEST, AGENT)

    assert isinstance(verdict, Disturbed)
    assert hook.exists()
    logged = machine.events()[-1]["changes"]
    assert [change["entry"] for change in logged] == [f"hooks:{hook.name}"]
    assert machine.event_names() == ["reference-taken", "disturbance"]


def test_a_check_never_reports_clean_without_a_reference(machine: Machine) -> None:
    with pytest.raises(NoReferenceError):
        check_return(machine.task, STEP, REQUEST, AGENT)
    with pytest.raises(NoReferenceError):
        check_commit(machine.task, STEP, REQUEST)


def test_a_clean_comparison_ends_the_open_disturbance(machine: Machine) -> None:
    started(machine)
    hook = add_foreign_hook(machine)
    check_return(machine.task, STEP, REQUEST, AGENT)
    hook.unlink()

    assert check_return(machine.task, STEP, REQUEST, AGENT) == Clean()
    assert machine.event_names()[-1] == "cleared"
    assert open_disturbance(machine.task) is None


def test_a_reference_a_clean_exit_closed_is_no_longer_compared(machine: Machine) -> None:
    started(machine)
    assert shared_state_verb(machine, "check", "--at", "exit") == EXIT_DONE
    add_foreign_hook(machine)

    assert check_return(machine.task, STEP, REQUEST, AGENT) == Clean()
    assert open_disturbance(machine.task) is None


# --- the reader the loop's decision is fed from --------------------------------------------------


def test_no_reference_means_no_open_disturbance_and_writes_nothing(machine: Machine) -> None:
    assert open_disturbance(machine.task) is None
    assert not machine.store.exists()


def test_a_clean_pipeline_has_no_open_disturbance(machine: Machine) -> None:
    started(machine)

    assert open_disturbance(machine.task) is None


def test_the_open_disturbance_names_its_number_step_and_report(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    check_commit(machine.task, STEP, REQUEST)

    assert open_disturbance(machine.task) == OpenDisturbance(
        1, STEP, machine.store / "DISTURBANCE_1.md"
    )


def test_a_disturbance_found_outside_the_loop_has_no_step(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    assert shared_state_verb(machine, "check") == 1

    opened = open_disturbance(machine.task)

    assert opened is not None
    assert opened.step is None
    assert opened.number == 1


def test_an_accepted_disturbance_is_no_longer_open_and_the_next_check_is_clean(
    machine: Machine,
) -> None:
    started(machine)
    add_foreign_hook(machine)
    check_return(machine.task, STEP, REQUEST, AGENT)
    assert shared_state_verb(machine, "accept") == EXIT_DONE

    assert open_disturbance(machine.task) is None
    assert check_return(machine.task, STEP, REQUEST, AGENT) == Clean()
