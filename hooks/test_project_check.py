"""Tests for `hooks/project_check.py`, the SessionStart check of where a project stands.

The standing is a pure function of the stamp's text and the plugin's contract version, so it
is tested over literal stamps, and held equal to the stamp reader the plugin's scripts use
over every stamp shape. The announcement is a pure function of the fix, the event's source and
whether the command is installed. The command itself is run as the gate starts it (`python3
-S`, the top-level as the argument, the event on stdin) over directories built under `tmp_path`.
"""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from project_check import (
    HOOK_FILES,
    MERGE_DRIVER_ENTRY,
    NOTICE_PREFIX,
    PLUGIN_SCRIPTS,
    STAMP_PATH,
    STAMP_SCHEMA,
    Fix,
    Standing,
    announcement,
    has_local_machinery,
    plugin_contract,
    standing_of,
    version_key,
)

sys.path.insert(0, str(PLUGIN_SCRIPTS))
import _contract_machinery  # noqa: E402 -- the plugin's scripts are on the path just above
import _project_stamp  # noqa: E402

CHECK = Path(__file__).resolve().parent / "project_check.py"
PLUGIN_SCRIPT_IMPORT = "_contract_version"
LEGACY_FLOOR = (3, 9)
USER_LINE_CEILING = 200
MODEL_LINE_CEILING = 280
CACHE_PATH = Path(".claude") / "plugins" / "cache" / "praxion" / "praxion" / "0.70.0"
STARTUP = {"hook_event_name": "SessionStart", "source": "startup"}
COMPACT = {**STARTUP, "source": "compact"}


def stamp(contract: str, schema: int = 2) -> str:
    return json.dumps(current_document(contract, schema))


def current_document(contract: str, schema: int = 2) -> dict:
    return {
        "schema": schema,
        "contract": contract,
        "plugin": "praxion",
        "profile": "managed",
        "first": {"version": None, "at": None},
        "answers": {"mode": "full", "placement": "in-repo", "capabilities": ["core"]},
        "surfaces": {},
    }


@pytest.mark.parametrize(
    ("stamp_text", "current", "expected"),
    [
        (None, "0.70.0", Standing.BEHIND),
        (json.dumps({"version": "0.60.0"}), "0.70.0", Standing.BEHIND),
        (stamp("0.70.0"), "0.70.0", Standing.CURRENT),
        (stamp("0.69.0"), "0.70.0", Standing.BEHIND),
        (stamp("0.9.0"), "0.10.0", Standing.BEHIND),
        (stamp("0.10.0"), "0.9.0", Standing.CURRENT),
        (stamp("0.71.0"), "0.70.0", Standing.CURRENT),
        (stamp("0.70.0", schema=3), "0.70.0", Standing.CURRENT),
    ],
    ids=[
        "no-stamp",
        "version-1-stamp",
        "same-contract",
        "older-contract",
        "older-by-number-not-by-text",
        "newer-by-number-not-by-text",
        "newer-contract",
        "newer-schema",
    ],
)
def test_standing_follows_the_recorded_contract(stamp_text, current, expected) -> None:
    assert standing_of(stamp_text, current) is expected


@pytest.mark.parametrize(
    ("stamp_text", "reason"),
    [
        ("not json", "Expecting value"),
        ("[]", "JSON object"),
        (json.dumps({"schema": 2}), "dotted integers"),
        (json.dumps({"schema": 2, "contract": 70}), "dotted integers"),
        (json.dumps({"schema": 2, "contract": "latest"}), "dotted integers"),
        (json.dumps({"schema": 1, "contract": "0.70.0"}), "whole number from 2"),
        (json.dumps({"schema": True, "contract": "0.70.0"}), "whole number from 2"),
    ],
    ids=[
        "not-json",
        "not-an-object",
        "no-contract",
        "number-contract",
        "word-contract",
        "schema-below-current",
        "schema-a-bool",
    ],
)
def test_standing_refuses_a_stamp_it_cannot_read(stamp_text, reason) -> None:
    with pytest.raises(ValueError, match=reason):
        standing_of(stamp_text, "0.70.0")


def test_version_key_orders_numbers_not_text() -> None:
    assert version_key("0.9.0") < version_key("0.10.0")


