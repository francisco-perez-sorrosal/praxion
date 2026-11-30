"""Tests for `_shared_state_restore.py`: recognising Praxion's own writes and putting them back.

Every machine lives under `tmp_path`: a fixture git common directory (hooks, a wrapper directory, a
configuration file), a Praxion home, a Claude directory and a checkout holding the pipeline's store.
Git is the real one, started against a scratch HOME. Nothing outside `tmp_path` is read or written.
"""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _contract_machinery import SHIM_NAME  # noqa: E402
from _hook_composition import COMPOSED_SLOT  # noqa: E402
from _hook_files import GATE_FILENAME, PLUGIN_ROOT, planned_hook_files  # noqa: E402
from _project_renders import read_past_digests  # noqa: E402
from _shared_state import (  # noqa: E402
    HOOKS_PATH_KEY,
    MERGE_ARGUMENTS,
    MERGE_DRIVER_KEY,
    MERGE_SCRIPT,
    Absent,
    Change,
    ChangeKind,
    Entry,
    File,
    Locations,
    NotPraxionOwn,
    OwnKind,
    PraxionOwn,
    Refusal,
    Surface,
    TakenBy,
    compare,
    judge,
    take_reference,
)
from _shared_state_capture import (  # noqa: E402
    HOOKS_DIRNAME,
    PRAXION_HOOKS_DIRNAME,
    capture,
)
from _shared_state_report import ReportedChange  # noqa: E402
from _shared_state_restore import (  # noqa: E402
    Restored,
    RestoreFailed,
    gather_recognisers,
    restore,
)
from _shared_state_store import PipelineStore, gather_blobs  # noqa: E402
from install_git_hooks import ALL_HOOK_NAMES, DELEGATE_RECORD_FILENAME  # noqa: E402

RUNNING_AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
needs_non_root = pytest.mark.skipif(
    RUNNING_AS_ROOT, reason="root writes into a read-only directory"
)

SLUG = "pipeline"
BLOCKS = {"quality": "echo quality\n"}
OLD_GATE = b"#!/bin/sh\n# an earlier release's commit gate\n"
CHANGED = b"#!/bin/sh\n# written during the step\n"
DRIVER = f'"/elsewhere/praxion-run" {MERGE_SCRIPT} {MERGE_ARGUMENTS}'
OLD_DRIVER = f"python3 scripts/{MERGE_SCRIPT} {MERGE_ARGUMENTS}"
WRAPPER_DELEGATE = "/somewhere/husky"

HOOK = Entry(Surface.HOOKS, COMPOSED_SLOT)
WRAPPER_HOOK = Entry(Surface.PRAXION_HOOKS, GATE_FILENAME)
DRIVER_KEY = Entry(Surface.GIT_CONFIG, MERGE_DRIVER_KEY)
HOOKS_PATH = Entry(Surface.GIT_CONFIG, HOOKS_PATH_KEY)
OTHER_KEY = Entry(Surface.GIT_CONFIG, "user.email")


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


@dataclass
class Machine:
    """One fixture machine and the pipeline store that holds its reference."""

    root: Path

    @property
    def common(self) -> Path:
        return self.root / "common"

    @property
    def locations(self) -> Locations:
        return Locations(
            checkout=self.root / "checkout",
            common_dir=self.common,
            praxion_home=self.root / "praxion-home",
            claude_dir=self.root / "claude",
        )

    @property
    def store(self) -> PipelineStore:
        return PipelineStore.for_task(self.root / "checkout", SLUG)

    def hook(self, name: str = COMPOSED_SLOT, surface: str = HOOKS_DIRNAME) -> Path:
        return self.common / surface / name

    def put(self, path: Path, body: bytes, executable: bool = True) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        path.chmod(0o755 if executable else 0o644)
        return path

    def set_key(self, key: str, *values: str) -> None:
        for value in values:
            self.git_config("--add", key, value)

    def git_config(self, *arguments: str) -> str:
        done = subprocess.run(
            ["git", "config", "--file", str(self.common / "config"), *arguments],
            cwd=str(self.common),
            capture_output=True,
            text=True,
            check=False,
        )
        return done.stdout.strip()

    def key_values(self, key: str) -> list[str]:
        return self.git_config("--get-all", key).splitlines()

    def reading(self):
        return capture(self.locations, ())

    def take_reference(self) -> None:
        self.store.create_reference(*self._reference())

    def retake_reference(self) -> None:
        """Make what the machine holds now the reference, as an acceptance would."""
        self.store.replace_reference(*self._reference())

    def _reference(self):
        reference = take_reference(self.reading(), "2026-01-01T00:00:00Z", TakenBy.INTAKE)
        return reference, gather_blobs(reference)

    def disturbance(self) -> tuple[Change, ...]:
        return compare(self.store.read_reference().reference, self.reading())

    def own(self, *entries: Entry) -> list[ReportedChange]:
        """The named entries' current changes, each stood in for as Praxion's own."""
        changes = {change.entry: change for change in self.disturbance()}
        return [
            ReportedChange(changes[entry], PraxionOwn(OwnKind.COMPOSED_HOOK)) for entry in entries
        ]


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    """Two hooks, a wrapper-directory hook, a configuration file and a reference over all of it."""
    fixture = Machine(tmp_path / "machine")
    fixture.put(fixture.hook(), OLD_GATE)
    fixture.put(fixture.hook("post-merge"), b"#!/bin/sh\n# finalize\n")
    fixture.put(fixture.hook(GATE_FILENAME, PRAXION_HOOKS_DIRNAME), OLD_GATE)
    fixture.set_key(OTHER_KEY.name, "someone@example.invalid")
    fixture.set_key(HOOKS_PATH_KEY, "hooks")
    fixture.take_reference()
    return fixture


