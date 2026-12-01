"""Tests for `shared_state.py`: every verb, its exit codes and what it leaves on disk.

Each test builds a machine under `tmp_path`: a git checkout holding a pipeline directory, a Praxion
home, a Claude directory and a scratch HOME, all passed to the command through its environment. The
command is run as a child process, the way the orchestrator and the hooks run it. Git is the real
one, started against the scratch HOME; nothing outside `tmp_path` is read or written.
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

from _hook_composition import COMPOSED_SLOT  # noqa: E402
from _hook_files import PLUGIN_ROOT, planned_hook_files  # noqa: E402
from _project_answers import Answers  # noqa: E402
from _project_contract import load_contract  # noqa: E402
from _project_stamp import NOT_RECORDED, STAMP_PATH, Profile, Stamp, render_stamp  # noqa: E402
from _project_surface import Capability, Mode, Placement  # noqa: E402
from install_git_hooks import ALL_HOOK_NAMES, FINALIZE_HOOK_NAMES  # noqa: E402

COMMAND = SCRIPTS / "shared_state.py"
SLUG = "pipeline-one"
TIMEOUT_SECONDS = 120
FOREIGN_HOOK = "pre-push"
FOREIGN_BODY = "#!/bin/sh\necho a hook some other tool wrote\n"
EXIT_DONE, EXIT_DISTURBED, EXIT_CANNOT_READ = 0, 1, 2


@dataclass(frozen=True)
class Machine:
    repo: Path
    home: Path
    env: dict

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
def machine(tmp_path: Path) -> Machine:
    home = tmp_path / "home"
    (home / ".praxion").mkdir(parents=True)
    (home / ".claude").mkdir()
    (home / ".claude" / "settings.json").write_text('{"theme": "dark"}\n', encoding="utf-8")
    (home / ".gitconfig").write_text("[commit]\n\tgpgsign = false\n", encoding="utf-8")
    env = {
        **{key: value for key, value in os.environ.items() if not key.startswith("PRAXION_")},
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"),
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    env.pop("CLAUDE_CONFIG_DIR", None)
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=env, timeout=TIMEOUT_SECONDS)
    (repo / ".ai-work" / SLUG).mkdir(parents=True)
    return Machine(repo, home, env)


def run(
    machine: Machine, verb: str, *extra: str, slug: str = SLUG, repo: Path | None = None
) -> subprocess.CompletedProcess:
    root = machine.repo if repo is None else repo
    return subprocess.run(
        [sys.executable, str(COMMAND), verb, slug, "--repo-root", str(root), *extra],
        capture_output=True,
        text=True,
        cwd=machine.repo,
        env=machine.env,
        timeout=TIMEOUT_SECONDS,
    )


def started(machine: Machine) -> Machine:
    assert run(machine, "reference").returncode == EXIT_DONE
    return machine


def add_foreign_hook(machine: Machine) -> Path:
    path = machine.hooks / FOREIGN_HOOK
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


def tree(root: Path) -> dict:
    return {
        str(path.relative_to(root)): path.read_bytes() if path.is_file() else None
        for path in sorted(root.rglob("*"))
    }


# --- reference and status -----------------------------------------------------------------------


def test_the_command_is_executable_so_the_installer_links_it() -> None:
    assert os.access(COMMAND, os.X_OK)


def test_reference_keeps_the_machine_and_a_check_finds_it_clean(machine: Machine) -> None:
    taken = run(machine, "reference")
    assert taken.returncode == EXIT_DONE
    assert (machine.store / "reference.json").is_file()
    assert machine.event_names() == ["reference-taken"]
    assert run(machine, "check").returncode == EXIT_DONE


def test_a_second_reference_keeps_the_first(machine: Machine) -> None:
    started(machine)
    before = (machine.store / "reference.json").read_bytes()
    again = run(machine, "reference")
    assert again.returncode == EXIT_DONE
    assert "already holds a reference" in again.stdout
    assert (machine.store / "reference.json").read_bytes() == before


def test_reference_for_a_slug_with_no_pipeline_directory_exits_2(machine: Machine) -> None:
    done = run(machine, "reference", slug="no-such-pipeline")
    assert done.returncode == EXIT_CANNOT_READ
    assert "does not exist" in done.stderr


def test_an_unreadable_entry_stops_the_reference_with_exit_2_naming_it(machine: Machine) -> None:
    hook = add_foreign_hook(machine)
    hook.chmod(0)
    try:
        done = run(machine, "reference")
    finally:
        hook.chmod(0o755)
    assert done.returncode == EXIT_CANNOT_READ
    assert f"hooks:{FOREIGN_HOOK}" in done.stderr
    assert not (machine.store / "reference.json").exists()


def test_a_plugin_cache_root_is_refused(machine: Machine, tmp_path: Path) -> None:
    cache = tmp_path / "home" / ".claude" / "plugins" / "cache" / "owner" / "praxion" / "1.0.0"
    cache.mkdir(parents=True)
    done = run(machine, "check", repo=cache)
    assert done.returncode == EXIT_CANNOT_READ
    assert "plugin cache" in done.stderr


def test_a_usage_error_exits_2(machine: Machine) -> None:
    assert run(machine, "check", "--at", "nowhere").returncode == EXIT_CANNOT_READ
    assert run(machine, "check", "--at", "agent-return").returncode == EXIT_CANNOT_READ


def test_check_without_a_reference_exits_2_and_never_reports_clean(machine: Machine) -> None:
    done = run(machine, "check")
    assert done.returncode == EXIT_CANNOT_READ
    assert "no reference" in done.stderr


def test_status_prints_the_counts_and_the_authorisation_and_writes_nothing(
    machine: Machine,
) -> None:
    started(machine)
    add_foreign_hook(machine)
    run(machine, "check")
    before = tree(machine.repo / ".ai-work")
    done = run(machine, "status")
    assert done.returncode == EXIT_DONE
    assert "disturbances=1 unattended-restores=0 attended-restores=0 false-stops=0" in done.stdout
    assert "restores-authorised=no" in done.stdout
    assert tree(machine.repo / ".ai-work") == before


def restored_lines(machine: Machine) -> list[str]:
    return [x for x in run(machine, "status").stdout.splitlines() if x.startswith("restored ")]


def test_status_with_no_restore_prints_the_counts_and_no_restored_line(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    run(machine, "check")
    assert restored_lines(machine) == []


def test_status_prints_one_attended_restored_line_after_the_counts_line(machine: Machine) -> None:
    started(machine)
    hook = add_praxion_hook(machine)
    run(machine, "check")
    run(machine, "restore")
    restored = machine.events()[-1]

    lines = run(machine, "status").stdout.splitlines()
    assert lines[1].startswith("shared-state: disturbances=1")
    assert lines[2:] == [
        f"restored n=1 at=recheck when={restored['at']} entries=hooks:{hook.name} "
        f"reference={restored['reference_fp']} disturbed={restored['disturbed_fp']} mode=attended"
    ]
    assert "#!/bin" not in lines[2]


# --- authorise ----------------------------------------------------------------------------------


def test_authorise_is_recorded_once_and_status_says_so(machine: Machine) -> None:
    started(machine)
    assert run(machine, "authorise").returncode == EXIT_DONE
    again = run(machine, "authorise")
    assert again.returncode == EXIT_DONE
    assert "already" in again.stdout
    assert machine.event_names().count("authorised") == 1
    assert "restores-authorised=yes" in run(machine, "status").stdout


def test_authorise_without_a_reference_takes_it_first_then_records_the_yes(
    machine: Machine,
) -> None:
    assert run(machine, "authorise").returncode == EXIT_DONE
    assert machine.event_names() == ["reference-taken", "authorised"]
    assert run(machine, "check").returncode == EXIT_DONE


def test_authorise_for_a_slug_with_no_pipeline_directory_exits_2(machine: Machine) -> None:
    done = run(machine, "authorise", slug="no-such-pipeline")
    assert done.returncode == EXIT_CANNOT_READ
    assert "does not exist" in done.stderr


# --- check --------------------------------------------------------------------------------------


def test_check_reports_a_changed_entry_logs_it_and_stores_the_full_report(
    machine: Machine,
) -> None:
    started(machine)
    add_foreign_hook(machine)
    done = run(machine, "check")
    assert done.returncode == EXIT_DISTURBED
    assert f"hooks:{FOREIGN_HOOK}" in done.stdout
    assert "environment-disturbed" in done.stdout
    assert (machine.store / "DISTURBANCE_1.md").is_file()
    assert machine.event_names() == ["reference-taken", "disturbance"]


def test_the_same_state_found_again_is_one_disturbance(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    run(machine, "check")
    again = run(machine, "check")
    assert again.returncode == EXIT_DISTURBED
    assert machine.event_names().count("disturbance") == 1


def test_a_current_entry_the_check_cannot_read_is_a_disturbance_naming_it(
    machine: Machine,
) -> None:
    hook = add_foreign_hook(machine)
    started_without = run(machine, "reference")
    assert started_without.returncode == EXIT_DONE
    hook.chmod(0)
    try:
        done = run(machine, "check")
    finally:
        hook.chmod(0o755)
    assert done.returncode == EXIT_DISTURBED
    assert f"hooks:{FOREIGN_HOOK}" in done.stdout


def test_check_json_is_one_object_naming_each_entry(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    done = run(machine, "check", "--json")
    answer = json.loads(done.stdout)
    assert answer["outcome"] == "disturbed"
    assert [entry["entry"] for entry in answer["entries"]] == [f"hooks:{FOREIGN_HOOK}"]
    assert answer["entries"][0]["unattended"] is False
    assert Path(answer["report"]).is_file()


def test_a_later_check_that_finds_the_reference_again_logs_cleared(machine: Machine) -> None:
    started(machine)
    hook = add_foreign_hook(machine)
    run(machine, "check")
    hook.unlink()
    done = run(machine, "check")
    assert done.returncode == EXIT_DONE
    assert machine.event_names()[-1] == "cleared"


@pytest.mark.parametrize("name", ["settings.json", "plugins/installed_plugins.json"])
def test_a_write_behind_a_linked_claude_file_is_a_disturbance_that_clears(
    machine: Machine, tmp_path: Path, name: str
) -> None:
    target = tmp_path / "dotfiles" / "target.json"
    target.parent.mkdir()
    target.write_bytes(b"first")
    link = machine.home / ".claude" / name
    link.parent.mkdir(parents=True, exist_ok=True)
    link.unlink(missing_ok=True)
    link.symlink_to(target)
    started(machine)

    target.write_bytes(b"second")
    disturbed = run(machine, "check")
    target.write_bytes(b"first")
    cleared = run(machine, "check")

    assert disturbed.returncode == EXIT_DISTURBED
    assert f"claude:{name}" in disturbed.stdout
    assert "bytes-changed" in disturbed.stdout
    assert cleared.returncode == EXIT_DONE
    assert machine.event_names()[-1] == "cleared"


def test_a_reference_stored_before_the_change_reads_clean_on_an_unchanged_linked_machine(
    machine: Machine, tmp_path: Path
) -> None:
    target = tmp_path / "dotfiles" / "settings.json"
    target.parent.mkdir()
    target.write_bytes(b"{}")
    settings = machine.home / ".claude" / "settings.json"
    settings.unlink()
    settings.symlink_to(target)
    started(machine)
    stored = machine.store / "reference.json"
    reference = json.loads(stored.read_text(encoding="utf-8"))
    entry = next(e for e in reference["entries"] if e["entry"] == "claude:settings.json")
    entry["state"].pop("target_recorded")
    entry["state"]["target_digest"] = None
    stored.write_text(json.dumps(reference), encoding="utf-8")

    assert run(machine, "check").returncode == EXIT_DONE


def test_an_agent_return_check_names_the_agent(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    done = run(machine, "check", "--at", "agent-return", "--agent", "test-engineer")
    assert done.returncode == EXIT_DISTURBED
    assert "test-engineer" in done.stdout


def test_a_state_stores_history_is_not_watched(machine: Machine) -> None:
    store = machine.home / ".praxion" / "sidecars" / "project-one"
    store.mkdir(parents=True)
    (store / "log.txt").write_text("one\n", encoding="utf-8")
    started(machine)
    (store / "log.txt").write_text("one\ntwo\n", encoding="utf-8")
    assert run(machine, "check").returncode == EXIT_DONE


# --- accept -------------------------------------------------------------------------------------


def test_accept_makes_the_reported_entries_the_reference_and_counts_a_false_stop(
    machine: Machine,
) -> None:
    started(machine)
    add_foreign_hook(machine)
    run(machine, "check")
    accepted = run(machine, "accept")
    assert accepted.returncode == EXIT_DONE
    assert run(machine, "check").returncode == EXIT_DONE
    assert "false-stops=1" in run(machine, "status").stdout
    assert machine.event_names().count("accepted") == 1


def test_a_second_change_after_an_acceptance_names_only_the_new_entry(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    run(machine, "check")
    run(machine, "accept")
    other = machine.hooks / "pre-rebase"
    other.write_text(FOREIGN_BODY, encoding="utf-8")
    other.chmod(0o755)
    done = run(machine, "check", "--json")
    names = [entry["entry"] for entry in json.loads(done.stdout)["entries"]]
    assert names == ["hooks:pre-rebase"]


def test_accept_with_no_open_disturbance_exits_2(machine: Machine) -> None:
    started(machine)
    assert run(machine, "accept").returncode == EXIT_CANNOT_READ


def test_accept_refuses_a_state_that_moved_since_it_was_reported(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    run(machine, "check")
    later = machine.hooks / "pre-rebase"
    later.write_text(FOREIGN_BODY, encoding="utf-8")
    refused = run(machine, "accept")
    assert refused.returncode == EXIT_DISTURBED
    assert "run `check`" in refused.stderr
    assert "accepted" not in machine.event_names()


# --- restore ------------------------------------------------------------------------------------


def test_restore_puts_back_praxions_own_write_and_counts_an_attended_restore(
    machine: Machine,
) -> None:
    started(machine)
    hook = add_praxion_hook(machine)
    assert run(machine, "check").returncode == EXIT_DISTURBED
    restored = run(machine, "restore")
    assert restored.returncode == EXIT_DONE
    assert not hook.exists()
    assert run(machine, "check").returncode == EXIT_DONE
    assert "attended-restores=1" in run(machine, "status").stdout


def test_restore_leaves_a_change_that_is_not_praxions_own(machine: Machine) -> None:
    started(machine)
    foreign = add_foreign_hook(machine)
    run(machine, "check")
    done = run(machine, "restore")
    assert done.returncode == EXIT_DISTURBED
    assert foreign.exists()
    assert "restored" not in machine.event_names()


def test_a_restore_that_leaves_another_entry_differing_is_not_reported_as_restored(
    machine: Machine,
) -> None:
    started(machine)
    add_praxion_hook(machine)
    foreign = add_foreign_hook(machine)
    run(machine, "check")
    done = run(machine, "restore")
    assert done.returncode == EXIT_DISTURBED
    assert foreign.exists()
    assert machine.event_names()[-1] == "restore-failed"


def add_gate_composed_from_arch_only(machine: Machine) -> Path:
    """The commit gate `apply` composes for a project whose stamp chose arch alone: bytes the
    contract's whole capability set never composes."""
    contract = load_contract(PLUGIN_ROOT)
    arch = {"arch": contract.gate_blocks["arch"]}
    chosen = planned_hook_files(arch, hook_names=ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT)
    whole = planned_hook_files(
        contract.gate_blocks, hook_names=ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT
    )
    (only,) = set(chosen[COMPOSED_SLOT]) - set(whole[COMPOSED_SLOT])
    path = machine.hooks / COMPOSED_SLOT
    path.write_bytes(only)
    path.chmod(0o755)
    return path


