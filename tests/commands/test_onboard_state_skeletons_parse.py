"""The `.ai-state/` skeletons onboarding writes must pass the ledger checker.

§Phase 2 of `skills/onboard-project/references/phases-core.md` spells out each
file it creates in a managed project. A skeleton whose table header differs
from the schema `scripts/check_state_ledgers.py` registers is a ledger whose
every future row is unparseable (`table-missing`), and nothing inside Praxion
shows it: Praxion's own ledgers were written by hand, not from these skeletons.
So the skeletons are materialized into a scratch project exactly as the phase
text gives them and the real checker is run over it.
"""

from __future__ import annotations

import re
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[2]
PHASES_CORE = REPO_ROOT / "skills" / "onboard-project" / "references" / "phases-core.md"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import check_state_ledgers  # noqa: E402

# A Phase 2 bullet naming a state file, then its indented markdown skeleton.
_SKELETON = re.compile(
    r"^- `(?P<path>\.ai-state/[^`]+\.md)`[^\n]*:\n  ```markdown\n(?P<body>.*?)\n  ```",
    re.MULTILINE | re.DOTALL,
)


def _phase_2_section() -> str:
    text = PHASES_CORE.read_text(encoding="utf-8")
    match = re.search(r"## §Phase 2 .*?(?=\n## §)", text, re.DOTALL)
    assert match, "§Phase 2 section not found in phases-core.md"
    return match.group(0)


def _skeletons() -> dict[str, str]:
    return {
        found["path"]: textwrap.dedent(found["body"]) + "\n"
        for found in _SKELETON.finditer(_phase_2_section())
    }


def _registered_paths() -> set[str]:
    return {spec.path for spec in check_state_ledgers.LEDGERS}


@pytest.fixture
def onboarded_state(tmp_path: Path) -> Path:
    for relative, body in _skeletons().items():
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    return tmp_path


def test_phase_2_spells_out_a_skeleton_for_every_registered_ledger_it_creates():
    created_ledgers = set(_skeletons()) & _registered_paths()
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
