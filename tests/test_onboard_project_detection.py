"""What `praxion-project` calls a repository: managed only when its record carries a stamp.

A project set up in sidecar placement keeps its Praxion blocks in the untracked `CLAUDE.local.md`
and never writes the team's `CLAUDE.md`. Reading the blocks as the sign of a managed project
would take such a project, or any repository that happens to hold an `## Agent Pipeline` heading,
for one Praxion already set up, and a first setup would be skipped. The stamp in `.ai-state/` is
the only sign, so these tests build repositories under `tmp_path` and read what `plan --json`
reports as the project's kind.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.consumer_layout import contract as c
from tests.support.project_runs import isolated_machine, run  # noqa: F401

AGENT_PIPELINE_BLOCK = (
    "## Agent Pipeline\n\nThis project follows Praxion's tier-driven agent pipeline.\n"
)


def planned_project(repo: Path) -> dict:
    status, out, _ = run(repo, "plan", "--json")
    assert status in (0, 1), out
    return json.loads(out)["project"]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return c.bare_repo(tmp_path / "project")


def test_a_plain_repository_is_unmanaged(repo: Path) -> None:
    assert planned_project(repo)["kind"] == "unmanaged"


def test_a_repository_holding_the_blocks_but_no_stamp_is_unmanaged(repo: Path) -> None:
    (repo / "CLAUDE.local.md").write_text(AGENT_PIPELINE_BLOCK, encoding="utf-8")

    assert planned_project(repo)["kind"] == "unmanaged"


def test_a_repository_the_tool_set_up_is_managed(repo: Path) -> None:
    status, _, _ = run(repo, "apply")
    assert status == 0

    assert planned_project(repo)["kind"] == "managed"
