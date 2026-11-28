"""The `.ai-state/` skeletons a project is given must pass the ledger checker.

A skeleton whose table header differs from the schema `scripts/check_state_ledgers.py` registers
is a ledger whose every future row is unparseable (`table-missing`), and nothing inside Praxion
shows it: Praxion's own ledgers were written by hand, not from these skeletons. So the contract's
record rows are written into a scratch repository by the production writer, and the real checker
is run over what it wrote.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

sys.path.insert(0, str(c.REPO_ROOT / "scripts"))
import check_state_ledgers  # noqa: E402


@pytest.fixture
def onboarded_state(tmp_path: Path) -> Path:
    tree = c.bare_repo(tmp_path / "project")
    state_rows = tuple(
        spec
        for spec in c.committed_rows(c.CORE_ANSWERS)
        if c.path_of(spec).startswith(c.STATE_DIRECTORY)
    )
    c.apply_rows(state_rows, tree)
    return tree


def _registered_paths() -> set[str]:
    return {spec.path for spec in check_state_ledgers.LEDGERS}


def test_setup_writes_a_skeleton_for_the_registered_ledgers_it_creates(onboarded_state):
    written = {
        path.relative_to(onboarded_state).as_posix()
        for path in (onboarded_state / c.STATE_DIRECTORY).rglob("*.md")
    }

    created_ledgers = written & _registered_paths()

    assert ".ai-state/calibration_log.md" in created_ledgers
    assert ".ai-state/TECH_DEBT_LEDGER.md" in created_ledgers


def test_every_skeleton_passes_the_ledger_checker(onboarded_state):
    findings = check_state_ledgers.run_checks(onboarded_state)

    blocking = [
        f"{finding.kind} {finding.path}: {finding.message}"
        for finding in findings
        if finding.blocking
    ]
    assert not blocking, blocking