def tree(root: Path) -> dict[str, str]:
    """Every path under `root` with its kind and bytes' digest: what 'untouched' means."""
    found = {}
    for path in sorted(root.rglob("*")):
        key = str(path.relative_to(root))
        if path.is_symlink():
            found[key] = f"link:{os.readlink(path)}"
        elif path.is_file():
            found[key] = f"file:{sha(path.read_bytes())}:{stat.S_IMODE(path.stat().st_mode):o}"
        else:
            found[key] = "dir"
    return found


# -- Every restore kind, byte for byte ---------------------------------------------------------


@pytest.mark.parametrize("executable", [True, False], ids=["executable", "not executable"])
def test_a_changed_hook_comes_back_with_its_bytes_and_executable_bit(machine, executable):
    machine.put(machine.hook(), OLD_GATE, executable=executable)
    machine.retake_reference()
    machine.put(machine.hook(), CHANGED, executable=not executable)

    outcome = restore(machine.store, machine.own(HOOK))

    assert isinstance(outcome, Restored)
    assert machine.hook().read_bytes() == OLD_GATE
    assert bool(machine.hook().stat().st_mode & stat.S_IXUSR) is executable


def test_a_hook_praxion_added_is_removed(machine):
    machine.put(machine.hook("pre-push"), CHANGED)

    outcome = restore(machine.store, machine.own(Entry(Surface.HOOKS, "pre-push")))

    assert isinstance(outcome, Restored)
    assert not machine.hook("pre-push").exists()


def test_a_hook_the_pipeline_removed_is_recreated_from_the_stored_bytes(machine):
    machine.hook("post-merge").unlink()

    outcome = restore(machine.store, machine.own(Entry(Surface.HOOKS, "post-merge")))

    assert isinstance(outcome, Restored)
    assert machine.hook("post-merge").read_bytes() == b"#!/bin/sh\n# finalize\n"
    assert machine.hook("post-merge").stat().st_mode & stat.S_IXUSR


def test_a_file_replaced_by_a_link_comes_back_as_a_file(machine):
    machine.hook().unlink()
    machine.hook().symlink_to("/elsewhere/dispatcher")

    outcome = restore(machine.store, machine.own(HOOK))

    assert isinstance(outcome, Restored)
    assert not machine.hook().is_symlink()
    assert machine.hook().read_bytes() == OLD_GATE


def test_a_link_comes_back_with_its_target_after_becoming_a_file(tmp_path):
    fixture = Machine(tmp_path / "linked")
    (fixture.common / HOOKS_DIRNAME).mkdir(parents=True)
    fixture.hook("post-merge").symlink_to("../dispatcher.sh")
    fixture.take_reference()
    fixture.hook("post-merge").unlink()
    fixture.put(fixture.hook("post-merge"), CHANGED)

    outcome = restore(fixture.store, fixture.own(Entry(Surface.HOOKS, "post-merge")))

    assert isinstance(outcome, Restored)
    assert os.readlink(fixture.hook("post-merge")) == "../dispatcher.sh"


