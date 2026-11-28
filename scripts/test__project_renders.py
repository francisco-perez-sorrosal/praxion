"""Unit tests for `_project_renders.py`: what earlier releases wrote reaches each render as its
`past`, read from the contract history the plugin ships.

The plugin tree is this checkout's own, and the history file is read as shipped.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _project_classify import Render
from _project_contract import load_contract
from _project_renders import HISTORY_TEMPLATE, PastDigests, build_renders, read_past_digests

SHIPPED_ROOT = next(
    parent for parent in Path(__file__).resolve().parents if (parent / HISTORY_TEMPLATE).is_file()
)
HISTORY = json.loads((SHIPPED_ROOT / HISTORY_TEMPLATE).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def renders():
    contract = load_contract(SHIPPED_ROOT)
    return build_renders(contract, SHIPPED_ROOT, SHIPPED_ROOT / ".git" / "hooks")


def test_the_commit_gate_render_holds_the_digest_of_every_gate_a_release_installed(renders):
    gate = renders["hook-pre-commit"]

    assert isinstance(gate, Render)
    assert gate.past == frozenset(HISTORY["hooks"]["pre-commit"].values())


def test_a_hook_with_no_history_has_no_past(renders):
    finalize = renders["hook-post-merge"]

    assert isinstance(finalize, Render)
    assert finalize.past == frozenset()


def test_a_record_files_render_holds_the_digest_of_each_template_a_release_seeded(renders):
    log = renders["calibration-log"]

    assert isinstance(log, Render)
    assert log.past == {
        reading["sha256"] for reading in HISTORY["surfaces"]["calibration-log"].values()
    }


def test_a_plugin_with_no_history_has_no_past_digests(tmp_path):
    assert read_past_digests(tmp_path) == PastDigests({}, {})


def test_a_surface_a_release_wrote_no_template_for_has_no_past_digest(tmp_path):
    history = tmp_path / HISTORY_TEMPLATE
    history.parent.mkdir(parents=True)
    history.write_text(
        json.dumps({"surfaces": {"calibration-log": {}}, "hooks": {"pre-commit": {}}})
    )

    assert read_past_digests(tmp_path) == PastDigests(
        {"calibration-log": frozenset()}, {"pre-commit": frozenset()}
    )


@pytest.mark.parametrize(
    "text",
    ["{not json", '{"surfaces": {}}', '{"surfaces": [], "hooks": {}}'],
    ids=["not-json", "no-hooks-key", "surfaces-not-a-mapping"],
)
def test_a_history_that_cannot_be_read_is_refused_naming_the_file(tmp_path, text):
    history = tmp_path / HISTORY_TEMPLATE
    history.parent.mkdir(parents=True)
    history.write_text(text)

    with pytest.raises(ValueError, match="contract history"):
        read_past_digests(tmp_path)
