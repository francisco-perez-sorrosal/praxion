"""Tests of `shipped_inventory.toml` as it stands in the tree: what its head says is true of the
files it points at. The rules the parser holds any inventory to are in `test__shipped_inventory.py`;
the entries are held to onboarding by the outer-loop tests."""

from __future__ import annotations

from pathlib import Path

import _contract_aac as aac
import _shipped_inventory as inv
import pytest
from _contract_quality import Stack, detect_stacks
from _template_doc import installed_text

SCRIPTS = Path(__file__).resolve().parent
INVENTORY_FILE = SCRIPTS / "shipped_inventory.toml"
PLUGIN_ROOT = next(
    parent for parent in Path(__file__).resolve().parents if (parent / aac.AAC_TEMPLATES).is_dir()
)
ENTRY_HEADER = "[[entry]]"
RUN_TOOLS = {
    "import-linter",
    "pytest",
    "ruff",
    "biome",
    "typescript",
    "eslint",
    "prettier",
    "rustfmt",
}
PYTHON_STAND_IN_MODULES = {
    "src/stand_in/__init__.py",
    "src/stand_in/api.py",
    "src/stand_in/persistence.py",
}
STARTER_CONTRACT = "fitness/import-linter.cfg"

INVENTORY = inv.load_inventory(INVENTORY_FILE)
STATED = [i for i in INVENTORY.invocations if i.stated_in is not None]
STAND_INS = {stand_in.stack: stand_in for stand_in in INVENTORY.stand_ins}


def installed_starter_contract() -> str:
    """The text onboarding writes at the starter contract's destination."""
    templates = {path: template for _, path, template in aac.FITNESS_FILES}
    template = PLUGIN_ROOT / aac.AAC_TEMPLATES / templates[STARTER_CONTRACT]
    return installed_text(template.read_text(encoding="utf-8"))


def test_the_head_holds_no_entry():
    lines = INVENTORY_FILE.read_text(encoding="utf-8").splitlines()

    assert ENTRY_HEADER not in (line.strip() for line in lines)
    assert INVENTORY.entries == ()


def test_the_head_invokes_each_run_tool_once():
    assert {i.tool for i in INVENTORY.invocations} == RUN_TOOLS
    assert len(INVENTORY.invocations) == len(RUN_TOOLS)


@pytest.mark.parametrize("stack", sorted(stack.value for stack in Stack))
def test_every_stack_the_contract_detects_has_a_stand_in_project(stack):
    assert stack in STAND_INS


def test_no_stand_in_belongs_to_a_stack_the_contract_does_not_detect():
    assert set(STAND_INS) == {stack.value for stack in Stack}


@pytest.mark.parametrize("stack", sorted(STAND_INS))
def test_a_stand_in_shows_onboarding_its_own_stack_and_no_other(stack, tmp_path: Path):
    for path, text in STAND_INS[stack].files:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")

    assert detect_stacks(tmp_path) == {Stack(stack)}


def test_the_python_stand_in_holds_the_package_the_starter_contract_names_and_no_test_package():
    paths = {path for path, _ in STAND_INS["python"].files}

    assert PYTHON_STAND_IN_MODULES <= paths
    assert "tests/__init__.py" not in paths


@pytest.mark.parametrize("invocation", INVENTORY.invocations, ids=lambda i: i.tool)
def test_every_invocation_runs_in_a_stack_that_has_a_stand_in(invocation):
    assert invocation.stack in STAND_INS


@pytest.mark.parametrize("invocation", STATED, ids=lambda i: i.tool)
def test_a_stated_command_is_in_the_shipped_file_that_states_it(invocation):
    text = (PLUGIN_ROOT / invocation.stated_in).read_text(encoding="utf-8")

    missing = [" ".join(argv) for argv in invocation.commands if " ".join(argv) not in text]

    assert missing == [], f"{invocation.stated_in} does not hold {missing}"


def test_a_fill_key_sits_on_a_replace_line_of_the_text_it_fills():
    ((_, names),) = STAND_INS["python"].fill
    lines = installed_starter_contract().splitlines()
    replace_text = "\n".join(line for line in lines if "Replace" in line)

    unplaced = [name for name, _ in names if "{{" + name + "}}" not in replace_text]

    assert unplaced == []


def test_the_python_fill_names_the_package_the_stand_in_holds():
    ((destination, names),) = STAND_INS["python"].fill

    assert destination == STARTER_CONTRACT
    assert dict(names) == {"YOUR_ROOT_PACKAGE": "stand_in"}


def test_the_canary_renames_an_option_the_shipped_starter_contract_sets():
    old, _ = INVENTORY.canary.rename

    options = [line.partition("=")[0].strip() for line in installed_starter_contract().splitlines()]

    assert INVENTORY.canary.destination == STARTER_CONTRACT
    assert old in options
