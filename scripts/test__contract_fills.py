"""Unit tests for `_contract_fills.py`: which rows have a fill, and what a fill does to a template."""

from __future__ import annotations

import subprocess
from pathlib import Path

import _contract_fills as fills
import pytest
from _contract_blocks import row_id
from _contract_ci import PRAXION_HUB
from _contract_quality import Stack
from _contract_tests import Layout, SuiteFacts

SUITE = SuiteFacts(frozenset({Stack.PYTHON}), Layout.MIRRORED, "main", 80)
SIDECAR_TEXT = "lives at `~/.praxion/sidecars/<sidecar-id>`, a sidecar of <sidecar-id>"


def test_a_project_with_no_sidecar_has_no_fill_for_the_sidecar_block():
    made = fills.template_fills(fills.TemplateFacts(SUITE))

    assert fills.SIDECAR_BLOCK not in made


def test_the_sidecar_block_names_the_sidecar_wherever_it_has_a_placeholder():
    made = fills.template_fills(fills.TemplateFacts(SUITE, sidecar_id="github.com--acme--billing"))

    text = made[fills.SIDECAR_BLOCK](SIDECAR_TEXT)

    assert text == (
        "lives at `~/.praxion/sidecars/github.com--acme--billing`, "
        "a sidecar of github.com--acme--billing"
    )


@pytest.mark.parametrize("surface_id", ["tests-workflow", "ci-autofix-caller", row_id("testing")])
def test_the_rows_of_the_test_suite_and_the_ci_callers_keep_their_fills(surface_id):
    made = fills.template_fills(fills.TemplateFacts(SUITE))

    assert surface_id in made


def test_the_ci_callers_are_pinned_to_the_hub():
    made = fills.template_fills(fills.TemplateFacts(SUITE))

    filled = made["ci-autofix-caller"]("uses: {{PRAXION_HUB}}/x@{{HUB_SHA}}\n{{WATCHED_WORKFLOWS}}")

    assert filled.startswith(f"uses: {PRAXION_HUB}/x@")
    assert "{{" not in filled


def test_the_facts_of_a_project_are_read_from_its_files(tmp_path: Path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)

    facts = fills.read_template_facts(
        tmp_path, frozenset({Stack.PYTHON}), new_project=True, sidecar_id="local--abc"
    )

    assert facts.sidecar_id == "local--abc"
    assert facts.suite.stacks == frozenset({Stack.PYTHON})
