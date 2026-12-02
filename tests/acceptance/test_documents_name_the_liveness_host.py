"""Every document that says where the liveness checks run names their own workflow.

The scripts catalog (`scripts/README.md`, and the files its coverage record names once
statements move out of it), the developer architecture guide, the design target and the root project
file (its marker list and the step loop's bound comment) name the liveness workflow. None of them
still places the checks in the scheduled test-health workflow, or the audit's traced run inside a
20-minute step limit, and neither does the scripts directory guide that once held the catalog.
"""

from __future__ import annotations

import re
import tomllib

import pytest

from tests.acceptance.drivers.liveness_workflow import (
    GATE_COMMAND,
    REPO_ROOT,
    SCHEDULED_NAME,
    liveness_workflow,
)
from tests.acceptance.drivers.scripts_catalogue import catalogue_text

SCRIPTS_CATALOGUE = "scripts/README.md"
SCRIPTS_GUIDE = "scripts/CLAUDE.md"
DOCUMENTS = (SCRIPTS_CATALOGUE, "docs/architecture.md", ".ai-state/DESIGN.md", "pyproject.toml")
# A forbidden statement is looked for in the guide the catalog left as well as where it went.
FORBIDDING_DOCUMENTS = (SCRIPTS_GUIDE, *DOCUMENTS)
TWENTY_MINUTES = re.compile(r"\b20[- ]minute", re.IGNORECASE)
LIVENESS_WORDS = re.compile(r"liveness|traced|selection audit|check_gates_bite", re.IGNORECASE)
LIVENESS_SUBJECT = r"(?i)liveness|traced|selection audit|check_gates_bite"


def _read(relpath: str) -> str:
    if relpath == SCRIPTS_CATALOGUE:
        return catalogue_text(LIVENESS_SUBJECT)
    return (REPO_ROOT / relpath).read_text(encoding="utf-8")


def _names(text: str) -> bool:
    workflow = liveness_workflow()
    return workflow.basename in text or (bool(workflow.name) and workflow.name in text)


def _step_loop_comment() -> str:
    lines = _read("pyproject.toml").splitlines()
    table = lines.index("[tool.praxion.step-loop]")
    above = []
    for line in reversed(lines[:table]):
        if not line.startswith("#"):
            break
        above.insert(0, line)
    return "\n".join(above)


@pytest.mark.parametrize("relpath", DOCUMENTS)
def test_the_document_names_the_liveness_workflow(relpath):
    assert _names(_read(relpath)), f"{relpath} does not name the liveness workflow"


def test_the_liveness_marker_description_names_the_liveness_workflow():
    project = tomllib.loads(_read("pyproject.toml"))
    markers = project["tool"]["pytest"]["ini_options"]["markers"]

    (description,) = [m for m in markers if m.startswith("liveness:")]

    assert _names(description), f"the liveness marker does not name its workflow: {description}"


def test_the_step_loop_bound_comment_places_no_traced_run_in_a_twenty_minute_step():
    comment = _step_loop_comment()

    assert not TWENTY_MINUTES.search(comment), f"the bound comment still says: {comment}"


@pytest.mark.parametrize("relpath", FORBIDDING_DOCUMENTS)
def test_no_document_places_the_liveness_checks_in_a_twenty_minute_step(relpath):
    stale = [
        line
        for line in _read(relpath).splitlines()
        if TWENTY_MINUTES.search(line) and LIVENESS_WORDS.search(line)
    ]

    assert stale == [], f"{relpath} still says: {stale}"


@pytest.mark.parametrize("relpath", FORBIDDING_DOCUMENTS)
def test_no_document_places_the_liveness_checks_in_the_scheduled_health_workflow(relpath):
    stale = [
        line
        for line in _read(relpath).splitlines()
        if SCHEDULED_NAME in line
        and (GATE_COMMAND in line or "liveness" in line.lower())
        and not _names(line)
    ]

    assert stale == [], f"{relpath} still places the liveness checks in {SCHEDULED_NAME}: {stale}"
