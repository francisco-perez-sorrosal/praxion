"""Unit tests for `_project_apply.py`: plans built by hand, applied to files in a tmp_path."""

from __future__ import annotations

import json
import os
import subprocess
from hashlib import sha256
from pathlib import Path

import _project_apply
import pytest
from _exit_contract import EXIT_ENVIRONMENT, EXIT_REFUSED
from _project_answers import Answers
from _project_apply import WriteFailed, apply_committed, template_reader
from _project_contract import Contract
from _project_plan import STAMP_SURFACE_ID, Action, ActionVerb, Plan, PlanRefused
from _project_stamp import NOT_RECORDED, STAMP_PATH, Profile, Stamp, SurfaceRecord, render_stamp
from _project_surface import (
    Capability,
    CreateIfAbsent,
    EnsureLines,
    JsonEntries,
    JsonSetting,
    Klass,
    Link,
    ManagedBlock,
    ManagedHeader,
    Mode,
    Placement,
    RetiredSetting,
    Scope,
    Seed,
    SurfaceSpec,
)

VERSION = "0.70.0"
ANSWERS = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE}))
PLAN_DIGEST_PREFIX = "sha256:"


def row(surface_id, policy, scope=Scope.COMMITTED, klass=Klass.MACHINERY) -> SurfaceSpec:
    return SurfaceSpec(surface_id, scope, klass, policy, since=VERSION, changed_in=VERSION)


def act(spec, verb=ActionVerb.UPDATE, order=0) -> Action:
    path = getattr(spec.policy, "path", None) or STAMP_PATH
    return Action(order, spec.id, verb, path, None, None, spec.scope)


def stamp_with(**keywords) -> Stamp:
    return Stamp(VERSION, Profile.MANAGED, NOT_RECORDED, ANSWERS, **keywords)


def apply(root, specs, actions, *, templates=None, stamp=None, expect=None, past=None):
    contract = Contract(VERSION, tuple(specs), (), "contract-digest")
    plan = Plan(tuple(actions), stamp, VERSION, "contract-digest")
    return apply_committed(
        plan,
        contract,
        root,
        lambda spec: (templates or {})[spec.id],
        expect=expect,
        past_templates=past or {},
    )


