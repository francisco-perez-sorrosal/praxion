"""Unit tests for `_hook_composition.py` -- the pure text of the chaining wrappers.

No git, no filesystem, no subprocess: every input is a parameter.
"""

from __future__ import annotations

from pathlib import Path

import _hook_composition as composition
import pytest

PLUGIN_ROOT = Path("/plugin")
TEMPLATE = (
    "{{HOOK_NAME}}|{{DELEGATE_RAW}}|{{DELEGATE_MODE}}\n{{DELEGATE_EXIT_HANDLING}}{{PRAXION_STEP}}"
)
FINALIZE_HOOKS = ("post-merge", "post-commit", "post-checkout", "post-rewrite")


def _compose(hook_name: str, **overrides: str) -> str:
    arguments = {"hook_name": hook_name, "delegate_raw": ".husky/_", "delegate_mode": "dir"}
    return composition.compose_wrapper(
        TEMPLATE, plugin_root=PLUGIN_ROOT, **{**arguments, **overrides}
    )


def test_every_placeholder_is_filled_for_each_hook_class() -> None:
    for hook_name in ("pre-commit", *FINALIZE_HOOKS):
        assert "{{" not in _compose(hook_name)


def test_the_delegate_and_its_mode_are_written_as_given() -> None:
    body = _compose("pre-commit", delegate_raw="/team/hooks", delegate_mode="file")

    assert body.startswith("pre-commit|/team/hooks|file\n")


def test_pre_commit_exits_with_the_delegates_failing_status() -> None:
    assert 'exit "$_DELEGATE_STATUS"' in _compose("pre-commit")


@pytest.mark.parametrize("hook_name", FINALIZE_HOOKS)
def test_a_finalize_hook_reports_the_delegates_failure_and_continues(hook_name: str) -> None:
    body = _compose(hook_name)

    assert 'exit "$_DELEGATE_STATUS"' not in body
    assert f"praxion-hook-wrapper ({hook_name}): delegate exited" in body


def test_pre_commit_runs_the_shipped_gate_template_of_the_plugin() -> None:
    assert 'bash "/plugin/scripts/assets/praxion-precommit-hook.sh.tmpl"' in _compose("pre-commit")


@pytest.mark.parametrize("hook_name", FINALIZE_HOOKS)
def test_a_finalize_hook_sources_the_dispatcher_in_its_own_process(hook_name: str) -> None:
    body = _compose(hook_name)

    assert '( . "/plugin/scripts/git-finalize-hook.sh" "$@" )' in body
    assert body.endswith("exit 0\n")


@pytest.mark.parametrize("hook_name", ["pre-commit", *FINALIZE_HOOKS])
def test_the_chain_call_marker_appears_in_the_wrapper_it_names(hook_name: str) -> None:
    assert composition.chain_call_marker(hook_name) in _compose(hook_name)


def test_the_chain_call_marker_is_absent_once_the_praxion_step_is_gone() -> None:
    assert composition.chain_call_marker("pre-commit") not in _compose("post-merge")
    assert composition.chain_call_marker("post-merge") not in _compose("pre-commit")
