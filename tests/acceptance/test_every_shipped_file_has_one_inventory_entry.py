"""Every file onboarding ships has one inventory entry, and every reader in it has one standing.

The inventory covers each file under the five shipped template and baseline directories. An entry
says whether onboarding places its file and, when it does, the sub-step and the destination. Each
tool that reads the placed file is a reader with exactly one standing: pinned (naming the file the
pin is written in, which holds that version), run by the shipped-template check, or not run with a
stated reason. The readers the check must run, and the readers Praxion pins, carry those standings.
"""

from __future__ import annotations

import re
from collections import Counter

import pytest

from tests.acceptance.drivers.shipped_inventory import (
    REPO_ROOT,
    SHIPPED_DIRS,
    STANDINGS,
    entry_for,
    inventory_entries,
    run_pairs,
    shipped_files,
)

PLACEHOLDER_REASON = re.compile(
    r"\b(?:todo|tbd|fixme|pending|placeholder|n/a|none|unknown)\b|\{\{|<[^>]*>|\.\.\.", re.I
)
VERSION = re.compile(r"\d+(?:\.\d+)+|[0-9a-f]{40}")
PINNED_TOOLS = ("likec4", "d2")
FULL_COMMIT_USE = re.compile(r"(?m)^\s*-?\s*uses:\s*\S+@[0-9a-f]{40}\b")
STARTER_CONTRACT = "claude/aac-templates/fitness-import-linter.cfg.tmpl"
PRE_COMMIT_CONFIG = "claude/project-baseline/pre-commit-config.yaml"


def _readers():
    return [(e, r) for e in inventory_entries() for r in e.readers]


# -- One entry per shipped file -------------------------------------------------------------


def test_every_file_under_the_shipped_directories_has_exactly_one_entry():
    counts = Counter(e.shipped for e in inventory_entries())

    unlisted = [f for f in shipped_files() if counts[f] == 0]
    repeated = sorted(f for f, n in counts.items() if n > 1)

    assert shipped_files(), f"no shipped file found under {SHIPPED_DIRS}"
    assert unlisted == [], f"shipped files with no inventory entry: {unlisted}"
    assert repeated == [], f"shipped files listed more than once: {repeated}"


def test_every_entry_names_a_file_that_is_shipped():
    shipped = set(shipped_files())

    strays = [e.shipped for e in inventory_entries() if e.shipped not in shipped]

    assert strays == [], f"entries naming no file under the shipped directories: {strays}"


def test_a_placed_file_names_its_onboarding_substep_and_where_it_lands():
    incomplete = [
        e.shipped
        for e in inventory_entries()
        if e.placement is not None
        and not (e.placement.substep.strip() and e.placement.destination.strip())
    ]

    assert incomplete == [], f"placed files without a sub-step or a destination: {incomplete}"


def test_the_starter_contract_is_rendered_by_the_fitness_scaffold_into_the_fitness_directory():
    placement = entry_for(inventory_entries(), STARTER_CONTRACT).placement

    assert placement is not None, f"{STARTER_CONTRACT} is not placed by onboarding"
    assert (placement.action, placement.substep, placement.destination) == (
        "renders",
        "8b.2",
        "fitness/import-linter.cfg",
    )


# -- One standing per reader ----------------------------------------------------------------


def test_every_reader_has_one_of_the_three_standings():
    odd = [(e.shipped, r.tool, r.standing) for e, r in _readers() if r.standing not in STANDINGS]

    assert _readers(), "the inventory lists no reader at all"
    assert odd == [], f"readers whose standing is not one of {STANDINGS}: {odd}"


def test_a_pinned_reader_names_a_file_that_holds_its_pinned_version():
    unbacked = [
        (e.shipped, r.tool, r.pin_location, r.pin_version)
        for e, r in _readers()
        if r.standing == "pinned"
        and not (
            r.pin_location
            and r.pin_version
            and VERSION.search(r.pin_version)
            and (REPO_ROOT / r.pin_location).is_file()
            and r.pin_version in (REPO_ROOT / r.pin_location).read_text(encoding="utf-8")
        )
    ]

    assert unbacked == [], f"pinned readers whose pin is not where they say: {unbacked}"


