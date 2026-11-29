"""Unit tests for `_shipped_inventory.py`: the rules the parser holds the inventory to."""

from __future__ import annotations

from pathlib import Path

import _shipped_inventory as inv
import pytest

HEAD = """\
schema = 1

[run.ruff]
stack = "python"
installer = "uv"
packages = ["ruff"]
commands = [["ruff", "check", "{check}"], ["ruff", "format", "--check", "{check}"]]
check = ["fitness/tests/test_starter.py", "src/"]
version_of = "ruff"

[run.import-linter]
stack = "python"
installer = "uv"
packages = ["import-linter"]
commands = [["lint-imports", "--config", "fitness/import-linter.cfg", "--no-cache"]]
configs = ["fitness/import-linter.cfg"]

[stand_in.python]
files = { "pyproject.toml" = "[project]\\nname = 'stand-in'\\n" }
fill = { "fitness/import-linter.cfg" = { YOUR_ROOT_PACKAGE = "stand_in" } }

[canary]
destination = "fitness/import-linter.cfg"
invocation = "import-linter"
rename = ["broken_contract_guidance", "description"]

"""

RUN_ENTRY = """\
[[entry]]
shipped = "claude/aac-templates/fitness-starter.py.tmpl"
placement = { capability = "aac", stacks = ["python"], destination = "fitness/tests/test_starter.py" }
reader = [ { tool = "ruff", standing = "run" } ]
"""


def parse(text: str = HEAD, entries: str = "") -> inv.Inventory:
    return inv.parse_inventory(text + entries)


def refused(text: str, entries: str = "") -> str:
    with pytest.raises(inv.InventoryError) as raised:
        parse(text, entries)
    return str(raised.value)


def entry_with(placement: str = "", reader: str = "[]", shipped: str = "a/b.tmpl") -> str:
    line = f"placement = {placement}\n" if placement else ""
    return f'[[entry]]\nshipped = "{shipped}"\n{line}reader = {reader}\n'


PYTHON_PLACEMENT = (
    '{ capability = "aac", stacks = ["python"], destination = "fitness/tests/test_starter.py" }'
)


def test_a_head_with_no_entries_parses_into_its_tables():
    inventory = parse()

    assert inventory.schema == 1
    assert [i.tool for i in inventory.invocations] == ["ruff", "import-linter"]
    assert inventory.stand_ins[0].fill == (
        ("fitness/import-linter.cfg", (("YOUR_ROOT_PACKAGE", "stand_in"),)),
    )
    assert inventory.canary.rename == ("broken_contract_guidance", "description")
    assert inventory.entries == ()


def test_an_entry_reads_each_of_the_three_standings_as_its_own_type():
    readers = (
        '[ { tool = "ruff", standing = "run" },'
        ' { tool = "mypy", standing = "pinned", pin_location = "pyproject.toml", pin_version = "1.2" },'
        ' { tool = "d2", standing = "not run", reason = "it renders diagrams, not source" } ]'
    )

    (entry,) = parse(entries=entry_with(PYTHON_PLACEMENT, readers)).entries

    assert entry.readers == (
        inv.Run("ruff"),
        inv.Pinned("mypy", "pyproject.toml", "1.2"),
        inv.NotRun("d2", "it renders diagrams, not source"),
    )


def test_a_run_entry_keeps_its_placement():
    (entry,) = parse(entries=RUN_ENTRY).entries

    assert entry.placement == inv.Placement("aac", ("python",), "fitness/tests/test_starter.py")


def test_a_schema_other_than_one_is_refused():
    message = refused(HEAD.replace("schema = 1", "schema = 2"))

    assert "schema" in message


def test_two_entries_for_one_shipped_path_are_refused():
    twice = entry_with(shipped="a/b.tmpl") + entry_with(shipped="a/b.tmpl")

    assert "a/b.tmpl" in refused(HEAD, twice)


def test_a_file_written_into_no_project_cannot_have_a_run_reader():
    entry = entry_with(reader='[ { tool = "ruff", standing = "run" } ]')

    message = refused(HEAD, entry)

    assert "a/b.tmpl" in message
    assert "ruff" in message
    assert "python project" in message, "the run tool's stack is not named"
    assert "fitness/tests/test_starter.py" in message, "a path the invocation reads is not named"
    assert "fitness/import-linter.cfg" not in message, "another tool's configuration is named"


def test_a_file_written_into_no_project_names_the_configs_its_run_tool_reads():
    entry = entry_with(reader='[ { tool = "import-linter", standing = "run" } ]')

    message = refused(HEAD, entry)

    assert "a/b.tmpl" in message
    assert "python project" in message
    assert "configs ['fitness/import-linter.cfg']" in message


def test_a_run_reader_without_an_invocation_is_refused():
    entry = entry_with(PYTHON_PLACEMENT, '[ { tool = "biome", standing = "run" } ]')

    message = refused(HEAD, entry)

    assert "biome" in message
    assert "[run.biome]" in message
    assert "a/b.tmpl" in message
    assert "stacks ['python']" in message
    assert "fitness/tests/test_starter.py" in message


def test_a_run_reader_whose_invocation_runs_in_another_stack_is_refused():
    placement = PYTHON_PLACEMENT.replace('"python"', '"rust"')
    entry = entry_with(placement, '[ { tool = "ruff", standing = "run" } ]')

    message = refused(HEAD, entry)

    assert "ruff" in message
    assert "python project" in message
    assert "a/b.tmpl" in message
    assert "stacks ['rust']" in message
    assert "fitness/tests/test_starter.py" in message