# One table of stamp shapes, read by the plugin's own stamp reader and by this check: the
# reader's verdict on each shape, and the standing this check must give it.
CURRENT_CONTRACT = "0.70.0"
STAMP_SHAPES = {
    "same-contract": (current_document("0.70.0"), "Stamp", Standing.CURRENT),
    "older-contract": (current_document("0.69.0"), "Stamp", Standing.BEHIND),
    "newer-contract": (current_document("0.71.0"), "Ahead", Standing.CURRENT),
    "newer-schema-same-contract": (current_document("0.70.0", 3), "Ahead", Standing.CURRENT),
    "newer-schema-older-contract": (current_document("0.60.0", 3), "Ahead", Standing.CURRENT),
    "newer-schema-newer-contract": (current_document("0.71.0", 3), "Ahead", Standing.CURRENT),
    "version-1-stamp": ({"onboarded_with_version": "0.60.0"}, "LegacyStamp", Standing.BEHIND),
}


@pytest.mark.parametrize("shape", STAMP_SHAPES)
def test_stamp_reader_reads_each_shape_as_the_table_says(shape) -> None:
    document, reading, _ = STAMP_SHAPES[shape]

    result = _project_stamp.parse_stamp(json.dumps(document), (), CURRENT_CONTRACT)

    assert type(result).__name__ == reading


@pytest.mark.parametrize("shape", STAMP_SHAPES)
def test_check_gives_each_stamp_shape_the_standing_the_table_says(shape) -> None:
    document, _, standing = STAMP_SHAPES[shape]

    assert standing_of(json.dumps(document), CURRENT_CONTRACT) is standing


@pytest.mark.parametrize(
    "document",
    [{"schema": 1, "contract": "0.70.0"}, {"schema": True, "contract": "0.70.0"}, []],
    ids=["schema-below-current", "schema-a-bool", "not-an-object"],
)
def test_stamp_reader_and_check_both_refuse_an_unreadable_stamp(document) -> None:
    text = json.dumps(document)

    with pytest.raises(_project_stamp.StampUnreadable):
        _project_stamp.parse_stamp(text, (), CURRENT_CONTRACT)
    with pytest.raises(ValueError, match="JSON object|whole number"):
        standing_of(text, CURRENT_CONTRACT)


def test_check_holds_the_stamp_schema_of_the_stamp_reader() -> None:
    assert STAMP_SCHEMA == _project_stamp.STAMP_SCHEMA


def test_check_holds_the_machinery_names_of_the_contract() -> None:
    contract_hooks = (
        _contract_machinery.SHIM_NAME,
        _contract_machinery.PRE_COMMIT_HOOK_NAME,
        *_contract_machinery.FINALIZE_HOOK_NAMES,
    )
    head, _, key = _contract_machinery.MERGE_DRIVER_KEY.rpartition(".")
    section, _, subsection = head.partition(".")

    assert sorted(HOOK_FILES) == sorted(contract_hooks)
    assert MERGE_DRIVER_ENTRY == (f'{section} "{subsection}"', key)


# The announcement: what the user sees and what the model is given.


@pytest.mark.parametrize("source", ["startup", "resume", "clear", "fork"])
@pytest.mark.parametrize("command_available", [True, False])
@pytest.mark.parametrize("fix", list(Fix))
def test_announcement_gives_the_user_one_line_and_the_model_one_line(
    fix, command_available, source
) -> None:
    document = announcement(fix, source, command_available)
    user_line = document["systemMessage"]
    model_line = document["hookSpecificOutput"]["additionalContext"]

    assert "\n" not in user_line
    assert len(user_line) <= USER_LINE_CEILING
    assert "\n" not in model_line
    assert len(model_line) <= MODEL_LINE_CEILING
    assert model_line.startswith(NOTICE_PREFIX)
    assert document["hookSpecificOutput"]["hookEventName"] == "SessionStart"


@pytest.mark.parametrize("fix", list(Fix))
def test_announcement_on_compact_gives_the_model_line_only(fix) -> None:
    document = announcement(fix, "compact", True)

    assert "systemMessage" not in document
    assert document["hookSpecificOutput"]["additionalContext"].startswith(NOTICE_PREFIX)


def test_announcement_of_an_upgrade_names_the_upgrade_skill_in_both_lines() -> None:
    document = announcement(Fix.UPGRADE, "startup", True)

    assert "/upgrade-project" in document["systemMessage"]
    assert "/upgrade-project" in document["hookSpecificOutput"]["additionalContext"]