def test_a_reader_not_run_states_a_reason_that_is_not_a_placeholder():
    unexplained = [
        (e.shipped, r.tool, r.reason)
        for e, r in _readers()
        if r.standing == "not run"
        and (not r.reason or len(r.reason.split()) < 3 or PLACEHOLDER_REASON.search(r.reason))
    ]

    assert unexplained == [], f"readers not run without a real reason: {unexplained}"


# -- The readers the check must run, and the readers Praxion pins ---------------------------

MUST_RUN = [
    ("fitness/import-linter.cfg", "import-linter"),
    ("pyproject.toml", "ruff"),
    ("pyproject.toml", "mypy"),
    ("pyproject.toml", "pytest"),
    ("biome.json", "biome"),
    ("eslint.config.mjs", "eslint"),
    ("tsconfig.json", "typescript"),
    (".prettierrc.json", "prettier"),
    (".pre-commit-config.yaml", "pre-commit"),
    ("rustfmt.toml", "rustfmt"),
    ("Cargo.toml", "clippy"),
]


@pytest.mark.parametrize(("destination", "tool"), MUST_RUN)
def test_the_inventory_marks_the_reader_run(destination, tool):
    assert (destination, tool) in run_pairs(inventory_entries()), (
        f"{tool} reading {destination} is not marked run"
    )


def test_pytest_running_the_rendered_fitness_tests_is_marked_run():
    fitness_tests = [
        dest
        for dest, tool in run_pairs(inventory_entries())
        if tool == "pytest" and dest.startswith("fitness/")
    ]

    assert fitness_tests, "no rendered fitness test is marked run by pytest"


@pytest.mark.parametrize("tool", PINNED_TOOLS)
def test_every_reader_named_for_a_pinned_tool_is_pinned(tool):
    unpinned = [
        (e.shipped, r.standing) for e, r in _readers() if r.tool == tool and r.standing != "pinned"
    ]

    assert unpinned == [], f"{tool} readers that are not pinned: {unpinned}"


def test_the_likec4_templates_are_read_by_a_pinned_likec4():
    pinned = [e.shipped for e, r in _readers() if r.tool == "likec4" and r.standing == "pinned"]

    assert pinned, "no shipped file is read by a pinned likec4"


def test_every_shipped_workflow_using_actions_pinned_by_commit_has_a_pinned_reader():
    entries = inventory_entries()
    workflows = [
        f
        for f in shipped_files()
        if FULL_COMMIT_USE.search((REPO_ROOT / f).read_text(errors="replace"))
    ]

    without_pin = [
        f
        for f in workflows
        if not any(r.standing == "pinned" for r in entry_for(entries, f).readers)
    ]

    assert workflows, "no shipped workflow uses an action pinned by full commit"
    assert without_pin == [], f"shipped workflows with no pinned reader: {without_pin}"


def test_the_pre_commit_config_lists_pre_commit_itself_apart_from_its_pinned_hook_revisions():
    readers = entry_for(inventory_entries(), PRE_COMMIT_CONFIG).readers

    pinned = [r for r in readers if r.standing == "pinned"]
    itself = [r for r in readers if r.tool == "pre-commit" and r.standing != "pinned"]

    assert pinned, f"{PRE_COMMIT_CONFIG} has no pinned reader for its hook revisions"
    assert itself, f"{PRE_COMMIT_CONFIG} does not list pre-commit itself as an unpinned reader"


# These shipped files' readers are run, and none of them is marked not run to reach a green run.
RUN_NEVER_SKIPPED = [
    ("skills/typescript-development/assets/tsconfig.json", "typescript"),
    ("skills/typescript-development/assets/prettierrc.json", "prettier"),
    (PRE_COMMIT_CONFIG, "pre-commit"),
    ("skills/rust-development/assets/rustfmt.toml", "rustfmt"),
    ("skills/rust-development/assets/cargo-lints.toml", "clippy"),
]


@pytest.mark.parametrize(("shipped", "tool"), RUN_NEVER_SKIPPED)
def test_a_required_reader_of_the_shipped_file_is_run_and_never_marked_not_run(shipped, tool):
    standings = [
        r.standing for r in entry_for(inventory_entries(), shipped).readers if r.tool == tool
    ]

    assert "run" in standings, f"{tool} reading {shipped} is not marked run: {standings}"
    assert "not run" not in standings, f"{tool} reading {shipped} is also marked not run"