def test_a_run_pair_whose_destination_the_invocation_never_hands_over_is_refused():
    placement = PYTHON_PLACEMENT.replace("fitness/tests/test_starter.py", "elsewhere.py")
    entry = entry_with(placement, '[ { tool = "ruff", standing = "run" } ]')

    message = refused(HEAD, entry)

    assert "elsewhere.py" in message
    assert "configs" in message
    assert "a/b.tmpl" in message
    assert "stacks ['python']" in message


def test_check_files_without_a_check_placeholder_in_a_command_are_refused():
    text = HEAD.replace(
        'commands = [["ruff", "check", "{check}"], ["ruff", "format", "--check", "{check}"]]',
        'commands = [["ruff", "check", "src/"]]',
    )

    message = refused(text)

    assert "[run.ruff]" in message
    assert "{check}" in message


def test_a_check_placeholder_with_no_check_files_is_refused():
    text = HEAD.replace('check = ["fitness/tests/test_starter.py", "src/"]\n', "")

    message = refused(text)

    assert "[run.ruff]" in message
    assert "{check}" in message


def test_a_check_placeholder_inside_a_larger_element_is_refused():
    text = HEAD.replace('"ruff", "check", "{check}"', '"ruff", "check", "--files={check}"')

    assert "--files={check}" in refused(text)


@pytest.mark.parametrize(
    "package", ["ruff==0.4", "ruff>=0.4", "ruff@1.2", "ruff[extra]", "ruff~=1"]
)
def test_a_package_carrying_a_version_specifier_is_refused(package):
    message = refused(HEAD.replace('packages = ["ruff"]', f'packages = ["{package}"]'))

    assert package in message


def test_a_scoped_npm_package_name_is_a_bare_name():
    text = HEAD.replace('packages = ["ruff"]', 'packages = ["@biomejs/biome"]')

    assert parse(text).invocations[0].packages == ("@biomejs/biome",)


@pytest.mark.parametrize("flag", ["--fix", "--write", "--apply", "--unsafe-fixes", "--fix=all"])
def test_a_command_in_a_rewriting_mode_is_refused(flag):
    text = HEAD.replace('"ruff", "check", "{check}"', f'"ruff", "check", "{flag}", "{{check}}"')

    message = refused(text)

    assert "[run.ruff]" in message
    assert flag.split("=")[0] in message


def test_a_formatter_run_without_its_check_flag_is_refused():
    text = HEAD.replace('"ruff", "format", "--check", "{check}"', '"ruff", "format", "{check}"')

    message = refused(text)

    assert "[run.ruff]" in message
    assert "--check" in message


@pytest.mark.parametrize(
    "reason", ["too short", "TODO: say why later", "will be pending review soon"]
)
def test_a_not_run_reason_that_is_short_or_a_placeholder_is_refused(reason):
    entry = entry_with(reader=f'[ {{ tool = "d2", standing = "not run", reason = "{reason}" }} ]')

    message = refused(HEAD, entry)

    assert "a/b.tmpl" in message
    assert "reason" in message


@pytest.mark.parametrize(
    "reason", ["a reason with {{ braces", "see <the docs> for why", "and so on ... later"]
)
def test_a_not_run_reason_holding_a_placeholder_token_is_refused(reason):
    entry = entry_with(reader=f'[ {{ tool = "d2", standing = "not run", reason = "{reason}" }} ]')

    assert "reason" in refused(HEAD, entry)


def test_a_fill_key_that_is_not_a_bare_name_is_refused():
    text = HEAD.replace("YOUR_ROOT_PACKAGE =", '"{{YOUR_ROOT_PACKAGE}}" =')

    message = refused(text)

    assert "{{YOUR_ROOT_PACKAGE}}" in message
    assert "bare name" in message


def test_a_key_that_does_not_belong_to_the_standing_is_refused():
    entry = entry_with(
        PYTHON_PLACEMENT, '[ { tool = "ruff", standing = "run", reason = "it is run anyway" } ]'
    )

    message = refused(HEAD, entry)

    assert "reason" in message
    assert "ruff" in message


def test_a_pinned_reader_without_its_pin_is_refused():
    entry = entry_with(
        PYTHON_PLACEMENT, '[ { tool = "mypy", standing = "pinned", pin_location = "x.toml" } ]'
    )

    assert "pin_version" in refused(HEAD, entry)


@pytest.mark.parametrize(
    ("text", "key"),
    [
        (HEAD + "extra = 1\n", "extra"),
        (HEAD.replace('installer = "uv"', 'installer = "uv"\nshell = "sh"', 1), "shell"),
        (HEAD.replace("rename = [", 'note = "x"\nrename = ['), "note"),
    ],
)
def test_an_unknown_key_is_refused_naming_it(text, key):
    assert key in refused(text)


def test_an_unknown_installer_is_refused():
    assert "installer" in refused(HEAD.replace('installer = "uv"', 'installer = "pip"', 1))


def test_a_canary_naming_no_invocation_is_refused():
    assert "[canary]" in refused(
        HEAD.replace('invocation = "import-linter"', 'invocation = "nope"')
    )


def test_text_that_is_not_toml_is_refused():
    with pytest.raises(inv.InventoryError, match="not valid TOML"):
        inv.parse_inventory("schema = ")


def test_load_inventory_reads_the_file_at_the_path(tmp_path: Path):
    path = tmp_path / "inventory.toml"
    path.write_text(HEAD + RUN_ENTRY, encoding="utf-8")

    inventory = inv.load_inventory(path)

    assert [e.shipped for e in inventory.entries] == [
        "claude/aac-templates/fitness-starter.py.tmpl"
    ]


def test_load_inventory_names_the_path_it_cannot_read(tmp_path: Path):
    missing = tmp_path / "absent.toml"

    with pytest.raises(inv.InventoryError, match="absent.toml"):
        inv.load_inventory(missing)
