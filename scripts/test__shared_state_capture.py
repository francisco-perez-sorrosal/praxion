"""Tests for `_shared_state_capture.py`: reading the machine into a snapshot, failing closed.

Each test builds its own common directory, Praxion home and Claude directory under `tmp_path`, and
runs git (a real one, since the reader asks it) against a scratch HOME. Nothing reads the
developer's machine.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _project_registry  # noqa: E402
import install_git_hooks  # noqa: E402
from _shared_state import (  # noqa: E402
    HOOKS_PATH_KEY,
    MERGE_DRIVER_KEY,
    Absent,
    Directory,
    Entry,
    File,
    Link,
    Locations,
    Store,
    Surface,
    TakenBy,
    Unreadable,
    UnreadableReferenceError,
    Values,
    compare,
    take_reference,
)
from _shared_state_capture import (  # noqa: E402
    CLAUDE_DIR_VARIABLE,
    PRAXION_HOME_VARIABLE,
    PRAXION_HOOKS_DIRNAME,
    REGISTRY_LOCK_NAME,
    SOURCE_ENTRY,
    CommonDirUnresolvedError,
    capture,
    resolve_locations,
)

RUNNING_AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
needs_non_root = pytest.mark.skipif(RUNNING_AS_ROOT, reason="root reads files whatever their mode")


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


@pytest.fixture(autouse=True)
def scratch_machine(tmp_path, monkeypatch):
    """Every git this test starts, and every path the reader derives, lives under `tmp_path`."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.invalid")
    monkeypatch.delenv(PRAXION_HOME_VARIABLE, raising=False)
    monkeypatch.delenv(CLAUDE_DIR_VARIABLE, raising=False)
    return home


@pytest.fixture
def home(scratch_machine) -> Path:
    return scratch_machine


@pytest.fixture
def common(tmp_path) -> Path:
    directory = tmp_path / "common"
    (directory / "hooks").mkdir(parents=True)
    return directory


def git(*args: str, cwd: Path) -> str:
    done = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True)
    return done.stdout.strip()


def set_config(common: Path, key: str, *values: str) -> None:
    for value in values:
        git("config", "--file", str(common / "config"), "--add", key, value, cwd=common)


def locations_of(common: Path, home: Path) -> Locations:
    return Locations(
        checkout=common.parent / "checkout",
        common_dir=common,
        praxion_home=home / ".praxion",
        claude_dir=home / ".claude",
    )


def read(common: Path, home: Path, stores=()) -> dict:
    return dict(capture(locations_of(common, home), stores).states)


def write(path: Path, body: bytes = b"x", mode: int = 0o644) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    path.chmod(mode)
    return path


def hook(name: str) -> Entry:
    return Entry(Surface.HOOKS, name)


def key(name: str) -> Entry:
    return Entry(Surface.GIT_CONFIG, name)


def in_home(name: str) -> Entry:
    return Entry(Surface.PRAXION_HOME, name)


def in_claude(name: str) -> Entry:
    return Entry(Surface.CLAUDE, name)


def make_repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    repo.mkdir()
    git("init", "-q", cwd=repo)
    git("commit", "-q", "--allow-empty", "-m", "first", cwd=repo)
    return repo


# --- Locations ---------------------------------------------------------------------------------


def test_locations_default_to_the_praxion_and_claude_directories_of_the_home(tmp_path, home):
    repo = make_repo(tmp_path)

    locations = resolve_locations(repo, {"HOME": str(home)})

    assert locations.checkout == repo
    assert locations.common_dir.samefile(repo / ".git")
    assert locations.praxion_home == home / ".praxion"
    assert locations.claude_dir == home / ".claude"


def test_locations_follow_the_environment_variables_that_name_them(tmp_path, home):
    repo = make_repo(tmp_path)
    environ = {
        "HOME": str(home),
        PRAXION_HOME_VARIABLE: str(tmp_path / "elsewhere"),
        CLAUDE_DIR_VARIABLE: str(tmp_path / "claude-config"),
    }

    locations = resolve_locations(repo, environ)

    assert locations.praxion_home == tmp_path / "elsewhere"
    assert locations.claude_dir == tmp_path / "claude-config"