def put(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def read(root: Path, relative: str) -> str:
    return (root / relative).read_bytes().decode("utf-8")


# --- Blocks inside a shared file ---------------------------------------------------------------

BLOCK = row("process", ManagedBlock("CLAUDE.md", "## Process", "b/process.md"))
NEW_BLOCK = "## Process\n\nThe new text.\n"


def test_a_block_is_replaced_in_place_and_the_users_sections_stay_byte_identical(tmp_path):
    before = "# Mine\n\nintro\n\n## Process\n\nthe old text\n\n\n## Mine too\n\nkept\r\n"
    put(tmp_path, "CLAUDE.md", before)

    apply(tmp_path, [BLOCK], [act(BLOCK)], templates={BLOCK.id: NEW_BLOCK})

    assert read(tmp_path, "CLAUDE.md") == (
        "# Mine\n\nintro\n\n## Process\n\nThe new text.\n\n\n## Mine too\n\nkept\r\n"
    )


def test_a_block_missing_from_the_file_is_appended_after_one_blank_line(tmp_path):
    put(tmp_path, "CLAUDE.md", "# Mine\n\nno trailing newline")

    apply(tmp_path, [BLOCK], [act(BLOCK, ActionVerb.ADD)], templates={BLOCK.id: NEW_BLOCK})

    assert read(tmp_path, "CLAUDE.md") == "# Mine\n\nno trailing newline\n\n" + NEW_BLOCK


def test_a_block_creates_its_file_when_there_is_none(tmp_path):
    apply(tmp_path, [BLOCK], [act(BLOCK, ActionVerb.ADD)], templates={BLOCK.id: NEW_BLOCK})

    assert read(tmp_path, "CLAUDE.md") == NEW_BLOCK


# --- Lines ------------------------------------------------------------------------------------

IGNORE = row(
    "gitignore",
    EnsureLines(".gitignore", "AI assistants", (".ai-work/", ".env"), retired=("old/",)),
)


def test_lines_join_praxions_own_block_and_every_other_line_stays_in_order(tmp_path):
    put(tmp_path, ".gitignore", "build/\n# AI assistants\n.ai-work/\nold/\n\ndist/\nold/ \n")

    apply(tmp_path, [IGNORE], [act(IGNORE)])

    assert read(tmp_path, ".gitignore") == "build/\n# AI assistants\n.ai-work/\n.env\n\ndist/\n"


def test_lines_start_a_block_at_the_end_when_the_file_has_none(tmp_path):
    put(tmp_path, ".gitignore", "build/\ndist/")

    apply(tmp_path, [IGNORE], [act(IGNORE, ActionVerb.ADD)])

    assert read(tmp_path, ".gitignore") == "build/\ndist/\n\n# AI assistants\n.ai-work/\n.env\n"


def test_lines_create_a_file_that_is_not_there_and_keep_its_line_endings_when_it_is(tmp_path):
    apply(tmp_path, [IGNORE], [act(IGNORE, ActionVerb.ADD)])
    assert read(tmp_path, ".gitignore") == "# AI assistants\n.ai-work/\n.env\n"

    put(tmp_path, ".gitignore", "build/\r\n")
    apply(tmp_path, [IGNORE], [act(IGNORE)])
    assert read(tmp_path, ".gitignore") == "build/\r\n\r\n# AI assistants\r\n.ai-work/\r\n.env\r\n"


# --- JSON entries -----------------------------------------------------------------------------

SETTINGS = row(
    "settings",
    JsonEntries(".claude/settings.json", "/permissions/allow", ("Edit(x)",), ("Write(x)",)),
)


def test_entries_keep_every_entry_and_key_praxion_never_shipped_in_order(tmp_path):
    document = {
        "model": "opus",
        "permissions": {"deny": ["Read(.env)"], "allow": ["Bash(ls)", "Write(x)", "Bash(git *)"]},
    }
    put(tmp_path, ".claude/settings.json", json.dumps(document, indent=4) + "\n")

    apply(tmp_path, [SETTINGS], [act(SETTINGS)])

    expected = {
        "model": "opus",
        "permissions": {"deny": ["Read(.env)"], "allow": ["Bash(ls)", "Bash(git *)", "Edit(x)"]},
    }
    assert read(tmp_path, ".claude/settings.json") == json.dumps(expected, indent=4) + "\n"


def test_a_document_that_needs_no_change_is_not_rewritten(tmp_path):
    compact = '{"permissions":{"allow":["Edit(x)"]},"keep": 1}'
    path = put(tmp_path, ".claude/settings.json", compact)

    written = apply(tmp_path, [SETTINGS], [act(SETTINGS)])

    assert written == ()
    assert path.read_bytes() == compact.encode()


RETIRED_SWITCH = RetiredSetting("/env/SWITCH", "0")
SETTINGS_WITH_RETIRED_SWITCH = row(
    "settings",
    JsonEntries(
        ".claude/settings.json",
        "/permissions/allow",
        ("Edit(x)",),
        (),
        retired_settings=(RETIRED_SWITCH,),
    ),
)


@pytest.mark.parametrize(
    ("env", "left"),
    [
        ({"SWITCH": "0"}, {}),
        ({"SWITCH": "0", "MINE": "on"}, {"env": {"MINE": "on"}}),
        ({"SWITCH": "1"}, {"env": {"SWITCH": "1"}}),
    ],
    ids=["praxions-value-goes-with-its-emptied-object", "other-keys-stay", "the-users-value-stays"],
)
def test_a_retired_setting_goes_only_while_it_holds_the_value_praxion_wrote(tmp_path, env, left):
    put(tmp_path, ".claude/settings.json", json.dumps({"env": env, "permissions": {"allow": []}}))

    apply(tmp_path, [SETTINGS_WITH_RETIRED_SWITCH], [act(SETTINGS_WITH_RETIRED_SWITCH)])

    document = json.loads(read(tmp_path, ".claude/settings.json"))
    assert document == {**left, "permissions": {"allow": ["Edit(x)"]}}


def test_a_retired_setting_alone_is_enough_to_rewrite_the_document(tmp_path):
    current = '{"env": {"SWITCH": "0"}, "permissions": {"allow": ["Edit(x)"]}}'
    put(tmp_path, ".claude/settings.json", current)

    written = apply(tmp_path, [SETTINGS_WITH_RETIRED_SWITCH], [act(SETTINGS_WITH_RETIRED_SWITCH)])

    assert written == (".claude/settings.json",)
    assert json.loads(read(tmp_path, ".claude/settings.json")) == {
        "permissions": {"allow": ["Edit(x)"]}
    }


def test_entries_build_the_array_and_its_objects_in_a_new_file(tmp_path):
    apply(tmp_path, [SETTINGS], [act(SETTINGS, ActionVerb.ADD)])

    assert json.loads(read(tmp_path, ".claude/settings.json")) == {
        "permissions": {"allow": ["Edit(x)"]}
    }


OPT_OUT = row(
    "observability-opt-out",
    JsonSetting(".claude/settings.json", "/env/PRAXION_DISABLE_OBSERVABILITY", "1"),
)
LINK_KEY = row("link-key", JsonSetting(".obsidian/app.json", "/useMarkdownLinks", True))


def test_a_setting_creates_its_file_and_the_objects_leading_to_its_key(tmp_path):
    apply(tmp_path, [OPT_OUT], [act(OPT_OUT, ActionVerb.ADD)])

    assert read(tmp_path, ".claude/settings.json") == (
        '{\n  "env": {\n    "PRAXION_DISABLE_OBSERVABILITY": "1"\n  }\n}\n'
    )


def test_a_setting_joins_the_document_and_every_other_key_stays_in_its_place(tmp_path):
    put(tmp_path, ".obsidian/app.json", '{\n    "theme": "dark",\n    "spellcheck": false\n}\n')

    apply(tmp_path, [LINK_KEY], [act(LINK_KEY, ActionVerb.ADD)])

    assert read(tmp_path, ".obsidian/app.json") == (
        '{\n    "theme": "dark",\n    "spellcheck": false,\n    "useMarkdownLinks": true\n}\n'
    )


def test_a_taken_setting_is_overwritten_where_it_stands(tmp_path):
    put(tmp_path, ".obsidian/app.json", '{"useMarkdownLinks": false, "theme": "dark"}')

    apply(tmp_path, [LINK_KEY], [act(LINK_KEY, ActionVerb.TAKE)])

    assert read(tmp_path, ".obsidian/app.json") == (
        '{\n  "useMarkdownLinks": true,\n  "theme": "dark"\n}'
    )


def test_a_document_already_holding_the_setting_is_not_rewritten_and_one_is_not_true(tmp_path):
    compact = '{"useMarkdownLinks":true,"theme":"dark"}'
    path = put(tmp_path, ".obsidian/app.json", compact)

    assert apply(tmp_path, [LINK_KEY], [act(LINK_KEY)]) == ()
    assert path.read_bytes() == compact.encode()

    put(tmp_path, ".obsidian/app.json", '{"useMarkdownLinks": 1}')
    apply(tmp_path, [LINK_KEY], [act(LINK_KEY, ActionVerb.TAKE)])
    assert json.loads(read(tmp_path, ".obsidian/app.json")) == {"useMarkdownLinks": True}


def test_a_setting_under_a_value_that_is_not_an_object_fails_the_write(tmp_path):
    put(tmp_path, ".claude/settings.json", '{"env": ["not", "an", "object"]}')

    with pytest.raises(WriteFailed, match="not an object"):
        apply(tmp_path, [OPT_OUT], [act(OPT_OUT)])


# --- Whole files and declared regions ---------------------------------------------------------

LEDGER = row(
    "ledger", ManagedHeader(".ai-state/LEDGER.md", "| id | note |", "r/l.tmpl"), klass=Klass.RECORD
)
LEDGER_TEMPLATE = "# Ledger\n\n| id | note | owner |\n|----|------|-------|\n"
PRIORS = row(
    "priors", ManagedHeader(".ai-state/PRIORS.md", "**Begins**:", "r/p.tmpl"), klass=Klass.RECORD
)
PRIORS_TEMPLATE = "# Priors\n\n**Begins**: 2026-11-25T00:00:00Z\n\n## Sealed\n"


def test_a_ledgers_header_is_repaired_and_the_rows_under_it_are_never_touched(tmp_path):
    put(tmp_path, ".ai-state/LEDGER.md", "# Mine\n\n| id | note |\r\n|----|------|\n| 1 | a |\n")

    apply(tmp_path, [LEDGER], [act(LEDGER)], templates={LEDGER.id: LEDGER_TEMPLATE})

    assert read(tmp_path, ".ai-state/LEDGER.md") == (
        "# Mine\n\n| id | note | owner |\r\n|----|------|\n| 1 | a |\n"
    )


EARLIER_LEDGER_TEMPLATE = (
    "# Ledger\n\nOlder prose.\n\n| id | note | owner |\n|----|------|-------|\n"
)
EARLIER_RELEASES = {LEDGER.id: frozenset({sha256(EARLIER_LEDGER_TEMPLATE.encode()).hexdigest()})}


def test_a_ledger_still_an_earlier_releases_template_is_replaced_by_todays_whole(tmp_path):
    put(tmp_path, ".ai-state/LEDGER.md", EARLIER_LEDGER_TEMPLATE)

    apply(
        tmp_path,
        [LEDGER],
        [act(LEDGER)],
        templates={LEDGER.id: LEDGER_TEMPLATE},
        past=EARLIER_RELEASES,
    )

    assert read(tmp_path, ".ai-state/LEDGER.md") == LEDGER_TEMPLATE


def test_a_ledger_with_rows_below_an_earlier_template_keeps_everything_but_its_region(tmp_path):
    with_a_row = EARLIER_LEDGER_TEMPLATE + "| 1 | a | me |\n"
    put(tmp_path, ".ai-state/LEDGER.md", with_a_row)

    apply(
        tmp_path,
        [LEDGER],
        [act(LEDGER)],
        templates={LEDGER.id: LEDGER_TEMPLATE},
        past=EARLIER_RELEASES,
    )

    assert read(tmp_path, ".ai-state/LEDGER.md") == with_a_row


def test_a_declared_label_missing_from_a_ledger_is_added_before_its_first_section(tmp_path):
    put(tmp_path, ".ai-state/PRIORS.md", "# Priors\n\nprose\n\n## Sealed\n\n| row |\n")

    apply(tmp_path, [PRIORS], [act(PRIORS)], templates={PRIORS.id: PRIORS_TEMPLATE})

    assert read(tmp_path, ".ai-state/PRIORS.md") == (
        "# Priors\n\nprose\n\n**Begins**: 2026-11-25T00:00:00Z\n\n## Sealed\n\n| row |\n"
    )


def test_a_whole_file_is_written_from_its_template_and_a_seed_is_created_once(tmp_path):
    whole = row("contributing", CreateIfAbsent("CONTRIBUTING.md", "t/c.tmpl"))
    seed = row("log", Seed(".ai-state/log.md", "r/log.tmpl"), klass=Klass.RECORD)
    templates = {whole.id: "# Contributing\n", seed.id: "# Log\n"}

    written = apply(
        tmp_path,
        [whole, seed],
        [act(whole, ActionVerb.ADD, 0), act(seed, ActionVerb.ADD, 1)],
        templates=templates,
    )

    assert written == ("CONTRIBUTING.md", ".ai-state/log.md")
    assert read(tmp_path, ".ai-state/log.md") == "# Log\n"


def test_the_template_reader_hands_back_a_templates_bytes_untranslated(tmp_path):
    (tmp_path / "t").mkdir()
    (tmp_path / "t" / "c.tmpl").write_bytes(b"a\r\nb\n")
    spec = row("c", CreateIfAbsent("C.md", "t/c.tmpl"))

    assert template_reader(tmp_path)(spec) == "a\r\nb\n"


# --- The stamp and the no-op re-run -----------------------------------------------------------


def test_the_stamp_is_written_last_and_keeps_the_keys_it_does_not_know(tmp_path):
    stamp = stamp_with(
        surfaces={"process": SurfaceRecord("a" * 64, {"future": "7"})},
        unknown_keys={"newer": '"x"'},
    )
    stamp_action = Action(
        9, STAMP_SURFACE_ID, ActionVerb.ADD, STAMP_PATH, None, None, Scope.COMMITTED
    )

    written = apply(
        tmp_path,
        [BLOCK],
        [stamp_action, act(BLOCK, ActionVerb.ADD)],
        templates={BLOCK.id: NEW_BLOCK},
        stamp=stamp,
    )

    assert written == ("CLAUDE.md", STAMP_PATH)
    assert (tmp_path / STAMP_PATH).read_bytes() == render_stamp(stamp)
    assert json.loads(read(tmp_path, STAMP_PATH))["newer"] == "x"


def test_a_second_run_changes_no_byte_and_writes_no_file(tmp_path):
    specs = [BLOCK, IGNORE, SETTINGS]
    actions = [
        act(BLOCK, ActionVerb.ADD),
        act(IGNORE, ActionVerb.ADD),
        act(SETTINGS, ActionVerb.ADD),
    ]
    stamp = stamp_with()
    actions.append(
        Action(9, STAMP_SURFACE_ID, ActionVerb.ADD, STAMP_PATH, None, None, Scope.COMMITTED)
    )
    first = apply(tmp_path, specs, actions, templates={BLOCK.id: NEW_BLOCK}, stamp=stamp)
    snapshot = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    marks = {p: p.stat().st_mtime_ns for p in snapshot}

    second = apply(tmp_path, specs, actions, templates={BLOCK.id: NEW_BLOCK}, stamp=stamp)

    assert len(first) == 4
    assert second == ()
    assert snapshot == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert marks == {p: p.stat().st_mtime_ns for p in snapshot}


# --- Approval, ordering and effects -----------------------------------------------------------


def test_a_digest_that_is_not_the_plans_refuses_before_any_file_is_written(tmp_path):
    plan = Plan((act(BLOCK, ActionVerb.ADD),), None, VERSION, "contract-digest")

    with pytest.raises(PlanRefused) as refused:
        apply(
            tmp_path,
            [BLOCK],
            list(plan.actions),
            templates={BLOCK.id: NEW_BLOCK},
            expect="sha256:0",
        )

    assert refused.value.code == "plan-changed"
    assert refused.value.status == EXIT_REFUSED
    assert not (tmp_path / "CLAUDE.md").exists()


def test_the_plans_own_digest_is_accepted_with_or_without_its_prefix(tmp_path):
    plan = Plan((act(BLOCK, ActionVerb.ADD),), None, VERSION, "contract-digest")
    for approved in (plan.digest, PLAN_DIGEST_PREFIX + plan.digest):
        apply(
            tmp_path, [BLOCK], list(plan.actions), templates={BLOCK.id: NEW_BLOCK}, expect=approved
        )


def test_actions_apply_in_the_plans_order_whatever_order_they_are_given(tmp_path):
    first = row("a", CreateIfAbsent("a.md", "t/a"))
    second = row("b", CreateIfAbsent("b.md", "t/b"))

    written = apply(
        tmp_path,
        [first, second],
        [act(second, ActionVerb.ADD, 2), act(first, ActionVerb.ADD, 1)],
        templates={"a": "A\n", "b": "B\n"},
    )

    assert written == ("a.md", "b.md")


def test_local_machinery_a_keep_and_a_report_are_left_alone_and_nothing_is_staged(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    link = row("link", Link(".praxion-link", ".praxion-state/x"), Scope.LOCAL)
    actions = [
        act(link, ActionVerb.ADD),
        Action(0, BLOCK.id, ActionVerb.KEEP, "CLAUDE.md", "a", "b", Scope.COMMITTED),
        act(IGNORE, ActionVerb.ADD),
    ]

    written = apply(tmp_path, [link, BLOCK, IGNORE], actions, templates={BLOCK.id: NEW_BLOCK})

    assert written == (".gitignore",)
    assert not (tmp_path / ".praxion-link").exists()
    assert not (tmp_path / "CLAUDE.md").exists()
    staged = subprocess.run(
        ["git", "-C", str(tmp_path), "diff", "--cached", "--name-only"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert staged.stdout == ""
    log = subprocess.run(["git", "-C", str(tmp_path), "log"], capture_output=True, text=True)
    assert log.returncode != 0  # no commit was made


# --- The one write ----------------------------------------------------------------------------


def test_a_file_keeps_its_permissions_and_a_link_is_followed_to_where_the_file_lives(tmp_path):
    real = put(tmp_path, "shadow/CLAUDE.md", "## Process\n\nold\n")
    real.chmod(0o640)
    (tmp_path / "CLAUDE.md").symlink_to("shadow/CLAUDE.md")

    apply(tmp_path, [BLOCK], [act(BLOCK)], templates={BLOCK.id: NEW_BLOCK})

    assert (tmp_path / "CLAUDE.md").is_symlink()
    assert real.read_bytes() == NEW_BLOCK.encode()
    assert real.stat().st_mode & 0o777 == 0o640


def test_a_failed_rename_leaves_the_old_file_whole_and_no_temporary_file(tmp_path, monkeypatch):
    put(tmp_path, "CLAUDE.md", "## Process\n\nold\n")

    def refuse(source, target):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(WriteFailed):
        apply(tmp_path, [BLOCK], [act(BLOCK)], templates={BLOCK.id: NEW_BLOCK})

    assert read(tmp_path, "CLAUDE.md") == "## Process\n\nold\n"
    assert [p.name for p in tmp_path.iterdir()] == ["CLAUDE.md"]


def test_a_failed_write_says_how_many_files_were_already_changed(tmp_path):
    first = row("a", CreateIfAbsent("a.md", "t/a"))
    blocked = row("b", CreateIfAbsent("blocked/b.md", "t/b"))
    put(tmp_path, "blocked", "a file where a directory is needed")

    with pytest.raises(WriteFailed) as failed:
        apply(
            tmp_path,
            [first, blocked],
            [act(first, ActionVerb.ADD, 1), act(blocked, ActionVerb.ADD, 2)],
            templates={"a": "A\n", "b": "B\n"},
        )

    assert failed.value.status == EXIT_ENVIRONMENT
    assert (failed.value.code, failed.value.path, failed.value.written) == (
        "write-failed",
        "blocked/b.md",
        1,
    )


def test_the_module_never_runs_a_command(tmp_path):
    assert not hasattr(_project_apply, "subprocess")


# --- Removal: Praxion's part taken out, the rest of the file as it was --------------------------

LAUNCHER = row("launcher", CreateIfAbsent("scripts/launch", "t/launch.tmpl"))
NOTES = row("notes", CreateIfAbsent("NOTES.md", "t/notes.tmpl"))


def test_a_removed_file_praxion_wrote_is_deleted(tmp_path):
    put(tmp_path, "scripts/launch", "#!/bin/sh\n")

    apply(tmp_path, [LAUNCHER], [act(LAUNCHER, ActionVerb.REMOVE)])

    assert not (tmp_path / "scripts" / "launch").exists()


@pytest.mark.parametrize(
    ("text", "left"),
    [
        ("# Mine\n\n## Process\n\nOld.\n\n## Yours\n\nKept.\n", "# Mine\n\n## Yours\n\nKept.\n"),
        ("# Mine\n\nKept.\n\n## Process\n\nOld.\n", "# Mine\n\nKept.\n"),
    ],
    ids=["between-sections", "last-in-the-file"],
)
def test_a_removed_block_goes_with_the_blank_line_that_set_it_off(tmp_path, text, left):
    put(tmp_path, "CLAUDE.md", text)

    apply(tmp_path, [BLOCK], [act(BLOCK, ActionVerb.REMOVE)])

    assert read(tmp_path, "CLAUDE.md") == left


def test_removed_lines_take_their_heading_once_it_heads_nothing(tmp_path):
    put(tmp_path, ".gitignore", "build/\n\n# AI assistants\n.ai-work/\n.env\n")

    apply(tmp_path, [IGNORE], [act(IGNORE, ActionVerb.REMOVE)])

    assert read(tmp_path, ".gitignore") == "build/\n"


def test_removed_lines_leave_the_users_own_copy_outside_their_block(tmp_path):
    put(tmp_path, ".gitignore", ".env\n\n# AI assistants\n.ai-work/\n.env\nmine/\n")

    apply(tmp_path, [IGNORE], [act(IGNORE, ActionVerb.REMOVE)])

    assert read(tmp_path, ".gitignore") == ".env\n\n# AI assistants\nmine/\n"


def test_removed_entries_leave_the_users_keys_and_take_an_emptied_array(tmp_path):
    put(tmp_path, ".claude/settings.json", '{"permissions": {"allow": ["Edit(x)"]}, "a": 1}\n')

    apply(tmp_path, [SETTINGS], [act(SETTINGS, ActionVerb.REMOVE)])

    assert json.loads(read(tmp_path, ".claude/settings.json")) == {"a": 1}


def test_a_removed_setting_takes_each_object_it_leaves_empty_and_a_changed_one_stays(tmp_path):
    put(tmp_path, ".claude/settings.json", '{"env": {"PRAXION_DISABLE_OBSERVABILITY": "1"}}\n')
    put(tmp_path, ".obsidian/app.json", '{"useMarkdownLinks": 1}\n')

    apply(
        tmp_path,
        [OPT_OUT, LINK_KEY],
        [act(OPT_OUT, ActionVerb.REMOVE), act(LINK_KEY, ActionVerb.REMOVE)],
    )

    assert json.loads(read(tmp_path, ".claude/settings.json")) == {}
    assert read(tmp_path, ".obsidian/app.json") == '{"useMarkdownLinks": 1}\n'


def test_a_new_file_opening_with_a_shebang_is_made_executable(tmp_path):
    templates = {LAUNCHER.id: "#!/bin/sh\nexit 0\n", NOTES.id: "plain\n"}

    apply(
        tmp_path,
        [LAUNCHER, NOTES],
        [act(LAUNCHER, ActionVerb.ADD), act(NOTES, ActionVerb.ADD)],
        templates=templates,
    )

    assert os.access(tmp_path / "scripts" / "launch", os.X_OK)
    assert not os.access(tmp_path / "NOTES.md", os.X_OK)