def test_a_retargeted_link_points_where_the_reference_pointed(tmp_path):
    fixture = Machine(tmp_path / "retargeted")
    (fixture.common / HOOKS_DIRNAME).mkdir(parents=True)
    fixture.hook("post-merge").symlink_to("../dispatcher.sh")
    fixture.take_reference()
    fixture.hook("post-merge").unlink()
    fixture.hook("post-merge").symlink_to("/elsewhere/other.sh")

    outcome = restore(fixture.store, fixture.own(Entry(Surface.HOOKS, "post-merge")))

    assert isinstance(outcome, Restored)
    assert os.readlink(fixture.hook("post-merge")) == "../dispatcher.sh"


def test_a_directory_replaced_by_a_file_comes_back_as_a_directory(tmp_path):
    fixture = Machine(tmp_path / "directory")
    (fixture.hook("sample.d")).mkdir(parents=True)
    fixture.take_reference()
    fixture.hook("sample.d").rmdir()
    fixture.put(fixture.hook("sample.d"), CHANGED)

    outcome = restore(fixture.store, fixture.own(Entry(Surface.HOOKS, "sample.d")))

    assert isinstance(outcome, Restored)
    assert fixture.hook("sample.d").is_dir()


def test_a_changed_wrapper_directory_file_comes_back(machine):
    machine.put(machine.hook(GATE_FILENAME, PRAXION_HOOKS_DIRNAME), CHANGED)

    outcome = restore(machine.store, machine.own(WRAPPER_HOOK))

    assert isinstance(outcome, Restored)
    assert machine.hook(GATE_FILENAME, PRAXION_HOOKS_DIRNAME).read_bytes() == OLD_GATE


def test_a_changed_key_is_set_back_to_the_reference_values(machine):
    machine.set_key(MERGE_DRIVER_KEY, OLD_DRIVER)
    machine.retake_reference()
    machine.git_config("--replace-all", MERGE_DRIVER_KEY, DRIVER)

    outcome = restore(machine.store, machine.own(DRIVER_KEY))

    assert isinstance(outcome, Restored)
    assert machine.key_values(MERGE_DRIVER_KEY) == [OLD_DRIVER]


def test_a_key_the_reference_lacked_is_absent_again(machine):
    machine.set_key(MERGE_DRIVER_KEY, DRIVER)

    outcome = restore(machine.store, machine.own(DRIVER_KEY))

    assert isinstance(outcome, Restored)
    assert machine.key_values(MERGE_DRIVER_KEY) == []


def test_a_key_with_several_values_keeps_them_in_order(machine):
    machine.git_config("--unset-all", HOOKS_PATH_KEY)
    machine.set_key(HOOKS_PATH_KEY, "second", "first")
    machine.retake_reference()
    machine.git_config("--replace-all", HOOKS_PATH_KEY, "other")

    outcome = restore(machine.store, machine.own(HOOKS_PATH))

    assert isinstance(outcome, Restored)
    assert machine.key_values(HOOKS_PATH_KEY) == ["second", "first"]


def test_other_keys_are_left_as_they_are(machine):
    machine.set_key(MERGE_DRIVER_KEY, DRIVER)
    machine.set_key("branch.work.vscode-merge-base", "origin/main")

    restore(machine.store, machine.own(DRIVER_KEY))

    assert machine.key_values(OTHER_KEY.name) == ["someone@example.invalid"]
    assert machine.key_values("branch.work.vscode-merge-base") == ["origin/main"]


def test_the_outcome_names_the_entries_that_were_put_back(machine):
    machine.put(machine.hook(), CHANGED)
    machine.set_key(MERGE_DRIVER_KEY, DRIVER)

    outcome = restore(machine.store, machine.own(HOOK, DRIVER_KEY))

    assert outcome == Restored((HOOK, DRIVER_KEY))


def test_only_the_common_directory_is_written(machine):
    outside = machine.root / "outside"
    machine.put(outside / "praxion-home" / "projects.json", b"{}")
    machine.put(machine.locations.claude_dir / "settings.json", b"{}")
    machine.retake_reference()
    machine.put(machine.hook(), CHANGED)
    before = (tree(outside), tree(machine.locations.claude_dir))

    restore(machine.store, machine.own(HOOK))

    assert (tree(outside), tree(machine.locations.claude_dir)) == before


# -- Older releases are restored, never upgraded ----------------------------------------------


def test_an_older_releases_hooks_come_back_instead_of_the_installed_composition(machine):
    installed = planned_hook_files(BLOCKS, hook_names=ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT)
    machine.put(machine.hook(), installed[COMPOSED_SLOT][0])
    recognisers = gather_recognisers(
        machine.locations, machine.disturbance(), blocks=BLOCKS, plugin_root=PLUGIN_ROOT
    )
    (change,) = machine.disturbance()
    verdict = judge(change, recognisers)
    assert verdict == PraxionOwn(OwnKind.COMPOSED_HOOK)

    outcome = restore(machine.store, [ReportedChange(change, verdict)])

    assert isinstance(outcome, Restored)
    assert machine.hook().read_bytes() == OLD_GATE


