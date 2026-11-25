"""Tests for how install_git_hooks.py treats a commit gate an earlier release's onboarding left:
an untouched copy is Praxion's own and is replaced in place; one the team edited is chained like
any other hook. The past digests come from the plugin's contract history, as the upgrade plan
reads them; the plugin here is a tmp_path tree holding only that history."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import install_git_hooks as hooks  # noqa: E402
from _project_renders import HISTORY_TEMPLATE  # noqa: E402

PAST_GATE = "#!/usr/bin/env bash\n# an earlier release's commit gate\nexit 0\n"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return root


@pytest.fixture
def plugin_root(tmp_path: Path) -> Path:
    """A plugin whose history records `PAST_GATE` as the pre-commit hook one release installed."""
    root = tmp_path / "plugin"
    history = root / HISTORY_TEMPLATE
    history.parent.mkdir(parents=True)
    digest = hashlib.sha256(PAST_GATE.encode()).hexdigest()
    history.write_text(json.dumps({"surfaces": {}, "hooks": {"pre-commit": {"0.68.0": digest}}}))
    return root


def _occupy_commit_gate(repo: Path, text: str) -> Path:
    slot = repo / ".git" / "hooks" / "pre-commit"
    slot.parent.mkdir(parents=True, exist_ok=True)
    slot.write_text(text)
    slot.chmod(0o755)
    return slot


@pytest.mark.parametrize(
    ("text", "state"),
    [(PAST_GATE, hooks.PraxionSymlink), ("#!/bin/sh\necho ours\n", hooks.ForeignOccupied)],
    ids=["a-past-releases-gate", "the-teams-hook"],
)
def test_a_slot_is_praxions_own_exactly_when_it_matches_a_past_gate(repo, text, state):
    slot = _occupy_commit_gate(repo, text)
    past = frozenset({hashlib.sha256(PAST_GATE.encode()).hexdigest()})

    assert isinstance(hooks.classify_hook_slot(slot.parent, "pre-commit", past), state)


def test_an_untouched_past_gate_is_replaced_in_place_and_not_chained(repo, plugin_root):
    slot = _occupy_commit_gate(repo, PAST_GATE)

    result = hooks.install_or_heal(repo, "install", plugin_root, hooks.NO_CAPABILITY_BLOCKS)

    assert not result.refused, result.reason
    assert not (slot.parent / "pre-commit.pre-praxion").exists()
    assert slot.read_text() != PAST_GATE
    assert hooks.PRECOMMIT_MARKER in slot.read_text()


def test_a_past_gate_the_team_edited_is_chained_like_any_other_hook(repo, plugin_root):
    edited = PAST_GATE.replace("exit 0", "echo ours\nexit 0")
    slot = _occupy_commit_gate(repo, edited)

    hooks.install_or_heal(repo, "install", plugin_root, hooks.NO_CAPABILITY_BLOCKS)

    assert (slot.parent / "pre-commit.pre-praxion").read_text() == edited
    assert isinstance(hooks.classify_hook_slot(slot.parent, "pre-commit"), hooks.PraxionWrapperFile)


def test_a_damaged_history_still_installs_and_chains_the_past_gate(repo, plugin_root):
    (plugin_root / HISTORY_TEMPLATE).write_text("{not json")
    slot = _occupy_commit_gate(repo, PAST_GATE)

    result = hooks.install_or_heal(repo, "install", plugin_root, hooks.NO_CAPABILITY_BLOCKS)

    assert not result.refused, result.reason
    assert (slot.parent / "pre-commit.pre-praxion").read_text() == PAST_GATE
    assert any(HISTORY_TEMPLATE in message for message in result.messages), result.messages