def stamp_choosing_arch_only(machine: Machine) -> None:
    answers = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE, Capability.ARCH}))
    stamp = Stamp(load_contract(PLUGIN_ROOT).version, Profile.MANAGED, NOT_RECORDED, answers)
    path = machine.repo / STAMP_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(render_stamp(stamp))


def test_a_gate_composed_from_the_capabilities_the_stamp_chose_is_praxions_own(
    machine: Machine,
) -> None:
    stamp_choosing_arch_only(machine)
    started(machine)
    gate = add_gate_composed_from_arch_only(machine)

    reported = json.loads(run(machine, "check", "--json").stdout)

    assert [entry["unattended"] for entry in reported["entries"]] == [True]
    assert run(machine, "restore").returncode == EXIT_DONE
    assert not gate.exists()


def test_without_a_stamp_a_gate_composed_from_fewer_capabilities_is_not_praxions_own(
    machine: Machine,
) -> None:
    started(machine)
    add_gate_composed_from_arch_only(machine)

    reported = json.loads(run(machine, "check", "--json").stdout)

    assert [entry["unattended"] for entry in reported["entries"]] == [False]


def test_restore_with_no_open_disturbance_exits_2(machine: Machine) -> None:
    started(machine)
    assert run(machine, "restore").returncode == EXIT_CANNOT_READ