def test_announcement_of_a_missing_machinery_names_the_command_and_the_skill() -> None:
    document = announcement(Fix.APPLY, "startup", True)

    assert "praxion-project apply" in document["systemMessage"]
    assert "/onboard-project" in document["systemMessage"]
    assert "praxion-project apply" in document["hookSpecificOutput"]["additionalContext"]


def test_announcement_offers_only_the_skill_when_the_command_is_not_installed() -> None:
    document = announcement(Fix.APPLY, "startup", False)

    assert "praxion-project" not in document["systemMessage"]
    assert "/onboard-project" in document["systemMessage"]
    assert "praxion-project" not in document["hookSpecificOutput"]["additionalContext"]
    assert "/onboard-project" in document["hookSpecificOutput"]["additionalContext"]


# The local machinery, read as files.


def with_machinery(
    root: Path, *, omit: tuple[str, ...] = (), driver: bool = True, hooks_path: str | None = None
) -> Path:
    git_dir = root / ".git"
    git_dir.mkdir(parents=True, exist_ok=True)
    hooks = root / (hooks_path or ".git/hooks")
    hooks.mkdir(parents=True, exist_ok=True)
    for name in HOOK_FILES:
        if name not in omit:
            (hooks / name).write_text("#!/bin/sh\n")
    config = "[core]\n\tbare = false\n"
    if hooks_path:
        config += f"\thooksPath = {hooks_path}\n"
    if driver:
        config += '[merge "observations-jsonl"]\n\tdriver = \\"/p/praxion-run\\" a %O %A %B\n'
    (git_dir / "config").write_text(config)
    return root


def test_a_clone_with_every_hook_and_the_merge_driver_has_its_local_machinery(tmp_path) -> None:
    assert has_local_machinery(with_machinery(tmp_path / "clone"))


@pytest.mark.parametrize("missing", HOOK_FILES)
def test_a_clone_missing_one_hook_file_lacks_its_local_machinery(tmp_path, missing) -> None:
    root = with_machinery(tmp_path / "clone", omit=(missing,))

    assert not has_local_machinery(root)


def test_a_clone_without_the_merge_driver_lacks_its_local_machinery(tmp_path) -> None:
    assert not has_local_machinery(with_machinery(tmp_path / "clone", driver=False))


def test_a_clone_reads_its_hooks_from_the_configured_hooks_path(tmp_path) -> None:
    root = with_machinery(tmp_path / "clone", hooks_path="managed-hooks")

    assert has_local_machinery(root)
    assert not (root / ".git" / "hooks" / "post-merge").exists()


def test_a_linked_worktree_reads_the_common_directory_of_its_clone(tmp_path) -> None:
    main = with_machinery(tmp_path / "main")
    worktree = tmp_path / "linked"
    worktree.mkdir()
    own_dir = main / ".git" / "worktrees" / "linked"
    own_dir.mkdir(parents=True)
    (own_dir / "commondir").write_text("../..\n")
    (worktree / ".git").write_text(f"gitdir: {own_dir}\n")

    assert has_local_machinery(worktree)


def test_a_directory_that_is_no_repository_cannot_be_read(tmp_path) -> None:
    with pytest.raises(OSError, match=".git"):
        has_local_machinery(tmp_path)


# The command, run as the gate starts it.


def run_check(
    *arguments: str, event: dict | str = STARTUP, path: Path | None = None, check: Path = CHECK
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-S", str(check), *arguments],
        input=event if isinstance(event, str) else json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": str(path or "")},
    )


def project_with(
    root: Path, stamp_text, *, machinery: bool = True, repository: bool = True
) -> Path:
    (root / ".ai-state").mkdir(parents=True)
    if stamp_text is not None:
        (root / STAMP_PATH).write_text(stamp_text)
    if not repository:
        return root
    return with_machinery(root, omit=() if machinery else HOOK_FILES, driver=machinery)


def installed_command(bin_dir: Path) -> Path:
    bin_dir.mkdir()
    command = bin_dir / "praxion-project"
    command.write_text("#!/bin/sh\n")
    command.chmod(0o755)
    return bin_dir


def test_check_prints_nothing_for_a_current_project_with_its_machinery(tmp_path) -> None:
    root = project_with(tmp_path / "project", stamp(plugin_contract()))

    result = run_check(str(root))

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