# -- Refusals and failures ---------------------------------------------------------------------


def test_a_change_that_is_not_praxions_own_is_refused_and_nothing_is_written(machine):
    machine.put(machine.hook(), CHANGED)
    (change,) = machine.disturbance()

    outcome = restore(machine.store, [ReportedChange(change, NotPraxionOwn(Refusal.FOREIGN_BYTES))])

    assert outcome == RestoreFailed(f"{HOOK.label} is not Praxion's own (foreign-bytes)")
    assert machine.hook().read_bytes() == CHANGED


def test_one_change_that_is_not_praxions_own_stops_the_whole_batch(machine):
    machine.put(machine.hook(), CHANGED)
    machine.set_key(MERGE_DRIVER_KEY, DRIVER)
    own, key = machine.own(HOOK, DRIVER_KEY)
    refused = ReportedChange(key.change, NotPraxionOwn(Refusal.VALUE_NOT_A_PRAXION_SHAPE))

    outcome = restore(machine.store, [own, refused])

    assert isinstance(outcome, RestoreFailed)
    assert machine.hook().read_bytes() == CHANGED


@needs_non_root
def test_a_read_only_hook_directory_ends_as_a_failed_restore(machine):
    machine.put(machine.hook(), CHANGED)
    changes = machine.own(HOOK)
    hooks = machine.common / HOOKS_DIRNAME
    hooks.chmod(0o500)
    try:
        outcome = restore(machine.store, changes)
    finally:
        hooks.chmod(0o700)

    assert isinstance(outcome, RestoreFailed)
    assert HOOK.label in outcome.reason
    assert machine.hook().read_bytes() == CHANGED


def test_a_restore_that_leaves_another_entry_changed_is_a_failed_restore(machine):
    machine.put(machine.hook(), CHANGED)
    machine.put(machine.hook("pre-push"), CHANGED)

    outcome = restore(machine.store, machine.own(HOOK))

    assert outcome == RestoreFailed(
        f"the state still differs from the reference: {Entry(Surface.HOOKS, 'pre-push').label}"
    )
    assert machine.hook().read_bytes() == OLD_GATE


def test_a_missing_stored_copy_stops_the_restore_before_anything_is_written(machine):
    machine.put(machine.hook(), CHANGED)
    machine.hook("post-merge").unlink()
    changes = machine.own(HOOK, Entry(Surface.HOOKS, "post-merge"))
    (machine.store.blobs_dir / sha(b"#!/bin/sh\n# finalize\n")).unlink()

    outcome = restore(machine.store, changes)

    assert isinstance(outcome, RestoreFailed)
    assert machine.hook().read_bytes() == CHANGED


def test_a_pipeline_without_a_reference_cannot_restore(tmp_path):
    fixture = Machine(tmp_path / "bare")
    fixture.put(fixture.hook(), CHANGED)
    change = Change(HOOK, Absent(), File(sha(CHANGED), True), ChangeKind.ADDED)

    outcome = restore(fixture.store, [ReportedChange(change, PraxionOwn(OwnKind.COMPOSED_HOOK))])

    assert isinstance(outcome, RestoreFailed)
    assert fixture.hook().read_bytes() == CHANGED


@pytest.mark.parametrize("name", ["../escape", "a/b", "..", "."])
def test_a_name_that_would_leave_its_directory_is_refused(tmp_path, name):
    fixture = Machine(tmp_path / "escape")
    fixture.put(fixture.hook(), OLD_GATE)
    fixture.take_reference()
    entry = Entry(Surface.HOOKS, name)
    change = Change(entry, Absent(), File(sha(CHANGED), True), ChangeKind.ADDED)
    before = tree(fixture.root)

    outcome = restore(fixture.store, [ReportedChange(change, PraxionOwn(OwnKind.COMPOSED_HOOK))])

    assert isinstance(outcome, RestoreFailed)
    assert "does not name a file directly in its directory" in outcome.reason
    assert tree(fixture.root) == before


def test_a_surface_a_restore_never_writes_is_refused(machine):
    entry = Entry(Surface.CLAUDE, "settings.json")
    change = Change(entry, Absent(), File(sha(CHANGED), False), ChangeKind.ADDED)

    outcome = restore(machine.store, [ReportedChange(change, PraxionOwn(OwnKind.COMPOSED_HOOK))])

    assert outcome == RestoreFailed(
        f"{entry.label} is outside the git common directory's hooks and keys"
    )


