"""The inventory cannot fall behind what onboarding ships or what its instructions say.

In a scratch copy, a shipped file is added without an entry, or a file an entry names is removed,
or onboarding's instructions stop naming the starter contract or its destination. Praxion's own
tests that read the inventory then fail, naming the file or the name the instructions lack. On the
tree as it stands they pass.
"""

from __future__ import annotations

import pytest

from tests.acceptance.drivers.gate_liveness import make_copy
from tests.acceptance.drivers.liveness_workflow import run_tests
from tests.acceptance.drivers.shipped_inventory import (
    ONBOARDING_INSTRUCTIONS,
    REPO_ROOT,
    inventory_tests_of,
)

UNLISTED_FILE = "claude/project-baseline/stand-in-unlisted.toml"
LISTED_FILE = "claude/project-baseline/editorconfig"
STARTER_CONTRACT = "fitness-import-linter.cfg.tmpl"
STARTER_DESTINATION = "fitness/import-linter.cfg"


def _inventory_tests() -> list[str]:
    tests = inventory_tests_of(REPO_ROOT)
    assert tests, "no test outside the outer loop reads the inventory"
    return tests


def _without_name_in_instructions(copy, name: str, stand_in: str) -> None:
    pages = sorted(copy.path(ONBOARDING_INSTRUCTIONS).rglob("*.md"))
    changed = 0
    for page in pages:
        text = page.read_text(encoding="utf-8")
        if name in text:
            page.write_text(text.replace(name, stand_in), encoding="utf-8")
            changed += 1
    assert changed, f"onboarding's instructions never named {name}: nothing to take away"
    copy.commit(f"onboarding's instructions stop naming {name}")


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
    assert UNLISTED_FILE in run.output, (
        f"the failure does not name {UNLISTED_FILE}:\n{run.output[-3000:]}"
    )


def test_an_entry_whose_file_is_gone_fails_naming_the_file(tmp_path):
    tests = _inventory_tests()
    copy = make_copy(tmp_path)
    copy.remove(LISTED_FILE)
    copy.commit("a shipped baseline file removed, its entry kept")

    run = run_tests(copy, tests)

    assert run.exit_code != 0, f"{tests} pass with {LISTED_FILE} gone"
    assert LISTED_FILE in run.output, (
        f"the failure does not name {LISTED_FILE}:\n{run.output[-3000:]}"
    )


@pytest.mark.parametrize(
    ("lacking", "stand_in"),
    [
        (STARTER_DESTINATION, "fitness/stand-in-renamed.cfg"),
        (STARTER_CONTRACT, "fitness-stand-in-renamed.cfg.tmpl"),
    ],
)
def test_instructions_that_stop_naming_an_entrys_file_or_destination_fail_naming_both(
    tmp_path, lacking, stand_in
):
    tests = _inventory_tests()
    copy = make_copy(tmp_path)
    _without_name_in_instructions(copy, lacking, stand_in)

    run = run_tests(copy, tests)

    assert run.exit_code != 0, f"{tests} pass with the instructions no longer naming {lacking}"
    assert STARTER_CONTRACT in run.output, (
        f"the failure does not name the entry:\n{run.output[-3000:]}"
    )
    assert lacking in run.output, f"the failure does not name {lacking}:\n{run.output[-3000:]}"