# --- the exit -----------------------------------------------------------------------------------


def test_the_exit_check_never_restores_and_calls_an_unreported_difference_a_miss(
    machine: Machine,
) -> None:
    started(machine)
    hook = add_praxion_hook(machine)
    done = run(machine, "check", "--at", "exit")
    assert done.returncode == EXIT_DISTURBED
    assert hook.exists()
    assert "the per-step checks missed" in done.stdout
    assert machine.events()[-1]["missed"] == [f"hooks:{hook.name}"]


def test_a_difference_a_per_step_check_already_reported_is_not_a_miss(machine: Machine) -> None:
    started(machine)
    add_foreign_hook(machine)
    run(machine, "check")
    done = run(machine, "check", "--at", "exit")
    assert done.returncode == EXIT_DISTURBED
    assert "missed" not in done.stdout
    assert machine.events()[-1]["missed"] == []


def test_a_clean_exit_closes_the_reference_and_prints_the_counts_line(machine: Machine) -> None:
    started(machine)
    done = run(machine, "check", "--at", "exit")
    assert done.returncode == EXIT_DONE
    assert "shared-state: disturbances=0" in done.stdout
    assert machine.events()[-1]["outcome"] == "clean"
    assert run(machine, "check").returncode == EXIT_CANNOT_READ
