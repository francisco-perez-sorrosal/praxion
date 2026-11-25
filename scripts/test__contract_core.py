"""Unit tests for `_contract_core.py` -- the core rows of the project contract.

The templates are read from this checkout, so the rows are judged against the very bytes Praxion
ships. `contract_problems` is the contract's self-test: the later capability modules' rows are
held to the same three rules, and a canary below proves each rule bites.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import _contract_core as core
import _project_surface as surface
import pytest
from _contract_version import CONTRACT_VERSION

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "claude" / "project-contract" / "templates").is_dir()
)

# Every file the onboarding skill's core phases write into a project today.
CORE_FILES = {
    ".gitignore",
    ".gitattributes",
    ".claude/settings.json",
    ".ai-state/decisions/DECISIONS_INDEX.md",
    ".ai-state/TECH_DEBT_LEDGER.md",
    ".ai-state/calibration_log.md",
    ".ai-state/CONSULT_LEDGER.md",
    ".ai-state/CONSULT_COSTS.md",
    ".ai-state/CONSULT_PRIORS.md",
    ".ai-state/praxion_feedback/PENDING.md",
    ".ai-state/principles.yaml",
    ".ai-state/metrics_reports/index.html",
}


def contract_problems(surfaces: tuple[Any, ...], plugin_root: Path) -> list[str]:
    """The contract self-test: a duplicate id, a path outside the repository, a missing template."""
    problems = [
        f"duplicate id {surface_id}"
        for surface_id, count in Counter(spec.id for spec in surfaces).items()
        if count > 1
    ]
    for spec in surfaces:
        path = getattr(spec.policy, "path", None)
        if path is not None and not surface._is_relative_inside(path):
            problems.append(f"{spec.id}: path {path!r} is not relative to the repository")
        template = getattr(spec.policy, "template", None)
        if template is not None and not (plugin_root / template).is_file():
            problems.append(f"{spec.id}: missing template {template}")
    return problems


@pytest.fixture(scope="module")
def rows() -> dict[str, Any]:
    return {spec.id: spec for spec in core.core_surfaces(PLUGIN_ROOT)}


def test_every_core_file_praxion_writes_today_is_a_row(rows: dict[str, Any]) -> None:
    assert {spec.policy.path for spec in rows.values()} == CORE_FILES


def test_the_core_rows_pass_the_contract_self_test() -> None:
    assert contract_problems(core.core_surfaces(PLUGIN_ROOT), PLUGIN_ROOT) == []


def test_the_self_test_names_a_duplicate_id_and_a_missing_template(rows: dict[str, Any]) -> None:
    twice = (rows["decisions-index"], rows["decisions-index"])
    gone = surface.SurfaceSpec(
        id="gone",
        scope=surface.Scope.COMMITTED,
        klass=surface.Klass.RECORD,
        policy=surface.Seed(".ai-state/x.md", "claude/project-contract/templates/none.tmpl"),
        since="0.8.0",
        changed_in="0.8.0",
    )

    assert contract_problems(twice, PLUGIN_ROOT) == ["duplicate id decisions-index"]
    assert contract_problems((gone,), PLUGIN_ROOT) == [
        "gone: missing template claude/project-contract/templates/none.tmpl"
    ]


@pytest.mark.parametrize("path", ["/etc/passwd", "../outside.md"])
def test_a_row_cannot_be_built_on_a_path_outside_the_repository(path: str) -> None:
    with pytest.raises(ValueError, match="path"):
        surface.Seed(path, "claude/project-contract/templates/record/x.tmpl")


def test_the_record_skeletons_are_seeds_and_the_ledgers_keep_a_header_region(
    rows: dict[str, Any],
) -> None:
    seeds = {"decisions-index", "calibration-log", "praxion-feedback", "principles", "metrics-stub"}
    ledgers = {"tech-debt-ledger", "consult-ledger", "consult-costs", "consult-priors"}

    assert {i for i in seeds if isinstance(rows[i].policy, surface.Seed)} == seeds
    assert {i for i in ledgers if isinstance(rows[i].policy, surface.ManagedHeader)} == ledgers
    # Rows a project appends under a header are never an edit: a seed is judged by presence alone.
    assert surface.legal_states(rows["decisions-index"].policy) == {surface.Absent, surface.Ok}


@pytest.mark.parametrize("surface_id", ["tech-debt-ledger", "consult-ledger", "consult-costs"])
def test_a_ledger_region_is_the_templates_own_table_header(
    rows: dict[str, Any], surface_id: str
) -> None:
    policy = rows[surface_id].policy
    template_lines = (PLUGIN_ROOT / policy.template).read_text(encoding="utf-8").splitlines()

    assert policy.region.startswith("| ")
    assert policy.region in template_lines


def test_a_consult_priors_file_without_the_blind_classification_header_is_a_stale_target(
    rows: dict[str, Any],
) -> None:
    policy = rows["consult-priors"].policy
    template = (PLUGIN_ROOT / policy.template).read_text(encoding="utf-8")

    assert policy.region == core.BLIND_CLASSIFICATION_MARKER
    assert policy.region in template
    assert rows["consult-priors"].changed_in == CONTRACT_VERSION


def test_the_ignore_block_ships_every_template_line_and_covers_a_rotation_archive(
    rows: dict[str, Any],
) -> None:
    policy = rows["gitignore"].policy
    template = (PLUGIN_ROOT / core.GITIGNORE_TEMPLATE).read_text(encoding="utf-8").splitlines()

    assert policy.block_id == "AI assistants"
    assert list(policy.lines) == template[1:]
    assert ".ai-state/observations.jsonl.*" in policy.lines
    assert policy.retired == ()
    # The tracked ignore file is untouched under sidecar placement.
    assert rows["gitignore"].placements == frozenset({surface.Placement.IN_REPO})
    assert rows["gitattributes"].placements == surface.EVERY_PLACEMENT


def test_the_attributes_row_keeps_the_rollup_mapping_and_retires_the_dead_drivers(
    rows: dict[str, Any],
) -> None:
    policy = rows["gitattributes"].policy

    assert policy.lines == (".ai-state/observations_summary.jsonl merge=observations-jsonl",)
    assert ".ai-state/memory.json merge=memory-json" in policy.retired
    assert ".ai-state/observations.jsonl merge=observations-jsonl" in policy.retired
    assert not set(policy.lines) & set(policy.retired)


def test_the_settings_row_requires_edit_and_retires_the_inert_write_entry(
    rows: dict[str, Any],
) -> None:
    spec = rows["settings"]

    assert spec.policy.pointer == "/permissions/allow"
    assert spec.policy.entries == ("Edit(.ai-work/**)",)
    assert spec.policy.retired == ("Write(.ai-work/**)",)
    assert spec.changed_in == CONTRACT_VERSION
    assert surface.Modified not in surface.legal_states(spec.policy)


def test_a_block_template_without_a_heading_comment_is_refused() -> None:
    with pytest.raises(ValueError, match="heading"):
        core._commented_block("tmp/\n")
