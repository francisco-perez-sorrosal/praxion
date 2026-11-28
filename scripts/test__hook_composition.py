"""Unit tests for `_hook_composition.py` -- the pure text of the hooks Praxion writes.

No git, no filesystem, no subprocess: every input is a parameter.
"""

from __future__ import annotations

import inspect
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


BASE = "#!/usr/bin/env bash\nset -e\necho base\n"
ARCH_BLOCK = "python3 check_arch.py\n"
QUALITY_BLOCK = "python3 check_quality.py\n"


def _gate(base: str = BASE, **blocks: str) -> str:
    return composition.compose("pre-commit", base, blocks).decode("utf-8")


def test_a_gate_without_capabilities_is_the_base_template_alone() -> None:
    assert _gate() == BASE


def test_the_base_template_ends_in_a_newline_before_the_first_block() -> None:
    assert _gate("echo base", arch=ARCH_BLOCK).startswith("echo base\n\n# >>> praxion:arch >>>\n")


def test_each_chosen_capability_is_one_marked_block_after_the_base() -> None:
    gate = _gate(arch=ARCH_BLOCK)

    assert (
        gate == BASE + "\n# >>> praxion:arch >>>\npython3 check_arch.py\n# <<< praxion:arch <<<\n"
    )


def test_every_block_handed_in_is_rendered() -> None:
    gate = _gate(arch=ARCH_BLOCK, quality=QUALITY_BLOCK)

    assert ARCH_BLOCK in gate
    assert QUALITY_BLOCK in gate
    assert gate.count("# >>> praxion:") == gate.count("# <<< praxion:") == 2


def test_the_order_the_blocks_arrive_in_does_not_change_the_bytes() -> None:
    forward = composition.compose(
        "pre-commit", BASE, {"arch": ARCH_BLOCK, "quality": QUALITY_BLOCK}
    )
    backward = composition.compose(
        "pre-commit", BASE, {"quality": QUALITY_BLOCK, "arch": ARCH_BLOCK}
    )

    assert forward == backward


def test_composing_again_from_the_same_answers_is_byte_identical() -> None:
    blocks = {"arch": ARCH_BLOCK, "quality": QUALITY_BLOCK}

    assert composition.compose("pre-commit", BASE, blocks) == composition.compose(
        "pre-commit", BASE, blocks
    )


def test_a_block_missing_its_final_newline_renders_as_one_that_has_it() -> None:
    assert _gate(arch="python3 check_arch.py") == _gate(arch=ARCH_BLOCK)


def test_the_composition_is_bytes() -> None:
    assert isinstance(composition.compose("pre-commit", BASE, {"arch": ARCH_BLOCK}), bytes)


def test_compose_takes_no_option_that_could_leave_a_block_out() -> None:
    assert list(inspect.signature(composition.compose).parameters) == ["slot", "base", "blocks"]


@pytest.mark.parametrize("blank", ["", "\n", "  \n\n"])
def test_a_block_cannot_vanish_by_being_blank(blank: str) -> None:
    with pytest.raises(ValueError, match="^the block of capability .* is blank"):
        _gate(arch=blank)


@pytest.mark.parametrize("name", ["", "Arch", "arch check", "1arch", "arch>"])
def test_a_capability_name_that_cannot_be_marked_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="^capability .* cannot name a marker"):
        composition.compose("pre-commit", BASE, {name: ARCH_BLOCK})


@pytest.mark.parametrize("marker", ["# >>> praxion:quality >>>", "# <<< praxion:arch <<<"])
def test_a_block_that_carries_a_marker_is_refused(marker: str) -> None:
    with pytest.raises(ValueError, match="^the block of capability .* carries a marker line"):
        _gate(arch=f"{marker}\n{ARCH_BLOCK}")


def test_a_base_that_already_carries_blocks_is_refused() -> None:
    composed = _gate(arch=ARCH_BLOCK)

    with pytest.raises(ValueError, match="^the base template already carries a capability marker"):
        _gate(composed, quality=QUALITY_BLOCK)


def test_a_blank_base_is_refused() -> None:
    with pytest.raises(ValueError, match="^the base template is blank"):
        _gate("  \n", arch=ARCH_BLOCK)


@pytest.mark.parametrize("slot", ["post-merge", "pre-push", ""])
def test_only_the_pre_commit_slot_is_composed(slot: str) -> None:
    with pytest.raises(ValueError, match="^only the pre-commit slot is composed"):
        composition.compose(slot, BASE, {"arch": ARCH_BLOCK})


@pytest.mark.parametrize("hook_name", ["pre-commit", *FINALIZE_HOOKS])
def test_a_composed_wrapper_is_recognised_as_one(hook_name: str) -> None:
    template = f"#!/usr/bin/env bash\n{composition.WRAPPER_MARKER}\n{TEMPLATE}"

    assert composition.is_chaining_wrapper(_compose_from(template, hook_name))


@pytest.mark.parametrize(
    "text",
    [
        "",
        "#!/bin/sh\nnpx lint-staged\n",
        "#!/bin/sh\n" + "\n" * composition.MARKER_SCAN_LINES + f"{composition.WRAPPER_MARKER}\n",
    ],
    ids=["empty", "a-users-hook", "marker-past-the-head"],
)
def test_text_without_the_marker_in_its_head_is_not_a_wrapper(text: str) -> None:
    assert not composition.is_chaining_wrapper(text)


def _compose_from(template: str, hook_name: str) -> str:
    return composition.compose_wrapper(
        template,
        hook_name=hook_name,
        delegate_raw=".husky/_",
        delegate_mode="dir",
        plugin_root=PLUGIN_ROOT,
    )
