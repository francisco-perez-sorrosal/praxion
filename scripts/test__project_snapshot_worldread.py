"""World-read tests for `_project_snapshot.py`: every read of git, the working tree, the plugin
registry and `PATH` that `gather` makes, against a real repository built in `tmp_path`.

Kept apart from the pure tests so the mutation sensor can run this file alone: it builds each
repository itself and imports no other test module.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import _project_snapshot as snap
import pytest
from _git_runner import run_git
from _project_answers import Answers
from _project_contract import Contract
from _project_stamp import STAMP_PATH, LegacyStamp, Profile, Stamp, StampUnreadable, render_stamp
from _project_surface import (
    Capability,
    CreateIfAbsent,
    EnsureLines,
    GitConfig,
    HookBlock,
    HookSlot,
    JsonEntries,
    Klass,
    Link,
    ManagedBlock,
    ManagedHeader,
    Mode,
    Placement,
    Scope,
    Seed,
    SurfaceSpec,
)
from _state_repo import InRepo

CURRENT = "0.70.0"
HEADING = "## Agent Pipeline"
TABLE_HEADER = "| id | status |"
MERGE_DRIVER = "merge.observations-jsonl.driver"


def _spec(surface_id: str, policy, scope: Scope = Scope.COMMITTED) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=scope,
        klass=Klass.MACHINERY,
        policy=policy,
        since="0.60.0",
        changed_in="0.60.0",
    )


ROWS = (
    _spec("record", CreateIfAbsent(".ai-state/record.md", "t/record.md")),
    _spec("seed", Seed(".ai-state/seed.md", "t/seed.md")),
    _spec("block", ManagedBlock("CLAUDE.md", HEADING, "t/block.md")),
    _spec("ledger", ManagedHeader(".ai-state/ledger.md", TABLE_HEADER, "t/ledger.md")),
    _spec("ignore", EnsureLines(".gitignore", "Praxion", ("a/", "b/"), ("old/",))),
    _spec(
        "settings", JsonEntries(".claude/settings.json", "/permissions/allow", ("Read",), ("Old",))
    ),
    _spec("driver", GitConfig(MERGE_DRIVER, "x"), Scope.LOCAL),
    _spec("shadow", Link(".ai-state", ".praxion-state/.ai-state"), Scope.LOCAL),
    _spec("hook-shim", HookSlot("praxion-run"), Scope.LOCAL),
    _spec("hook-pre-commit", HookSlot("pre-commit"), Scope.LOCAL),
    _spec("hook-block-quality", HookBlock("pre-push", "quality"), Scope.LOCAL),
)
CONTRACT = Contract(version=CURRENT, surfaces=ROWS, retired=(), digest="0" * 64)
NO_PATH = ""


def _git(repo: Path, *args: str) -> str:
    result = run_git(repo, "-c", "user.name=t", "-c", "user.email=t@t", *args)
    assert result.returncode == 0, result.stderr
    return result.stdout


def _write(path: Path, text: str = "x\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    _git(root, "init", "-q")
    return root


def _gather(root: Path, **options) -> snap.ProjectSnapshot:
    return snap.gather(root, CONTRACT, search_path=NO_PATH, **options)


def _stamp_text(**changes) -> str:
    fields = {
        "contract": CURRENT,
        "profile": Profile.MANAGED,
        "first": snap.NOT_RECORDED,
        "answers": Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE})),
    }
    return render_stamp(Stamp(**{**fields, **changes})).decode()


# --- the root --------------------------------------------------------------------------------


def test_snapshots_from_the_root_a_subdirectory_and_a_linked_worktree_agree(repo: Path):
    _write(repo / "CLAUDE.md", f"{HEADING}\nbody\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "x")
    subdirectory = repo / "src" / "deep"
    subdirectory.mkdir(parents=True)
    linked = repo.parent / "linked"
    _git(repo, "worktree", "add", "-q", str(linked))

    from_root = _gather(repo)

    assert _gather(subdirectory) == from_root
    assert _gather(linked) == from_root
    assert from_root.root == repo.resolve()


def test_a_directory_outside_any_repository_is_refused_naming_it(tmp_path: Path):
    with pytest.raises(snap.NotARepository) as refused:
        _gather(tmp_path)

    assert str(tmp_path) in refused.value.cause
    assert refused.value.code == "not-a-repo"


def test_a_path_that_does_not_exist_is_not_a_repository(tmp_path: Path):
    missing = tmp_path / "missing"

    with pytest.raises(snap.NotARepository) as refused:
        _gather(missing)

    assert refused.value.cause == f"{missing} is not inside a git repository."


def test_a_repository_whose_git_directory_lives_elsewhere_is_rooted_at_its_top_level(
    tmp_path: Path,
):
    root = tmp_path / "project"
    root.mkdir()
    _git(root, "init", "-q", "--separate-git-dir", str(tmp_path / "gitdir"))
    (root / "src").mkdir()

    taken = _gather(root / "src")

    assert taken.root == root.resolve()
    assert taken.hooks.directory == (tmp_path / "gitdir" / "hooks").resolve()


# --- the kind and the stamp ------------------------------------------------------------------


def test_a_repository_with_nothing_of_praxion_is_unmanaged_with_no_stamp(repo: Path):
    taken = _gather(repo)

    assert (taken.kind, taken.stamp) == (snap.Kind.UNMANAGED, None)


def test_a_record_directory_with_no_stamp_reads_as_a_version_zero_project(repo: Path):
    (repo / ".ai-state").mkdir()

    taken = _gather(repo)

    assert (taken.kind, taken.stamp) == (snap.Kind.MANAGED, LegacyStamp(snap.NOT_RECORDED))


def test_a_stamp_is_parsed_into_the_current_shape(repo: Path):
    _write(repo / STAMP_PATH, _stamp_text())

    taken = _gather(repo)

    assert isinstance(taken.stamp, Stamp)
    assert taken.stamp.contract == CURRENT
    assert taken.kind is snap.Kind.MANAGED


def test_a_stamp_that_cannot_be_parsed_is_refused_not_guessed(repo: Path):
    _write(repo / STAMP_PATH, "{not json")

    with pytest.raises(StampUnreadable):
        _gather(repo)


def test_a_stamp_that_is_not_text_is_unreadable(repo: Path):
    target = repo / STAMP_PATH
    target.parent.mkdir()
    target.write_bytes(b"\xff\xfe\x00")

    with pytest.raises(StampUnreadable) as unreadable:
        _gather(repo)

    assert "can't decode" in unreadable.value.cause


def test_a_directory_in_the_stamps_place_is_unreadable(repo: Path):
    (repo / STAMP_PATH).mkdir(parents=True)

    with pytest.raises(StampUnreadable) as unreadable:
        _gather(repo)

    assert "directory" in unreadable.value.cause.lower()


def test_a_checkout_whose_plugin_manifest_names_praxion_is_plugin_source(repo: Path):
    _write(repo / ".claude-plugin" / "plugin.json", '{"name": "praxion"}')
    _write(repo / STAMP_PATH, _stamp_text())

    assert _gather(repo).kind is snap.Kind.PLUGIN_SOURCE


@pytest.mark.parametrize("manifest", ['{"name": "other"}', "{broken", "[]"])
def test_a_plugin_manifest_that_is_not_praxions_does_not_make_a_plugin_source(repo, manifest):
    _write(repo / ".claude-plugin" / "plugin.json", manifest)

    assert _gather(repo).kind is snap.Kind.UNMANAGED


def test_the_placement_is_resolved_for_the_root(repo: Path):
    assert isinstance(_gather(repo).placement, InRepo)


# --- the surfaces ----------------------------------------------------------------------------


def test_a_row_whose_file_is_absent_reads_missing(repo: Path):
    assert _gather(repo).surfaces["record"] == snap.Missing()


def test_a_whole_file_row_reads_the_digest_of_its_bytes(repo: Path):
    _write(repo / ".ai-state" / "record.md", "one\n")
    _write(repo / ".ai-state" / "seed.md", "two\n")

    taken = _gather(repo)

    assert taken.surfaces["record"] == snap.Content(snap.bytes_digest(b"one\n"))
    assert taken.surfaces["seed"] == snap.Content(snap.bytes_digest(b"two\n"))


def test_a_file_read_through_a_symlink_is_read_like_any_other(repo: Path, tmp_path: Path):
    outside = _write(tmp_path / "elsewhere.md", "linked\n")
    (repo / ".ai-state").mkdir()
    (repo / ".ai-state" / "record.md").symlink_to(outside)

    assert _gather(repo).surfaces["record"] == snap.Content(snap.bytes_digest(b"linked\n"))


def test_a_directory_in_a_files_place_is_occupied(repo: Path):
    (repo / ".ai-state" / "record.md").mkdir(parents=True)

    assert _gather(repo).surfaces["record"] == snap.Occupied("a directory")


def test_a_link_that_leads_nowhere_is_unreadable_not_missing(repo: Path):
    (repo / ".ai-state").mkdir()
    (repo / ".ai-state" / "record.md").symlink_to(repo / "gone.md")

    reading = _gather(repo).surfaces["record"]

    assert isinstance(reading, snap.Unreadable)
    assert "record.md" in reading.reason


LOCKED_ROWS = (
    _spec("locked-file", CreateIfAbsent("locked/record.md", "t/record.md")),
    _spec("locked-link", Link("locked/shadow", "elsewhere"), Scope.LOCAL),
)


@pytest.fixture
def locked_repo(repo: Path):
    """A repository whose `locked/` directory cannot be searched, so nothing in it can be read."""
    locked = repo / "locked"
    locked.mkdir()
    locked.chmod(0o000)
    yield repo
    locked.chmod(0o700)


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads through a directory with no permissions")
def test_a_file_that_cannot_be_reached_is_unreadable_with_the_reason_the_system_gives(locked_repo):
    contract = Contract(CURRENT, LOCKED_ROWS, (), "0" * 64)

    taken = snap.gather(locked_repo, contract, search_path=NO_PATH)

    assert taken.surfaces["locked-file"] == snap.Unreadable(
        "record.md cannot be read: Permission denied"
    )
    assert taken.surfaces["locked-link"] == snap.Unreadable(
        "shadow cannot be read: Permission denied"
    )


def test_a_file_that_is_not_text_is_unreadable_where_text_is_needed(repo: Path):
    (repo / "CLAUDE.md").write_bytes(b"\xff\xfe\x00")

    reading = _gather(repo).surfaces["block"]

    assert isinstance(reading, snap.Unreadable)
    assert "CLAUDE.md" in reading.reason


def test_a_block_reads_the_digest_of_its_region_and_not_of_the_file(repo: Path):
    body = f"{HEADING}\n\nUse it.\n"
    _write(repo / "CLAUDE.md", f"# Mine\n\nmy notes\n\n{body}\n## Other\n\nmore\n")

    assert _gather(repo).surfaces["block"] == snap.Content(snap.block_digest(body, HEADING))


def test_a_block_whose_heading_is_not_in_the_file_reads_region_absent(repo: Path):
    _write(repo / "CLAUDE.md", "# Mine\n")

    assert _gather(repo).surfaces["block"] == snap.RegionAbsent()


def test_a_ledger_reads_only_its_header_so_appended_rows_change_nothing(repo: Path):
    _write(repo / ".ai-state" / "ledger.md", f"# L\n\n{TABLE_HEADER}\n|---|---|\n| 1 | open |\n")

    assert _gather(repo).surfaces["ledger"] == snap.Content(snap.text_digest(TABLE_HEADER))


def test_a_ledger_with_no_table_reads_region_absent(repo: Path):
    _write(repo / ".ai-state" / "ledger.md", "# L\n\nprose\n")

    assert _gather(repo).surfaces["ledger"] == snap.RegionAbsent()


def test_a_lines_row_reads_which_of_its_own_lines_are_present(repo: Path):
    _write(repo / ".gitignore", "node_modules/\na/\nold/\nmine\n")

    assert _gather(repo).surfaces["ignore"] == snap.Elements(frozenset({"a/", "old/"}))


def test_a_json_row_reads_which_of_its_own_entries_are_present(repo: Path):
    _write(
        repo / ".claude" / "settings.json",
        '{"permissions": {"allow": ["Old", "Read", "Mine"]}, "theme": "x"}',
    )

    assert _gather(repo).surfaces["settings"] == snap.Elements(frozenset({"Old", "Read"}))


def test_a_json_file_that_is_not_json_is_unreadable(repo: Path):
    _write(repo / ".claude" / "settings.json", "{oops")

    assert isinstance(_gather(repo).surfaces["settings"], snap.Unreadable)


def test_a_json_file_with_no_such_array_has_none_of_the_entries(repo: Path):
    _write(repo / ".claude" / "settings.json", "{}")

    assert _gather(repo).surfaces["settings"] == snap.Elements(frozenset())


def test_a_git_setting_reads_this_clones_value(repo: Path):
    _git(repo, "config", MERGE_DRIVER, "run it %O")

    assert _gather(repo).surfaces["driver"] == snap.ConfigValue("run it %O")


@pytest.mark.parametrize("value", ["ends in X", "trailing space "])
def test_a_git_setting_keeps_the_end_of_its_value_whole(repo: Path, value: str):
    _git(repo, "config", MERGE_DRIVER, value)

    assert _gather(repo).surfaces["driver"] == snap.ConfigValue(value)


def test_a_setting_made_outside_this_clone_is_not_this_clones_value(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    user_config = _write(
        tmp_path / "user.gitconfig", '[merge "observations-jsonl"]\n\tdriver = x\n'
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(user_config))

    assert _gather(repo).surfaces["driver"] == snap.ConfigValue(None)


def test_a_git_setting_that_is_not_set_reads_none(repo: Path):
    assert _gather(repo).surfaces["driver"] == snap.ConfigValue(None)


def test_a_link_reads_where_it_points_as_written(repo: Path):
    (repo / ".ai-state").symlink_to(".praxion-state/.ai-state")

    assert _gather(repo).surfaces["shadow"] == snap.LinkTarget(".praxion-state/.ai-state")


def test_a_real_directory_where_a_link_belongs_is_occupied(repo: Path):
    (repo / ".ai-state").mkdir()

    assert _gather(repo).surfaces["shadow"] == snap.Occupied("not a link")


def test_a_missing_link_reads_missing(repo: Path):
    assert _gather(repo).surfaces["shadow"] == snap.Missing()


def test_hook_rows_are_read_into_the_hooks_and_not_the_surfaces(repo: Path):
    taken = _gather(repo)

    assert {"hook-shim", "hook-pre-commit", "hook-block-quality"}.isdisjoint(taken.surfaces)
    assert set(taken.hooks.slots) == {"praxion-run", "pre-commit", "pre-push"}


# --- the hooks -------------------------------------------------------------------------------


def test_the_hooks_live_in_the_common_directory_for_the_root_and_a_linked_worktree(repo: Path):
    _git(repo, "commit", "-q", "--allow-empty", "-m", "x")
    linked = repo.parent / "linked"
    _git(repo, "worktree", "add", "-q", str(linked))

    taken = _gather(linked)

    assert taken.hooks.directory == (repo / ".git" / "hooks").resolve()
    assert taken.hooks.configured_path is None


def test_a_configured_hooks_path_replaces_the_default_directory(repo: Path):
    (repo / ".husky").mkdir()
    _git(repo, "config", "core.hooksPath", ".husky")

    taken = _gather(repo)

    assert taken.hooks.directory == (repo / ".husky").resolve()
    assert taken.hooks.configured_path == ".husky"


def test_an_absent_slot_reads_absent(repo: Path):
    assert _gather(repo).hooks.slots["pre-commit"] == snap.HookSlotReading(snap.SlotKind.ABSENT)


def test_a_slot_file_reads_its_digest_its_marked_blocks_and_the_base_before_them(repo: Path):
    base = "#!/bin/sh\necho base\n"
    hook = f"{base}\n# >>> praxion:quality >>>\nruff\n# <<< praxion:quality <<<\n"
    _write(repo / ".git" / "hooks" / "pre-commit", hook)

    reading = _gather(repo).hooks.slots["pre-commit"]

    assert reading == snap.HookSlotReading(
        snap.SlotKind.FILE,
        digest=snap.bytes_digest(hook.encode()),
        blocks=frozenset({"quality"}),
        base_digest=snap.text_digest(base),
    )


def test_a_slot_that_is_a_link_to_a_file_keeps_where_it_points(repo: Path, tmp_path: Path):
    dispatcher = _write(tmp_path / "git-finalize-hook.sh", "#!/bin/bash\n")
    (repo / ".git" / "hooks" / "pre-push").symlink_to(dispatcher)

    reading = _gather(repo).hooks.slots["pre-push"]

    assert reading.kind is snap.SlotKind.FILE
    assert reading.symlink_target == str(dispatcher)
    assert reading.digest == snap.bytes_digest(b"#!/bin/bash\n")


def test_a_slot_that_is_a_directory_reads_other_and_still_notices_the_sibling(repo: Path):
    (repo / ".git" / "hooks" / "pre-commit").mkdir()
    _write(repo / ".git" / "hooks" / "pre-commit.pre-praxion")

    assert _gather(repo).hooks.slots["pre-commit"] == snap.HookSlotReading(
        snap.SlotKind.OTHER, pre_praxion_sibling=True
    )


def test_a_hook_file_that_is_not_text_is_still_read_for_its_digest_and_blocks(repo: Path):
    hook = b"\xff\xfe\n# >>> praxion:quality >>>\nx\n# <<< praxion:quality <<<\n"
    (repo / ".git" / "hooks" / "pre-commit").write_bytes(hook)

    reading = _gather(repo).hooks.slots["pre-commit"]

    assert reading.digest == snap.bytes_digest(hook)
    assert reading.blocks == {"quality"}


def test_a_slot_link_that_leads_nowhere_reads_other(repo: Path):
    (repo / ".git" / "hooks" / "pre-commit").symlink_to(repo / "gone")

    assert _gather(repo).hooks.slots["pre-commit"].kind is snap.SlotKind.OTHER


def test_the_pre_praxion_sibling_is_noticed_beside_an_absent_slot_and_a_present_one(repo: Path):
    _write(repo / ".git" / "hooks" / "pre-commit.pre-praxion")
    _write(repo / ".git" / "hooks" / "pre-push")
    _write(repo / ".git" / "hooks" / "pre-push.pre-praxion")

    slots = _gather(repo).hooks.slots

    assert slots["pre-commit"] == snap.HookSlotReading(
        snap.SlotKind.ABSENT, pre_praxion_sibling=True
    )
    assert slots["pre-push"].pre_praxion_sibling is True
    assert slots["praxion-run"].pre_praxion_sibling is False


# --- the working tree ------------------------------------------------------------------------


def test_the_dirty_tracked_paths_are_the_tracked_files_with_uncommitted_changes(repo: Path):
    tracked = _write(repo / "tracked.txt", "one\n")
    _write(repo / "clean.txt")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "x")
    tracked.write_text("two\n", encoding="utf-8")
    _write(repo / "untracked.txt")

    assert _gather(repo).dirty_tracked_paths == {"tracked.txt"}


def test_a_staged_rename_lists_both_paths(repo: Path):
    _write(repo / "old name.txt", "content that is long enough to be a rename\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "x")
    _git(repo, "mv", "old name.txt", "new name.txt")

    assert _gather(repo).dirty_tracked_paths == {"old name.txt", "new name.txt"}


def test_a_repository_with_no_commit_yet_has_no_dirty_paths(repo: Path):
    assert _gather(repo).dirty_tracked_paths == frozenset()


# --- the signals -----------------------------------------------------------------------------


def _signals(repo: Path, **options):
    return _gather(repo, **options).signals


def test_nothing_is_detected_when_answers_are_recorded(repo: Path):
    _write(repo / STAMP_PATH, _stamp_text())
    _write(repo / "train.py")

    assert _gather(repo).signals is None


def test_signals_are_gathered_for_a_version_zero_project(repo: Path):
    (repo / ".ai-state").mkdir()
    _write(repo / "train.py")

    assert _signals(repo).ml_signals is True


def test_a_repository_with_no_files_is_a_new_project(repo: Path):
    assert _signals(repo).new_project is True


def test_a_repository_with_any_file_is_not_a_new_project(repo: Path):
    _write(repo / "README.md")

    assert _signals(repo).new_project is False


@pytest.mark.parametrize(
    "marker",
    [
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        "package.json",
        "Cargo.toml",
        "go.mod",
    ],
)
def test_each_stack_marker_is_a_detected_stack(repo: Path, marker: str):
    _write(repo / marker)

    assert _signals(repo).stack_detected is True


def test_a_repository_with_no_stack_marker_has_no_stack(repo: Path):
    _write(repo / "notes.txt")

    assert _signals(repo).stack_detected is False


@pytest.mark.parametrize("document", [".ai-state/DESIGN.md", "docs/architecture.md"])
def test_either_architecture_document_counts_as_documented(repo: Path, document: str):
    _write(repo / document)

    assert _signals(repo).architecture_documented is True


def test_no_architecture_document_is_not_documented(repo: Path):
    assert _signals(repo).architecture_documented is False


@pytest.mark.parametrize("entry", ["train.py", "prepare.py"])
def test_a_training_entry_point_is_an_ml_signal(repo: Path, entry: str):
    _write(repo / entry)

    assert _signals(repo).ml_signals is True


@pytest.mark.parametrize("framework", ["torch", "jax", "tensorflow"])
def test_a_declared_ml_framework_is_an_ml_signal(repo: Path, framework: str):
    _write(repo / "requirements.txt", f"requests\n{framework}>=2\n")

    assert _signals(repo).ml_signals is True


def test_a_dependency_file_that_is_not_text_is_still_searched(repo: Path):
    (repo / "requirements.txt").write_bytes(b"\xff\xfe\ntorch\n")

    assert _signals(repo).ml_signals is True


def test_a_program_file_with_training_vocabulary_is_an_ml_signal(repo: Path):
    _write(repo / "program.md", "Run the Training loop and keep each checkpoint.\n")

    assert _signals(repo).ml_signals is True


def test_a_program_file_without_training_vocabulary_is_not_an_ml_signal(repo: Path):
    _write(repo / "program.md", "A TV programme guide.\n")

    assert _signals(repo).ml_signals is False


def test_a_project_with_none_of_the_ml_files_has_no_ml_signal(repo: Path):
    _write(repo / "requirements.txt", "requests\n")

    assert _signals(repo).ml_signals is False


def _registry(tmp_path: Path, plugins: str) -> Path:
    return _write(tmp_path / "installed_plugins.json", f'{{"version": 2, "plugins": {plugins}}}')


def _claude_on_a_path(tmp_path: Path) -> str:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    cli = _write(bin_dir / "claude", "#!/bin/sh\n")
    cli.chmod(cli.stat().st_mode | stat.S_IXUSR)
    return str(bin_dir)


def test_obsidian_is_available_when_the_cli_and_the_plugin_are_both_there(repo, tmp_path):
    registry = _registry(tmp_path, '{"obsidian@obsidian-skills": [{"scope": "user"}]}')
    search_path = _claude_on_a_path(tmp_path)

    taken = snap.gather(repo, CONTRACT, plugin_registry=registry, search_path=search_path)

    assert taken.signals.obsidian_available is True


def test_obsidian_is_unavailable_without_the_cli(repo: Path, tmp_path: Path):
    registry = _registry(tmp_path, '{"obsidian@obsidian-skills": [{"scope": "user"}]}')

    taken = snap.gather(repo, CONTRACT, plugin_registry=registry, search_path=NO_PATH)

    assert taken.signals.obsidian_available is False


@pytest.mark.parametrize(
    "plugins", ['{"other@market": [{}]}', '{"obsidian@obsidian-skills": []}', "[]"]
)
def test_obsidian_is_unavailable_without_its_plugin_in_the_registry(repo, tmp_path, plugins):
    registry = _registry(tmp_path, plugins)
    search_path = _claude_on_a_path(tmp_path)

    taken = snap.gather(repo, CONTRACT, plugin_registry=registry, search_path=search_path)

    assert taken.signals.obsidian_available is False


def test_obsidian_is_unavailable_when_the_registry_is_missing_or_broken(repo, tmp_path):
    search_path = _claude_on_a_path(tmp_path)
    broken = _write(tmp_path / "broken.json", "{oops")

    missing = snap.gather(
        repo, CONTRACT, plugin_registry=tmp_path / "none.json", search_path=search_path
    )
    unreadable = snap.gather(repo, CONTRACT, plugin_registry=broken, search_path=search_path)

    assert (missing.signals.obsidian_available, unreadable.signals.obsidian_available) == (
        False,
        False,
    )


def test_the_default_registry_is_the_one_under_the_home_directory(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    home = tmp_path / "home"
    _write(
        home / ".claude" / "plugins" / "installed_plugins.json",
        '{"plugins": {"obsidian@obsidian-skills": [{}]}}',
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    search_path = _claude_on_a_path(tmp_path)

    taken = snap.gather(repo, CONTRACT, search_path=search_path)

    assert taken.signals.obsidian_available is True