@pytest.mark.parametrize(
    "build",
    [
        lambda root: project_with(root, "{"),
        lambda root: project_with(root, stamp(plugin_contract()), repository=False),
    ],
    ids=["unreadable-stamp", "not-a-repository"],
)
def test_check_prints_nothing_when_anything_cannot_be_read(tmp_path, build) -> None:
    root = build(tmp_path / "project")

    result = run_check(str(root))

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_check_prints_nothing_when_the_event_cannot_be_read(tmp_path) -> None:
    root = project_with(tmp_path / "project", stamp("0.0.1"))

    result = run_check(str(root), event="not json")

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_check_prints_nothing_without_a_top_level() -> None:
    result = run_check()

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


@pytest.mark.parametrize(
    "stamp_text", [lambda: stamp("0.0.1"), lambda: None], ids=["older-contract", "no-stamp"]
)
def test_check_names_the_upgrade_skill_for_a_project_that_is_behind(tmp_path, stamp_text) -> None:
    root = project_with(tmp_path / "project", stamp_text())

    result = run_check(str(root))
    output = json.loads(result.stdout)

    assert (result.returncode, result.stderr) == (0, "")
    assert "/upgrade-project" in output["systemMessage"]
    assert "/upgrade-project" in output["hookSpecificOutput"]["additionalContext"]


def test_check_names_apply_for_a_clone_without_its_machinery(tmp_path) -> None:
    root = project_with(tmp_path / "project", stamp(plugin_contract()), machinery=False)
    path = installed_command(tmp_path / "bin")

    result = run_check(str(root), path=path)
    output = json.loads(result.stdout)

    assert (result.returncode, result.stderr) == (0, "")
    assert "praxion-project apply" in output["systemMessage"]
    assert "/onboard-project" in output["hookSpecificOutput"]["additionalContext"]


def test_check_offers_only_the_skill_when_the_command_is_not_on_the_path(tmp_path) -> None:
    root = project_with(tmp_path / "project", stamp(plugin_contract()), machinery=False)
    (tmp_path / "bin").mkdir()

    result = run_check(str(root), path=tmp_path / "bin")

    assert "praxion-project" not in result.stdout


def test_check_gives_the_model_alone_a_line_on_compact(tmp_path) -> None:
    root = project_with(tmp_path / "project", stamp("0.0.1"))

    output = json.loads(run_check(str(root), event=COMPACT).stdout)

    assert "systemMessage" not in output
    assert output["hookSpecificOutput"]["additionalContext"].startswith(NOTICE_PREFIX)


def test_check_writes_nothing_into_the_project(tmp_path) -> None:
    root = project_with(tmp_path / "project", stamp("0.0.1"))
    before = sorted(path.relative_to(root) for path in root.rglob("*"))

    run_check(str(root))

    assert sorted(path.relative_to(root) for path in root.rglob("*")) == before


def test_the_longest_line_fits_its_ceilings_from_a_plugin_cache_path(tmp_path) -> None:
    plugin = tmp_path / "home" / CACHE_PATH
    (plugin / "hooks").mkdir(parents=True)
    (plugin / "scripts").mkdir()
    shutil.copy(CHECK, plugin / "hooks" / "project_check.py")
    shutil.copy(PLUGIN_SCRIPTS / "_contract_version.py", plugin / "scripts")
    root = project_with(tmp_path / "project", stamp(plugin_contract()), machinery=False)
    path = installed_command(tmp_path / "bin")

    result = run_check(str(root), path=path, check=plugin / "hooks" / "project_check.py")
    output = json.loads(result.stdout)

    assert len(output["systemMessage"]) <= USER_LINE_CEILING
    assert len(output["hookSpecificOutput"]["additionalContext"]) <= MODEL_LINE_CEILING
    assert str(plugin) not in result.stdout


def test_check_runs_under_the_oldest_supported_python() -> None:
    ast.parse(CHECK.read_text(), feature_version=LEGACY_FLOOR)


def imported_roots(tree: ast.AST) -> set[str]:
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            roots.add((node.module or "").split(".")[0])
    return roots


def test_check_imports_nothing_of_praxion_but_the_contract_version() -> None:
    imported = imported_roots(ast.parse(CHECK.read_text()))

    assert imported - set(sys.stdlib_module_names) == {PLUGIN_SCRIPT_IMPORT}
