"""The inventory follows what onboarding writes, and cannot fall behind what onboarding ships.

In a scratch copy, a shipped file is added without an entry, or a file an entry names is removed,
or the inventory is changed to disagree with onboarding: the starter contract said to be written
nowhere, said to land at a destination onboarding never writes, or said to have no reader. Praxion's
own tests that read the inventory then fail, naming the file, or the entry with its stack and its
destination. On the tree as it stands they pass.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from tests.acceptance.drivers.gate_liveness import make_copy
from tests.acceptance.drivers.liveness_workflow import run_tests
from tests.acceptance.drivers.shipped_inventory import (
    REPO_ROOT,
    entry_for,
    inventory_entries,
    inventory_tests_of,
    with_entry,
    write_inventory,
)

UNLISTED_FILE = "claude/project-baseline/stand-in-unlisted.toml"
LISTED_FILE = "claude/project-baseline/editorconfig"
STARTER_CONTRACT = "claude/aac-templates/fitness-import-linter.cfg.tmpl"
STARTER_DESTINATION = "fitness/import-linter.cfg"
NOWHERE_DESTINATION = "fitness/stand-in-nowhere.cfg"


def _inventory_tests() -> list[str]:
    tests = inventory_tests_of(REPO_ROOT)
    assert tests, "no test outside the outer loop reads the inventory"
    return tests


def _starter_stacks() -> tuple[str, ...]:
    placement = entry_for(inventory_entries(), STARTER_CONTRACT).placement
    assert placement is not None, f"{STARTER_CONTRACT} is said to be written into no project"
    assert placement.stacks, f"{STARTER_CONTRACT} is written for no stack"
    return placement.stacks


# -- Files added or removed -------------------------------------------------------------------


def test_the_inventory_tests_pass_on_the_tree_as_it_stands(tmp_path):
    tests = _inventory_tests()
    copy = make_copy(tmp_path)

    run = run_tests(copy, tests)

    assert run.exit_code == 0, f"{tests} fail on the unchanged tree:\n{run.output[-3000:]}"


def test_a_shipped_file_added_without_an_entry_fails_naming_the_file(tmp_path):
    tests = _inventory_tests()
    copy = make_copy(tmp_path)
    copy.write(UNLISTED_FILE, "[stand-in]\nshipped = true\n")
    copy.commit("a shipped baseline file with no inventory entry")

    run = run_tests(copy, tests)

    assert run.exit_code != 0, f"{tests} pass with {UNLISTED_FILE} unlisted"
    assert UNLISTED_FILE in run.output, f"the failure does not name it:\n{run.output[-3000:]}"


def test_an_entry_whose_file_is_gone_fails_naming_the_file(tmp_path):
    tests = _inventory_tests()
    copy = make_copy(tmp_path)
    copy.remove(LISTED_FILE)
    copy.commit("a shipped baseline file removed, its entry kept")

    run = run_tests(copy, tests)

    assert run.exit_code != 0, f"{tests} pass with {LISTED_FILE} gone"
    assert LISTED_FILE in run.output, f"the failure does not name it:\n{run.output[-3000:]}"


# -- Entries that disagree with what onboarding writes ---------------------------------------


def _written_nowhere(entries):
    return with_entry(entries, STARTER_CONTRACT, placement=None)


def _landing_nowhere(entries):
    placement = entry_for(entries, STARTER_CONTRACT).placement
    moved = replace(placement, destination=NOWHERE_DESTINATION)
    return with_entry(entries, STARTER_CONTRACT, placement=moved)


def _read_by_nothing(entries):
    return with_entry(entries, STARTER_CONTRACT, readers=())


# Each disagreement, and the destination the failure must name.
DISAGREEMENTS = {
    "said to be written nowhere": (_written_nowhere, STARTER_DESTINATION),
    "said to land where onboarding never writes it": (_landing_nowhere, NOWHERE_DESTINATION),
    "said to have no reader": (_read_by_nothing, STARTER_DESTINATION),
}


@pytest.mark.parametrize("kind", sorted(DISAGREEMENTS))
def test_an_entry_that_disagrees_with_onboarding_fails_naming_entry_stack_and_destination(
    tmp_path, kind
):
    tests = _inventory_tests()
    stacks = _starter_stacks()
    change, destination = DISAGREEMENTS[kind]
    copy = make_copy(tmp_path)
    write_inventory(copy.root, change(inventory_entries(copy.root)))
    copy.commit(f"the starter contract's entry {kind}")

    run = run_tests(copy, tests)

    assert run.exit_code != 0, f"{tests} pass with the starter contract {kind}"
    assert "fitness-import-linter.cfg.tmpl" in run.output, f"no entry named:\n{run.output[-3000:]}"
    assert destination in run.output, f"{destination} not named:\n{run.output[-3000:]}"
    assert any(s in run.output for s in stacks), (
        f"no stack of {stacks} named:\n{run.output[-3000:]}"
    )
