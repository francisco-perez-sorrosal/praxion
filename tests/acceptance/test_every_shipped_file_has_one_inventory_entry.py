"""Every file onboarding ships has one inventory entry, and every reader in it has one standing.

The inventory covers each file under the five shipped template and baseline directories. An entry
says whether onboarding writes its file and, when it does, the capability, the stacks and the
destination. Each tool that reads the written file is a reader with exactly one standing: pinned (naming the file the
pin is written in, which holds that version), run by the shipped-template check, or not run with a
stated reason (a reader of a file onboarding does not write is not run for that reason). The
readers the check must run, and the readers Praxion pins, carry those standings.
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
NOT_WRITTEN = re.compile(
    r"onboarding does not write|not written by onboarding|onboarding writes no", re.I
)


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


def test_a_written_file_names_its_capability_stacks_and_destination():
    incomplete = [
        e.shipped
        for e in inventory_entries()
        if e.placement is not None
        and not (
            e.placement.capability.strip()
            and e.placement.stacks
            and e.placement.destination.strip()
        )
    ]

    assert incomplete == [], (
        f"written files without a capability, stacks or destination: {incomplete}"
    )


def test_the_starter_contract_is_written_into_the_fitness_directory():
    placement = entry_for(inventory_entries(), STARTER_CONTRACT).placement

    assert placement is not None, f"{STARTER_CONTRACT} is said to be written into no project"
    assert placement.destination == "fitness/import-linter.cfg", placement


def test_the_shipped_pre_commit_config_is_written_into_no_project():
    entry = entry_for(inventory_entries(), PRE_COMMIT_CONFIG)

    assert entry.placement is None, f"{PRE_COMMIT_CONFIG} is said to be written: {entry.placement}"


def test_every_reader_of_a_file_onboarding_does_not_write_is_not_run_for_that_reason():
    misstated = [
        (e.shipped, r.tool, r.standing, r.reason)
        for e in inventory_entries()
        if e.placement is None
        for r in e.readers
        if r.standing != "not run" or not NOT_WRITTEN.search(r.reason or "")
    ]

    assert misstated == [], (
        f"readers of unwritten files not marked not run for that reason: {misstated}"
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

# (destination, tool); a destination ending in "/" stands for any file written under it.
MUST_RUN = [
    ("fitness/import-linter.cfg", "import-linter"),
    ("fitness/tests/", "pytest"),
    ("fitness/tests/", "ruff"),
    ("biome.json", "biome"),
    ("tsconfig.json", "typescript"),
    ("eslint.config.mjs", "eslint"),
    (".prettierrc.json", "prettier"),
    ("rustfmt.toml", "rustfmt"),
]


def _at(destination: str, wanted: str) -> bool:
    return destination.startswith(wanted) if wanted.endswith("/") else destination == wanted


@pytest.mark.parametrize(("destination", "tool"), MUST_RUN)
def test_the_inventory_marks_the_reader_run(destination, tool):
    marked = [d for d, t in run_pairs(inventory_entries()) if t == tool and _at(d, destination)]

    assert marked, f"{tool} reading {destination} is not marked run"


@pytest.mark.parametrize(("destination", "tool"), MUST_RUN)
def test_a_required_reader_is_never_marked_not_run(destination, tool):
    skipped = [
        e.shipped
        for e in inventory_entries()
        if e.placement is not None and _at(e.placement.destination, destination)
        for r in e.readers
        if r.tool == tool and r.standing == "not run"
    ]

    assert skipped == [], f"{tool} reading {destination} is marked not run in {skipped}"


@pytest.mark.parametrize("tool", PINNED_TOOLS)
def test_every_reader_named_for_a_pinned_tool_is_pinned(tool):
    unpinned = [
        (e.shipped, r.standing) for e, r in _readers() if r.tool == tool and r.standing != "pinned"
    ]

    assert unpinned == [], f"{tool} readers that are not pinned: {unpinned}"


def test_the_likec4_templates_are_read_by_a_pinned_likec4():
    pinned = [e.shipped for e, r in _readers() if r.tool == "likec4" and r.standing == "pinned"]

    assert pinned, "no shipped file is read by a pinned likec4"


def test_every_written_workflow_using_actions_pinned_by_commit_has_a_pinned_reader():
    entries = inventory_entries()
    workflows = [
        f
        for f in shipped_files()
        if FULL_COMMIT_USE.search((REPO_ROOT / f).read_text(errors="replace"))
    ]

    without_pin = [
        f
        for f in workflows
        if entry_for(entries, f).placement is not None
        and not any(r.standing == "pinned" for r in entry_for(entries, f).readers)
    ]

    assert workflows, "no shipped workflow uses an action pinned by full commit"
    assert without_pin == [], f"shipped workflows with no pinned reader: {without_pin}"
