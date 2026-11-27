"""The three consult ledgers a project is given: empty tables, its own schema, and never overwritten.

The gap these guard against is invisible from inside Praxion: Praxion's own `.ai-state/` already
holds the ledgers, so a consult convened here succeeds while the same consult in a freshly set up
project would be told to append to files that do not exist. The consult mechanism's producer (the
`discipline-consultant` agent and `/consult`) ships with the plugin; these records are its consumer.
The ledger rows are applied by the production writer to a scratch repository under `tmp_path`.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

LEDGER_ROW_IDS = ("consult-ledger", "consult-costs", "consult-priors")
# Table lines per skeleton: a header row plus its separator, per table. The priors file holds two
# tables (sealed priors, challenge classification).
EXPECTED_TABLE_LINES = {"consult-ledger": 2, "consult-costs": 2, "consult-priors": 4}
COLUMN_DEFINITIONS = "## Column Definitions"
DECISION_RECORD_ID = re.compile(r"\bdec-\d{2,}\b")
OBSERVED_ROW = "| 2026-11-01 | an observation the project made |"


def ledger_rows() -> tuple[c.SurfaceSpec, ...]:
    return tuple(c.row(surface_id) for surface_id in LEDGER_ROW_IDS)


def text_of(tree: Path, surface_id: str) -> str:
    return (tree / c.path_of(c.row(surface_id))).read_text(encoding="utf-8")


def table_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip().startswith("|")]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    tree = c.bare_repo(tmp_path / "project")
    c.apply_rows(ledger_rows(), tree)
    return tree


def test_a_core_project_is_selected_all_three_consult_ledgers():
    selected = {spec.id for spec in c.committed_rows(c.CORE_ANSWERS)}

    assert set(LEDGER_ROW_IDS) <= selected


def test_each_ledger_lives_under_the_state_directory():
    assert all(c.path_of(spec).startswith(c.STATE_DIRECTORY) for spec in ledger_rows())


def test_setup_creates_every_ledger(project):
    assert c.missing_skeleton_files(tuple(c.path_of(spec) for spec in ledger_rows()), project) == ()


@pytest.mark.parametrize(("surface_id", "expected"), EXPECTED_TABLE_LINES.items())
def test_a_skeleton_is_header_only_with_no_seeded_data_row(project, surface_id, expected):
    """A fabricated row is indistinguishable from a real observation: these ledgers are read as
    data series, so a seeded example would contaminate every count computed over them."""
    lines = table_lines(text_of(project, surface_id))
    separators = [line for line in lines if set(line.strip()) <= set("|- ")]

    assert (len(lines), len(separators) * 2) == (expected, expected)


@pytest.mark.parametrize("surface_id", LEDGER_ROW_IDS)
def test_each_skeleton_carries_its_own_column_definitions(project, surface_id):
    """The convening instructions cite `<file> § Column Definitions` as the schema, so each file
    is its own anchor; a skeleton without the section leaves that pointer dangling."""
    assert COLUMN_DEFINITIONS in text_of(project, surface_id)


@pytest.mark.parametrize("surface_id", LEDGER_ROW_IDS)
def test_a_skeleton_cites_no_praxion_local_decision_record(project, surface_id):
    """A `dec-NNN` in a scaffolded file dangles the moment it lands in someone else's project."""
    assert not DECISION_RECORD_ID.search(text_of(project, surface_id))


@pytest.mark.parametrize("surface_id", LEDGER_ROW_IDS)
def test_a_ledger_that_already_holds_rows_keeps_every_one_when_setup_runs_again(
    project, surface_id
):
    path = project / c.path_of(c.row(surface_id))
    path.write_text(path.read_text(encoding="utf-8") + f"{OBSERVED_ROW}\n", encoding="utf-8")

    c.apply_rows(ledger_rows(), project)

    assert OBSERVED_ROW in path.read_text(encoding="utf-8").splitlines()


def test_setup_run_again_changes_no_ledger(project):
    assert c.apply_rows(ledger_rows(), project) == ()
