"""Unit tests for `_project_contract.py` -- the assembled contract: its rows by answers, its
profiles, its digest and the leaf that names its version.

The contract is loaded from this checkout, so the rows are judged against the very files Praxion
ships; the digest is exercised through its pure function, with the inputs a test changes by hand.
"""

from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import _project_contract as contract_module
import _project_surface as surface
import pytest
from _contract_quality import Stack
from _contract_version import CONTRACT_VERSION
from _project_answers import Answers
from _project_stamp import Profile

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "claude" / "project-contract" / "templates").is_dir()
)
CORE_ONLY = frozenset({surface.Capability.CORE})


@pytest.fixture(scope="module")
def contract() -> contract_module.Contract:
    return contract_module.load_contract(PLUGIN_ROOT)


def answers(
    mode: surface.Mode = surface.Mode.FULL,
    placement: surface.Placement = surface.Placement.IN_REPO,
    capabilities: frozenset[surface.Capability] = CORE_ONLY,
) -> Answers:
    return Answers(mode, placement, capabilities)


def selected_ids(contract: contract_module.Contract, chosen: Answers) -> set[str]:
    return {spec.id for spec in contract.select(chosen, Profile.MANAGED)}


def a_seed(surface_id: str, since: str = "0.8.0", changed_in: str = "0.8.0") -> surface.SurfaceSpec:
    return surface.SurfaceSpec(
        id=surface_id,
        scope=surface.Scope.COMMITTED,
        klass=surface.Klass.RECORD,
        policy=surface.Seed(f".ai-state/{surface_id}.md", "claude/x.tmpl"),
        since=since,
        changed_in=changed_in,
    )


# --- The aggregate ------------------------------------------------------------------------


def test_the_contract_holds_the_core_machinery_and_block_rows_at_the_leaf_version(
    contract: contract_module.Contract,
) -> None:
    ids = {spec.id for spec in contract.surfaces}

    assert contract.version == CONTRACT_VERSION
    assert {"gitignore", "settings", "hook-pre-commit", "merge-driver"} <= ids
    assert "claude-md-praxion-process" in ids
    assert len(ids) == len(contract.surfaces)


def test_every_template_a_row_names_is_a_file_the_plugin_ships(
    contract: contract_module.Contract,
) -> None:
    templates = contract_module._template_paths(contract.surfaces)

    assert templates
    assert [path for path in templates if not (PLUGIN_ROOT / path).is_file()] == []


def test_a_contract_refuses_a_duplicate_id_and_a_row_newer_than_itself() -> None:
    with pytest.raises(ValueError, match=r"not unique.*twice"):
        contract_module.Contract("1.0.0", (a_seed("twice"), a_seed("twice")), (), "digest")
    with pytest.raises(ValueError, match=r"changed after contract version 1\.0\.0.*late"):
        contract_module.Contract("1.0.0", (a_seed("late", "1.0.0", "1.0.1"),), (), "digest")


def test_the_leaf_version_is_dotted_integers_and_imports_nothing() -> None:
    tree = ast.parse((Path(__file__).parent / "_contract_version.py").read_text(encoding="utf-8"))

    assert surface._version_key(CONTRACT_VERSION)
    assert [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))] == []


# --- Selecting rows by answers -------------------------------------------------------------


def test_the_default_answers_select_the_core_and_local_machinery_and_nothing_optional(
    contract: contract_module.Contract,
) -> None:
    chosen = selected_ids(contract, answers())

    assert {"gitignore", "settings", "hook-shim", "claude-md-agent-pipeline"} <= chosen
    assert chosen.isdisjoint({"claude-md-testing", "claude-md-obsidian-integration"})
    assert chosen.isdisjoint({"claude-md-hackathon-mode", "claude-md-sidecar-placement"})
    assert not [surface_id for surface_id in chosen if surface_id.startswith("sidecar-link")]


def test_sidecar_placement_swaps_the_tracked_ignore_file_for_the_links_and_its_block(
    contract: contract_module.Contract,
) -> None:
    chosen = selected_ids(contract, answers(placement=surface.Placement.SIDECAR))

    assert "gitignore" not in chosen
    assert {"sidecar-link-ai-state", "claude-md-sidecar-placement"} <= chosen


def test_hackathon_mode_selects_its_block_and_full_mode_does_not(
    contract: contract_module.Contract,
) -> None:
    hackathon = selected_ids(contract, answers(mode=surface.Mode.HACKATHON))

    assert "claude-md-hackathon-mode" in hackathon
    assert "claude-md-hackathon-mode" not in selected_ids(contract, answers())


def test_a_capability_selects_its_rows_only_when_the_project_chose_it(
    contract: contract_module.Contract,
) -> None:
    without = selected_ids(contract, answers())
    with_tests = selected_ids(
        contract, answers(capabilities=CORE_ONLY | {surface.Capability.TESTS})
    )

    assert with_tests - without == {
        "claude-md-testing",
        "tests-acceptance-readme",
        "tests-e2e-readme",
        "tests-declared-deps",
    }


def test_the_obsidian_capability_selects_its_block_and_its_planned_surfaces_only_when_chosen(
    contract: contract_module.Contract,
) -> None:
    without = selected_ids(contract, answers())
    with_obsidian = selected_ids(
        contract, answers(capabilities=CORE_ONLY | {surface.Capability.OBSIDIAN})
    )

    assert {
        "claude-md-obsidian-integration",
        "obsidian-gitignore",
        "obsidian-link-safety-useMarkdownLinks",
        "obsidian-settings-deny",
    } <= with_obsidian - without