def test_a_key_value_git_config_cannot_be_handed_is_refused(machine):
    machine.git_config("--unset-all", HOOKS_PATH_KEY)
    machine.set_key(HOOKS_PATH_KEY, "-dash")
    machine.retake_reference()
    machine.git_config("--replace-all", HOOKS_PATH_KEY, "other")

    outcome = restore(machine.store, machine.own(HOOKS_PATH))

    assert isinstance(outcome, RestoreFailed)
    assert machine.key_values(HOOKS_PATH_KEY) == ["other"]


# -- The edge: what `judge` recognises ---------------------------------------------------------


def gathered(machine: Machine, *changes: Change, plugin_root: Path = PLUGIN_ROOT):
    return gather_recognisers(machine.locations, changes, blocks=BLOCKS, plugin_root=plugin_root)


def test_the_recognisers_hold_the_installed_releases_planned_bytes_for_each_slot(machine):
    recognisers = gathered(machine)

    expected = planned_hook_files(BLOCKS, hook_names=ALL_HOOK_NAMES, plugin_root=PLUGIN_ROOT)
    assert dict(recognisers.planned_hooks) == dict(expected)
    assert len(recognisers.planned_hooks[COMPOSED_SLOT]) == 2, "the bare installer's gate too"
    assert SHIM_NAME in recognisers.planned_hooks


def test_the_recognisers_hold_the_gate_digests_the_history_records(machine):
    recognisers = gathered(machine)

    assert recognisers.recorded_gate_digests == read_past_digests(PLUGIN_ROOT).hooks[COMPOSED_SLOT]
    assert recognisers.recorded_gate_digests


def test_a_plugin_root_without_a_history_recognises_no_earlier_gate(machine, tmp_path):
    recognisers = gathered(machine, plugin_root=tmp_path / "no-history")

    assert recognisers.recorded_gate_digests == frozenset()


def test_the_recognisers_name_this_projects_two_hook_directories(machine):
    recognisers = gathered(machine)

    assert recognisers.hooks_dir == machine.common / HOOKS_DIRNAME
    assert recognisers.praxion_hooks_dir == machine.common / PRAXION_HOOKS_DIRNAME


def test_wrapper_directory_files_are_planned_only_from_a_recorded_delegate(machine):
    assert dict(gathered(machine).planned_praxion_hooks) == {}

    machine.put(
        machine.common / PRAXION_HOOKS_DIRNAME / DELEGATE_RECORD_FILENAME,
        WRAPPER_DELEGATE.encode(),
    )

    planned = gathered(machine).planned_praxion_hooks
    assert set(planned) == {SHIM_NAME, GATE_FILENAME, *ALL_HOOK_NAMES}


def test_a_plugin_root_a_value_names_counts_only_when_it_holds_the_merge_script(machine, tmp_path):
    holding, empty = tmp_path / "holding", tmp_path / "empty"
    machine.put(holding / "scripts" / MERGE_SCRIPT, b"#!/usr/bin/env python3\n")
    (empty / "scripts").mkdir(parents=True)
    machine.set_key(MERGE_DRIVER_KEY, f"python3 {holding}/scripts/{MERGE_SCRIPT} %O %A %B")
    machine.set_key(MERGE_DRIVER_KEY, f"python3 {empty}/scripts/{MERGE_SCRIPT} %O %A %B")

    recognisers = gathered(machine, *machine.disturbance())

    assert holding in recognisers.merge_script_roots
    assert empty not in recognisers.merge_script_roots


def test_the_installed_plugin_root_counts_when_it_holds_the_merge_script(machine):
    assert PLUGIN_ROOT in gathered(machine).merge_script_roots


def test_a_value_that_is_not_an_absolute_script_command_names_no_root(machine):
    machine.set_key(MERGE_DRIVER_KEY, OLD_DRIVER)

    recognisers = gathered(machine, *machine.disturbance())

    assert recognisers.merge_script_roots == frozenset({PLUGIN_ROOT})


def test_a_refusal_leaves_every_file_of_the_machine_untouched(machine):
    machine.put(machine.hook(), CHANGED)
    (change,) = machine.disturbance()
    before = tree(machine.root)

    restore(machine.store, [ReportedChange(change, NotPraxionOwn(Refusal.REMOVED))])

    assert tree(machine.root) == before