def test_empty_location_variables_count_as_not_set(tmp_path, home):
    repo = make_repo(tmp_path)

    locations = resolve_locations(
        repo, {"HOME": str(home), PRAXION_HOME_VARIABLE: "", CLAUDE_DIR_VARIABLE: ""}
    )

    assert locations.praxion_home == home / ".praxion"
    assert locations.claude_dir == home / ".claude"


def test_locations_of_a_linked_worktree_name_the_main_checkouts_common_directory(tmp_path, home):
    main = make_repo(tmp_path)
    linked = tmp_path / "linked"
    git("worktree", "add", "-q", str(linked), "-b", "side", cwd=main)

    from_linked = resolve_locations(linked, {"HOME": str(home)})
    from_main = resolve_locations(main, {"HOME": str(home)})

    assert from_linked.common_dir == from_main.common_dir
    assert from_linked.common_dir.samefile(main / ".git")


def test_a_directory_outside_any_repository_has_no_common_directory(tmp_path, home, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    outside = tmp_path / "plain"
    outside.mkdir()

    with pytest.raises(CommonDirUnresolvedError, match="plain"):
        resolve_locations(outside, {"HOME": str(home)})


def test_a_checkout_that_does_not_exist_has_no_common_directory(tmp_path, home):
    with pytest.raises(CommonDirUnresolvedError, match="gone"):
        resolve_locations(tmp_path / "gone", {"HOME": str(home)})


def test_capture_refuses_a_common_directory_that_is_not_there(tmp_path, home):
    with pytest.raises(CommonDirUnresolvedError):
        capture(locations_of(tmp_path / "missing", home), ())


# --- Hooks -------------------------------------------------------------------------------------


def test_each_kind_of_hook_entry_reads_as_its_own_state(common, home):
    write(common / "hooks" / "pre-commit", b"#!/bin/sh\n", 0o755)
    write(common / "hooks" / "commit-msg", b"plain", 0o644)
    (common / "hooks" / "post-merge").symlink_to("../../scripts/dispatch.sh")
    (common / "hooks" / "extras").mkdir()

    states = read(common, home)

    assert states[hook("pre-commit")] == File(sha(b"#!/bin/sh\n"), True)
    assert states[hook("commit-msg")] == File(sha(b"plain"), False)
    assert states[hook("post-merge")] == Link("../../scripts/dispatch.sh", None)
    assert states[hook("extras")] == Directory()


def test_a_dangling_hook_link_is_a_link_not_an_error(common, home):
    (common / "hooks" / "post-commit").symlink_to("nowhere")

    assert read(common, home)[hook("post-commit")] == Link("nowhere", None)


def test_the_executable_bit_alone_changes_a_hooks_state(common, home):
    path = write(common / "hooks" / "pre-push", b"same", 0o755)
    before = read(common, home)[hook("pre-push")]

    path.chmod(0o644)
    after = read(common, home)[hook("pre-push")]

    assert (before.digest, before.executable) == (sha(b"same"), True)
    assert (after.digest, after.executable) == (sha(b"same"), False)


def test_the_praxion_hook_directory_is_read_only_when_it_is_there(common, home):
    assert not [e for e in read(common, home) if e.surface is Surface.PRAXION_HOOKS]

    write(common / PRAXION_HOOKS_DIRNAME / "praxion-pre-commit-gate", b"gate", 0o755)
    states = read(common, home)

    assert states[Entry(Surface.PRAXION_HOOKS, "praxion-pre-commit-gate")] == File(
        sha(b"gate"), True
    )


def test_hooks_behind_another_hook_manager_and_the_location_key_are_both_watched(tmp_path, home):
    repo = make_repo(tmp_path)
    common = repo / ".git"
    git("config", HOOKS_PATH_KEY, str(common / PRAXION_HOOKS_DIRNAME), cwd=repo)
    write(common / PRAXION_HOOKS_DIRNAME / "pre-commit", b"wrapper", 0o755)
    write(common / "hooks" / "pre-commit.sample", b"sample", 0o755)

    states = read(common, home)

    assert states[Entry(Surface.PRAXION_HOOKS, "pre-commit")] == File(sha(b"wrapper"), True)
    assert states[hook("pre-commit.sample")] == File(sha(b"sample"), True)
    assert states[key(HOOKS_PATH_KEY)].values == (str(common / PRAXION_HOOKS_DIRNAME),)


def test_a_linked_worktree_reads_the_main_checkouts_hooks(tmp_path, home):
    main = make_repo(tmp_path)
    write(main / ".git" / "hooks" / "pre-commit", b"shared", 0o755)
    linked = tmp_path / "linked"
    git("worktree", "add", "-q", str(linked), "-b", "side", cwd=main)

    snapshot = capture(resolve_locations(linked, {"HOME": str(home)}), ())

    assert snapshot.state(hook("pre-commit")) == File(sha(b"shared"), True)


@needs_non_root
def test_a_hook_that_cannot_be_read_is_unreadable_and_the_rest_still_read(common, home):
    write(common / "hooks" / "pre-commit", b"secret", 0o000)
    write(common / "hooks" / "post-merge", b"fine", 0o755)

    states = read(common, home)

    assert isinstance(states[hook("pre-commit")], Unreadable)
    assert states[hook("post-merge")] == File(sha(b"fine"), True)


@needs_non_root
def test_a_hook_directory_that_cannot_be_listed_is_one_unreadable_entry(common, home):
    write(common / "hooks" / "pre-commit", b"x")
    (common / "hooks").chmod(0o000)
    try:
        states = read(common, home)
    finally:
        (common / "hooks").chmod(0o755)

    assert isinstance(states[hook(SOURCE_ENTRY)], Unreadable)
    assert hook("pre-commit") not in states


@needs_non_root
def test_a_common_directory_that_cannot_be_searched_makes_every_surface_in_it_unreadable(
    common, home
):
    write(common / "config", b"[core]\n\tbare = false\n")
    common.chmod(0o000)
    try:
        states = read(common, home)
    finally:
        common.chmod(0o755)

    unreadable = {entry for entry, state in states.items() if isinstance(state, Unreadable)}
    assert unreadable == {
        Entry(surface, SOURCE_ENTRY)
        for surface in (Surface.HOOKS, Surface.PRAXION_HOOKS, Surface.GIT_CONFIG)
    }


@needs_non_root
def test_a_praxion_home_behind_a_directory_that_cannot_be_searched_is_unreadable_not_absent(
    common, home, tmp_path
):
    shut = tmp_path / "shut"
    write(shut / "praxion" / "registry", b"x")
    shut.chmod(0o000)
    locations = Locations(
        checkout=common.parent / "checkout",
        common_dir=common,
        praxion_home=shut / "praxion",
        claude_dir=home / ".claude",
    )
    try:
        states = dict(capture(locations, ()).states)
    finally:
        shut.chmod(0o755)

    assert isinstance(states[in_home(SOURCE_ENTRY)], Unreadable)


def test_an_unreadable_reading_cannot_become_a_reference(common, home):
    (common / "hooks" / "pipe").parent.mkdir(exist_ok=True)
    os.mkfifo(common / "hooks" / "pipe")

    snapshot = capture(locations_of(common, home), ())

    assert isinstance(snapshot.state(hook("pipe")), Unreadable)
    with pytest.raises(UnreadableReferenceError, match="pipe"):
        take_reference(snapshot, "2026-11-30T00:00:00Z", TakenBy.INTAKE)


# --- Git configuration -------------------------------------------------------------------------


def test_every_configuration_key_is_one_entry_spelled_as_git_prints_it(common, home):
    set_config(common, "core.Editor", "vi")
    set_config(common, "branch.Feature/X.remote", "origin")
    set_config(common, "remote.origin.url", "https://example.invalid/r.git")

    states = read(common, home)

    config_keys = {e.name for e in states if e.surface is Surface.GIT_CONFIG}
    assert config_keys == {"core.editor", "branch.Feature/X.remote", "remote.origin.url"}


def test_values_are_kept_only_for_the_merge_driver_and_the_hook_location(common, home):
    set_config(common, MERGE_DRIVER_KEY, "some driver command")
    set_config(common, HOOKS_PATH_KEY, ".husky")
    set_config(common, "user.signingkey", "credential-like")

    states = read(common, home)

    assert states[key(MERGE_DRIVER_KEY)].values == ("some driver command",)
    assert states[key(HOOKS_PATH_KEY)].values == (".husky",)
    assert states[key("user.signingkey")].values is None
    assert "credential-like" not in repr(states[key("user.signingkey")])


def test_a_key_set_twice_keeps_its_values_in_file_order(common, home):
    set_config(common, HOOKS_PATH_KEY, "first", "second")

    assert read(common, home)[key(HOOKS_PATH_KEY)].values == ("first", "second")


def test_a_changed_value_changes_the_fingerprint_even_where_no_value_is_kept(common, home):
    set_config(common, "user.name", "one")
    before = read(common, home)[key("user.name")]
    git("config", "--file", str(common / "config"), "user.name", "two", cwd=common)

    after = read(common, home)[key("user.name")]

    assert isinstance(after, Values)
    assert after.fingerprint != before.fingerprint


def test_a_key_with_no_value_differs_from_a_key_with_an_empty_value(tmp_path, home):
    bare, empty = tmp_path / "bare", tmp_path / "empty"
    for directory, line in ((bare, "\tflag\n"), (empty, "\tflag =\n")):
        (directory / "hooks").mkdir(parents=True)
        (directory / "config").write_text(f"[core]\n{line}")

    with_none = read(bare, home)[key("core.flag")]
    with_empty = read(empty, home)[key("core.flag")]

    assert with_none.fingerprint != with_empty.fingerprint


def test_a_value_that_is_not_utf8_cannot_be_compared_so_it_is_unreadable(common, home):
    (common / "config").write_bytes(b"[user]\n\tname = caf\xe9\n")

    assert isinstance(read(common, home)[key("user.name")], Unreadable)


def test_a_configuration_git_cannot_parse_is_one_unreadable_entry(common, home):
    (common / "config").write_text("[core\n\tbroken =\n")

    states = read(common, home)

    assert isinstance(states[key(SOURCE_ENTRY)], Unreadable)


def test_a_common_directory_without_a_configuration_has_no_key_entries(common, home):
    assert not [e for e in read(common, home) if e.surface is Surface.GIT_CONFIG]


# --- The Praxion home --------------------------------------------------------------------------


def test_every_file_link_and_directory_under_the_home_is_one_entry(common, home):
    praxion = home / ".praxion"
    write(praxion / "projects.json", b"{}")
    write(praxion / "notes" / "deep" / "a.txt", b"a")
    (praxion / "shortcut").symlink_to("notes")

    states = read(common, home)

    assert states[in_home("projects.json")] == File(sha(b"{}"), False)
    assert states[in_home("notes")] == Directory()
    assert states[in_home("notes/deep")] == Directory()
    assert states[in_home("notes/deep/a.txt")] == File(sha(b"a"), False)
    assert states[in_home("shortcut")] == Link("notes", None)
    assert in_home("shortcut/deep") not in states


def test_the_registrys_write_lock_is_not_watched_but_its_neighbours_are(common, home):
    praxion = home / ".praxion"
    write(praxion / REGISTRY_LOCK_NAME, b"")
    write(praxion / "other.lock", b"")

    names = {e.name for e in read(common, home) if e.surface is Surface.PRAXION_HOME}

    assert names == {"other.lock"}


def test_the_lock_name_is_the_registrys_own(home):
    registry = _project_registry.registry_file(home)

    assert REGISTRY_LOCK_NAME == registry.name + _project_registry.LOCK_SUFFIX


def test_a_store_present_at_the_reference_is_one_entry_and_its_history_is_not_read(common, home):
    stores = home / ".praxion" / "sidecars"
    write(stores / "alpha" / "history.bin", b"one")
    write(stores / "alpha" / ".git" / "objects" / "ab", b"two")
    write(stores / "beta" / "state.json", b"three")

    states = read(common, home, stores=("sidecars/alpha",))

    assert states[in_home("sidecars")] == Directory()
    assert states[in_home("sidecars/alpha")] == Store()
    assert not [e for e in states if e.name.startswith("sidecars/alpha/")]


def test_a_store_absent_from_the_reference_is_walked_in_full(common, home):
    stores = home / ".praxion" / "sidecars"
    write(stores / "alpha" / "history.bin", b"one")
    write(stores / "beta" / "state.json", b"three")

    states = read(common, home, stores=("sidecars/alpha",))

    assert states[in_home("sidecars/beta")] == Directory()
    assert states[in_home("sidecars/beta/state.json")] == File(sha(b"three"), False)


def test_a_store_that_has_gone_leaves_no_entry_to_hold_and_one_that_returns_is_a_store(
    common, home
):
    assert in_home("sidecars/alpha") not in read(common, home, stores=("sidecars/alpha",))

    write(home / ".praxion" / "sidecars" / "alpha" / "history.bin", b"one")

    assert read(common, home, stores=("sidecars/alpha",))[in_home("sidecars/alpha")] == Store()


def test_only_a_directory_directly_under_sidecars_is_ever_a_store(common, home):
    write(home / ".praxion" / "elsewhere" / "alpha" / "f", b"1")
    write(home / ".praxion" / "sidecars" / "group" / "alpha" / "f", b"2")

    states = read(common, home, stores=("elsewhere/alpha", "sidecars/group/alpha"))

    assert states[in_home("elsewhere/alpha")] == Directory()
    assert states[in_home("sidecars/group/alpha")] == Directory()
    assert in_home("sidecars/group/alpha/f") in states


def test_a_store_replaced_by_a_file_reads_as_that_file(common, home):
    write(home / ".praxion" / "sidecars" / "alpha", b"not a directory")

    states = read(common, home, stores=("sidecars/alpha",))

    assert states[in_home("sidecars/alpha")] == File(sha(b"not a directory"), False)


@needs_non_root
def test_a_directory_under_the_home_that_cannot_be_listed_is_unreadable_where_it_stands(
    common, home
):
    locked = write(home / ".praxion" / "locked" / "inside", b"x").parent
    write(home / ".praxion" / "open" / "inside", b"y")
    locked.chmod(0o000)
    try:
        states = read(common, home)
    finally:
        locked.chmod(0o755)

    assert isinstance(states[in_home("locked")], Unreadable)
    assert in_home("locked/inside") not in states
    assert states[in_home("open/inside")] == File(sha(b"y"), False)


def test_a_missing_praxion_home_has_no_entries(common, home):
    assert not [e for e in read(common, home) if e.surface is Surface.PRAXION_HOME]


# --- The Claude directory ----------------------------------------------------------------------


def test_the_three_claude_files_are_read_and_others_are_not(common, home):
    claude = home / ".claude"
    write(claude / "settings.json", b'{"a": 1}')
    write(claude / "plugins" / "installed_plugins.json", b"{}")
    write(claude / "history.jsonl", b"not watched")

    states = read(common, home)

    claude_states = {e.name: s for e, s in states.items() if e.surface is Surface.CLAUDE}
    assert claude_states == {
        "settings.json": File(sha(b'{"a": 1}'), False),
        "plugins/installed_plugins.json": File(sha(b"{}"), False),
    }


def test_the_instructions_link_carries_its_target_and_the_targets_bytes(common, home, tmp_path):
    target = write(tmp_path / "praxion" / "CLAUDE.md", b"instructions")
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").symlink_to(target)
    before = read(common, home)[in_claude("CLAUDE.md")]

    target.write_bytes(b"edited")
    after = read(common, home)[in_claude("CLAUDE.md")]

    assert before == Link(str(target), sha(b"instructions"))
    assert after == Link(str(target), sha(b"edited"))


def test_the_instructions_link_to_a_missing_target_has_no_bytes_to_digest(common, home):
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").symlink_to(home / "nowhere.md")

    assert read(common, home)[in_claude("CLAUDE.md")] == Link(str(home / "nowhere.md"), None)


def test_the_instructions_as_a_plain_file_are_a_file(common, home):
    write(home / ".claude" / "CLAUDE.md", b"mine")

    assert read(common, home)[in_claude("CLAUDE.md")] == File(sha(b"mine"), False)


WATCHED_CLAUDE_LINKS = ("settings.json", "plugins/installed_plugins.json")


def link_in_claude(home: Path, name: str, target: Path) -> None:
    link = home / ".claude" / name
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(target)


def test_the_settings_link_carries_its_target_and_the_targets_bytes(common, home, tmp_path):
    target = write(tmp_path / "dotfiles" / "settings.json", b"{}")
    link_in_claude(home, "settings.json", target)

    assert read(common, home)[in_claude("settings.json")] == Link(str(target), sha(b"{}"))


def test_the_plugin_registry_link_carries_its_target_and_the_targets_bytes(common, home, tmp_path):
    target = write(tmp_path / "dotfiles" / "installed_plugins.json", b"{}")
    link_in_claude(home, "plugins/installed_plugins.json", target)

    state = read(common, home)[in_claude("plugins/installed_plugins.json")]

    assert state == Link(str(target), sha(b"{}"))


@pytest.mark.parametrize("name", WATCHED_CLAUDE_LINKS)
def test_a_write_behind_a_watched_claude_link_changes_its_digest(common, home, tmp_path, name):
    target = write(tmp_path / "dotfiles" / "target.json", b"first")
    link_in_claude(home, name, target)
    before = read(common, home)[in_claude(name)]

    target.write_bytes(b"second")
    after = read(common, home)[in_claude(name)]

    assert before == Link(str(target), sha(b"first"))
    assert after == Link(str(target), sha(b"second"))


@pytest.mark.parametrize("name", WATCHED_CLAUDE_LINKS)
def test_a_watched_claude_link_to_a_missing_target_keeps_the_link_with_no_bytes(
    common, home, tmp_path, name
):
    target = tmp_path / "dotfiles" / "nowhere.json"
    link_in_claude(home, name, target)

    assert read(common, home)[in_claude(name)] == Link(str(target), None)


@pytest.mark.parametrize("name", WATCHED_CLAUDE_LINKS)
def test_a_watched_claude_link_to_a_directory_is_unreadable(common, home, tmp_path, name):
    target = tmp_path / "dotfiles" / "a-directory"
    target.mkdir(parents=True)
    link_in_claude(home, name, target)

    assert isinstance(read(common, home)[in_claude(name)], Unreadable)


def test_a_claude_directory_elsewhere_is_the_one_read(common, home, tmp_path):
    write(tmp_path / "claude-config" / "settings.json", b"{}")
    locations = Locations(
        checkout=tmp_path,
        common_dir=common,
        praxion_home=home / ".praxion",
        claude_dir=tmp_path / "claude-config",
    )

    snapshot = capture(locations, ())

    assert snapshot.state(in_claude("settings.json")) == File(sha(b"{}"), False)
    assert snapshot.locations == locations


# --- The reading as a whole --------------------------------------------------------------------


def test_a_snapshot_compared_with_a_second_reading_of_the_same_machine_has_no_change(common, home):
    write(common / "hooks" / "pre-commit", b"gate", 0o755)
    set_config(common, MERGE_DRIVER_KEY, "driver")
    write(home / ".praxion" / "projects.json", b"{}")
    write(home / ".claude" / "settings.json", b"{}")
    reference = take_reference(
        capture(locations_of(common, home), ()), "2026-11-30T00:00:00Z", TakenBy.INTAKE
    )

    assert compare(reference, capture(locations_of(common, home), ())) == ()


def test_an_entry_the_machine_lacks_is_absent_not_listed(common, home):
    snapshot = capture(locations_of(common, home), ())

    assert snapshot.states == {}
    assert snapshot.state(hook("pre-commit")) == Absent()


def test_the_praxion_hook_directory_name_is_the_one_the_hook_installer_writes():
    assert PRAXION_HOOKS_DIRNAME == install_git_hooks.WRAPPER_DIRNAME