def test_a_row_waiting_for_its_capability_to_be_absent_applies_exactly_while_it_is_not_chosen() -> (
    None
):
    opt_out = dataclasses.replace(
        a_seed("opt-out"),
        capability=surface.Capability.ML,
        when=surface.Condition.NOT_CHOSEN,
    )
    contract = contract_module.Contract(CONTRACT_VERSION, (opt_out,), (), "digest")

    assert selected_ids(contract, answers()) == {"opt-out"}
    assert (
        selected_ids(contract, answers(capabilities=CORE_ONLY | {surface.Capability.ML})) == set()
    )


def test_the_codex_and_cursor_rows_are_selected_only_for_the_assistant_chosen(
    contract: contract_module.Contract,
) -> None:
    without = selected_ids(contract, answers())
    with_codex = selected_ids(
        contract, answers(capabilities=CORE_ONLY | {surface.Capability.CODEX})
    )

    assert with_codex - without == {"codex"}
    assert {"codex", "cursor"}.isdisjoint(without)


def test_the_quality_capability_selects_the_universal_editor_baseline_only_when_chosen(
    contract: contract_module.Contract,
) -> None:
    without = selected_ids(contract, answers())
    with_quality = selected_ids(
        contract, answers(capabilities=CORE_ONLY | {surface.Capability.QUALITY})
    )

    assert with_quality - without == {"quality-editorconfig"}


def test_selecting_for_a_profile_with_no_rows_defined_refuses() -> None:
    held = contract_module.Contract("1.0.0", (a_seed("one"),), (), "digest")

    with pytest.raises(ValueError, match="plugin-source"):
        held.select(answers(), Profile.PLUGIN_SOURCE)


# --- The digest ----------------------------------------------------------------------------

BASE_TEMPLATES = {"claude/x.tmpl": b"one\n"}
BASE_KEYS = ("contract", "surfaces")


def digest_of(
    surfaces: tuple[surface.SurfaceSpec, ...] = (a_seed("one"),),
    retired: tuple[surface.SurfaceSpec, ...] = (),
    templates: dict[str, bytes] = BASE_TEMPLATES,
    stamp_keys: tuple[str, ...] = BASE_KEYS,
    stack_conditions: dict[str, frozenset[Stack]] | None = None,
    gate_blocks: dict[str, str] | None = None,
) -> str:
    return contract_module._digest(
        surfaces, retired, templates, stamp_keys, stack_conditions or {}, gate_blocks or {}
    )


def test_the_digest_is_deterministic_for_one_checkout(contract: contract_module.Contract) -> None:
    assert contract_module.load_contract(PLUGIN_ROOT).digest == contract.digest


def test_the_digest_changes_with_a_template_byte_a_stamp_key_a_row_or_a_retirement() -> None:
    base = digest_of()
    ledger = dataclasses.replace(
        a_seed("one"), policy=surface.ManagedHeader(".ai-state/x.md", "| a |", "claude/x.tmpl")
    )

    assert digest_of(templates={"claude/x.tmpl": b"two\n"}) != base
    assert digest_of(stamp_keys=(*BASE_KEYS, "added")) != base
    assert digest_of(surfaces=(ledger,)) != base
    assert digest_of(retired=(a_seed("gone"),)) != base
    assert digest_of(stack_conditions={"one": frozenset({Stack.RUST})}) != base
    assert digest_of(gate_blocks={"one": "echo hi\n"}) != base
    assert digest_of(gate_blocks={"one": "echo hi\n"}) != digest_of(gate_blocks={"one": "echo\n"})


def test_the_digest_changes_with_a_policys_element_set() -> None:
    def lines(*entries: str) -> tuple[surface.SurfaceSpec, ...]:
        policy = surface.EnsureLines(".gitignore", "Praxion", entries, retired=())
        return (dataclasses.replace(a_seed("one"), policy=policy),)

    assert digest_of(surfaces=lines("a")) != digest_of(surfaces=lines("a", "b"))


def test_the_digest_changes_with_the_condition_a_row_waits_for() -> None:
    waiting = dataclasses.replace(
        a_seed("one"), capability=surface.Capability.ML, when=surface.Condition.NOT_CHOSEN
    )

    assert digest_of(surfaces=(waiting,)) != digest_of(
        surfaces=(dataclasses.replace(waiting, when=surface.Condition.CHOSEN),)
    )


def test_the_digest_ignores_row_order_and_the_versions_a_row_names() -> None:
    first, second = a_seed("first"), a_seed("second")
    renumbered = dataclasses.replace(first, since="0.9.0", changed_in="9.9.9")

    assert digest_of(surfaces=(first, second)) == digest_of(surfaces=(second, first))
    assert digest_of(surfaces=(first, second)) == digest_of(surfaces=(renumbered, second))


def test_the_stamp_skeleton_key_set_names_every_key_a_rendered_stamp_holds() -> None:
    assert contract_module._stamp_skeleton_keys() == [
        "answers",
        "answers/capabilities",
        "answers/mode",
        "answers/placement",
        "contract",
        "first",
        "first/at",
        "first/version",
        "plugin",
        "profile",
        "schema",
        "surfaces",
        "surfaces/*",
        "surfaces/*/baseline",
    ]
