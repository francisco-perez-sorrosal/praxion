"""Unit tests for `_project_surface.py` -- the surface values every later module reasons over.

Pure values: no filesystem, no git. Each test names one legal or illegal state.
"""

from __future__ import annotations

import ast
import dataclasses
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import _project_surface as surface
import pytest

FILE_POLICIES: dict[str, Callable[[str], Any]] = {
    "create-if-absent": lambda path: surface.CreateIfAbsent(path, "record/README.md"),
    "managed-block": lambda path: surface.ManagedBlock(path, "praxion-process", "block.md"),
    "seed": lambda path: surface.Seed(path, "record/LEDGER.md"),
    "managed-header": lambda path: surface.ManagedHeader(path, "**Schema**:", "header.md"),
    "ensure-lines": lambda path: surface.EnsureLines(path, "praxion", (".ai-work/",), ()),
    "json-entries": lambda path: surface.JsonEntries(
        path, "/permissions/allow", ("Edit(.ai-work/**)",), ("Write(.ai-work/**)",)
    ),
    "json-setting": lambda path: surface.JsonSetting(
        path, "/env/PRAXION_DISABLE_OBSERVABILITY", "1"
    ),
    "link": lambda path: surface.Link(path, "../sidecar/.ai-state"),
}

EVERY_STATE = frozenset({"ok", "absent", "stale", "modified", "foreign", "unchecked"})
NEVER_MODIFIED = EVERY_STATE - {"modified"}
OWNED_ELSEWHERE: frozenset[str] = frozenset()


def _spec(policy: Any, scope: surface.Scope = surface.Scope.COMMITTED, **overrides: Any) -> Any:
    fields = {
        "id": "a-surface",
        "scope": scope,
        "klass": surface.Klass.MACHINERY,
        "policy": policy,
        "since": "0.9.0",
        "changed_in": "0.68.0",
        **overrides,
    }
    return surface.SurfaceSpec(**fields)


@pytest.mark.parametrize("make", FILE_POLICIES.values(), ids=FILE_POLICIES.keys())
def test_a_relative_path_inside_the_repository_is_accepted(make: Callable[[str], Any]) -> None:
    assert make(".ai-state/DESIGN.md").path == ".ai-state/DESIGN.md"


@pytest.mark.parametrize("bad_path", ["/etc/passwd", "../outside.md", "docs/../../x", "", "."])
@pytest.mark.parametrize("make", FILE_POLICIES.values(), ids=FILE_POLICIES.keys())
def test_a_path_not_relative_or_outside_the_repository_is_rejected(
    make: Callable[[str], Any], bad_path: str
) -> None:
    with pytest.raises(ValueError, match="path"):
        make(bad_path)


@pytest.mark.parametrize(
    ("make", "error", "message"),
    [
        pytest.param(
            lambda: surface.CreateIfAbsent("a.md", "/abs/t.md"),
            ValueError,
            "template",
            id="create-template",
        ),
        pytest.param(
            lambda: surface.ManagedBlock("a.md", "f", "../t.md"),
            ValueError,
            "template",
            id="block-template",
        ),
        pytest.param(lambda: surface.Seed("a.md", ""), ValueError, "template", id="seed-template"),
        pytest.param(
            lambda: surface.ManagedHeader("a.md", "r", "/t.md"),
            ValueError,
            "template",
            id="header-template",
        ),
        pytest.param(
            lambda: surface.ManagedBlock("a.md", " ", "t.md"),
            ValueError,
            "fence_id",
            id="blank-fence",
        ),
        pytest.param(
            lambda: surface.ManagedHeader("a.md", "", "t.md"),
            ValueError,
            "region",
            id="blank-region",
        ),
        pytest.param(
            lambda: surface.EnsureLines("a", " ", ("x",), ()),
            ValueError,
            "block_id",
            id="blank-block",
        ),
        pytest.param(
            lambda: surface.JsonEntries("s.json", "/p", (), ()),
            ValueError,
            "at least one",
            id="no-entries",
        ),
        pytest.param(
            lambda: surface.JsonEntries("s.json", "/p", ["A"], ()),
            TypeError,
            "tuple",
            id="entries-list",
        ),
        pytest.param(
            lambda: surface.JsonEntries("s.json", "/p", ("A",), ["B"]),
            TypeError,
            "tuple",
            id="retired-list",
        ),
        pytest.param(lambda: surface.HookSlot(""), ValueError, "hook name", id="empty-hook"),
        pytest.param(lambda: surface.HookSlot("  "), ValueError, "hook name", id="blank-hook"),
        pytest.param(lambda: surface.HookSlot("."), ValueError, "hook name", id="dot-hook"),
        pytest.param(lambda: surface.HookSlot(".."), ValueError, "hook name", id="parent-hook"),
        pytest.param(
            lambda: surface.HookBlock("hooks/pre-commit", "arch"),
            ValueError,
            "hook name",
            id="slot-path",
        ),
        pytest.param(
            lambda: surface.HookBlock("pre-commit", ""),
            ValueError,
            "capability_block",
            id="blank-capability",
        ),
        pytest.param(
            lambda: surface.GitConfig("merge", "v"), ValueError, "section.name", id="key-no-dot"
        ),
        pytest.param(
            lambda: surface.GitConfig(".merge.", "v"), ValueError, "section.name", id="key-dots"
        ),
        pytest.param(
            lambda: surface.GitConfig("merge.obs.driver", " "),
            ValueError,
            "value_template",
            id="blank-value",
        ),
        pytest.param(
            lambda: surface.Link(".ai-state", ""), ValueError, "target", id="blank-target"
        ),
        pytest.param(lambda: surface.External(" "), ValueError, "installer", id="blank-installer"),
        pytest.param(
            lambda: surface.External("install.sh", uninstaller=" "),
            ValueError,
            "uninstaller",
            id="blank-uninstaller",
        ),
        pytest.param(
            lambda: surface.External("install.sh", check=""), ValueError, "check", id="blank-check"
        ),
        pytest.param(
            lambda: surface.JsonSetting("a.json", "/", True), ValueError, "names a key", id="root"
        ),
        pytest.param(
            lambda: surface.JsonSetting("a.json", "/k", ["x"]),  # type: ignore[arg-type]
            TypeError,
            "scalar",
            id="non-scalar-setting",
        ),
        pytest.param(lambda: surface.Remote(""), ValueError, "kind", id="blank-kind"),
    ],
)
def test_a_policy_rejects_each_illegal_argument(
    make: Callable[[], Any], error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=message):
        make()


def test_an_element_both_required_and_retired_is_rejected() -> None:
    with pytest.raises(ValueError, match="both required and retired"):
        surface.EnsureLines(".gitignore", "praxion", (".ai-work/",), (".ai-work/",))
    with pytest.raises(ValueError, match="both required and retired"):
        surface.JsonEntries(".claude/settings.json", "/permissions/allow", ("A",), ("A",))


def test_a_set_valued_policy_needs_at_least_one_required_element() -> None:
    with pytest.raises(ValueError, match="at least one"):
        surface.EnsureLines(".gitignore", "praxion", (), ())


def test_elements_must_be_a_tuple_so_the_policy_stays_hashable() -> None:
    with pytest.raises(TypeError, match="tuple"):
        surface.EnsureLines(".gitignore", "praxion", [".ai-work/"], ())  # type: ignore[arg-type]


def test_a_json_pointer_must_start_at_the_document_root() -> None:
    with pytest.raises(ValueError, match="pointer"):
        surface.JsonEntries(".claude/settings.json", "permissions/allow", ("A",), ())


def test_core_cannot_be_the_capability_a_row_waits_to_be_absent() -> None:
    with pytest.raises(ValueError, match="core is always chosen"):
        surface.SurfaceSpec(
            id="opt-out",
            scope=surface.Scope.COMMITTED,
            klass=surface.Klass.MACHINERY,
            policy=FILE_POLICIES["json-setting"](".claude/settings.json"),
            since="0.70.0",
            changed_in="0.70.0",
            when=surface.Condition.NOT_CHOSEN,
        )


def test_a_hook_slot_is_a_bare_hook_name() -> None:
    assert surface.HookSlot("pre-commit").name == "pre-commit"
    with pytest.raises(ValueError, match="hook"):
        surface.HookSlot("hooks/pre-commit")


@pytest.mark.parametrize(
    ("policy", "states"),
    [
        (FILE_POLICIES["create-if-absent"]("a.md"), EVERY_STATE),
        (FILE_POLICIES["managed-block"]("CLAUDE.md"), EVERY_STATE),
        (FILE_POLICIES["managed-header"]("L.md"), EVERY_STATE),
        (FILE_POLICIES["seed"]("L.md"), frozenset({"ok", "absent"})),
        (FILE_POLICIES["ensure-lines"](".gitignore"), NEVER_MODIFIED),
        (FILE_POLICIES["json-entries"]("s.json"), NEVER_MODIFIED),
        (FILE_POLICIES["json-setting"]("s.json"), EVERY_STATE),
        (surface.HookSlot("pre-commit"), NEVER_MODIFIED),
        (surface.HookBlock("pre-commit", "arch"), NEVER_MODIFIED),
        (
            surface.GitConfig("merge.obs.driver", "praxion-run x"),
            NEVER_MODIFIED,
        ),
        (FILE_POLICIES["link"](".ai-state"), NEVER_MODIFIED),
        (surface.External("install_cursor.sh"), OWNED_ELSEWHERE),
        (surface.Remote("github-labels"), OWNED_ELSEWHERE),
    ],
    ids=lambda value: type(value).__name__ if not isinstance(value, frozenset) else None,
)
def test_each_policy_admits_only_its_own_states(policy: Any, states: frozenset[str]) -> None:
    legal = {
        surface.state_to_wire(_example(kind))["state"] for kind in surface.legal_states(policy)
    }

    assert legal == states


def test_an_unknown_policy_variant_is_unreachable() -> None:
    with pytest.raises(AssertionError, match="unhandled"):
        surface.legal_states(object())  # type: ignore[arg-type]


def test_the_six_states_have_their_wire_values_and_a_decision_only_where_one_is_asked() -> None:
    assert [surface.state_to_wire(state) for state in _every_state()] == [
        {"state": "ok"},
        {"state": "absent"},
        {"state": "stale"},
        {"state": "modified", "decision": "pending"},
        {"state": "modified", "decision": "kept"},
        {"state": "foreign"},
        {"state": "unchecked", "reason": "could not read: permission denied"},
    ]


def test_a_place_held_by_the_persons_own_file_is_foreign_with_its_decision_on_the_wire() -> None:
    held = surface.Foreign("Praxion has no record of writing it", surface.Decision.PENDING)

    assert surface.state_to_wire(held) == {"state": "foreign", "decision": "pending"}


def test_an_unknown_state_variant_is_unreachable() -> None:
    with pytest.raises(AssertionError, match="unhandled"):
        surface.state_to_wire(object())  # type: ignore[arg-type]


def test_modified_takes_only_a_decision_value() -> None:
    with pytest.raises(TypeError, match="Decision"):
        surface.Modified("pending")  # type: ignore[arg-type]


def test_foreign_takes_a_decision_value_or_none() -> None:
    with pytest.raises(TypeError, match="Decision"):
        surface.Foreign("a file", "pending")  # type: ignore[arg-type]


def test_a_chainable_place_is_not_the_persons_to_decide() -> None:
    with pytest.raises(ValueError, match="chainable"):
        surface.Foreign("a hook", surface.Decision.PENDING, chainable=True)


@pytest.mark.parametrize(
    ("state", "unmet"),
    [
        (surface.Ok(), False),
        (surface.Absent(), True),
        (surface.Stale(), True),
        (surface.Modified(surface.Decision.PENDING), False),
        (surface.Foreign("a directory"), True),
        (surface.Foreign("a hook", chainable=True), True),
        (surface.Foreign("a file", surface.Decision.PENDING), False),
        (surface.Foreign("a file", surface.Decision.KEPT), False),
        (surface.Unchecked("unreadable"), False),
    ],
    ids=[
        "ok",
        "absent",
        "stale",
        "an-edit-awaiting-a-decision",
        "a-held-place-praxion-cannot-move",
        "a-held-hook-slot",
        "a-held-place-awaiting-a-decision",
        "a-held-place-with-a-keep",
        "unchecked",
    ],
)
def test_a_place_held_without_a_keep_is_work_left_like_an_absent_surface(state, unmet) -> None:
    assert surface.is_unmet(state) is unmet


def test_foreign_needs_its_evidence_and_unchecked_its_reason() -> None:
    with pytest.raises(ValueError, match="evidence"):
        surface.Foreign("")
    with pytest.raises(ValueError, match="reason"):
        surface.Unchecked("")


@pytest.mark.parametrize(
    "policy",
    [
        surface.HookSlot("pre-commit"),
        surface.HookBlock("pre-commit", "arch"),
        surface.GitConfig("merge.obs.driver", "praxion-run x"),
        surface.Link(".ai-state", "../sidecar/.ai-state"),
    ],
    ids=lambda policy: type(policy).__name__,
)
def test_a_marker_policy_is_local_machinery_only(policy: Any) -> None:
    assert _spec(policy, surface.Scope.LOCAL).scope is surface.Scope.LOCAL
    with pytest.raises(ValueError, match="local"):
        _spec(policy, surface.Scope.COMMITTED)


def test_a_remote_surface_lies_outside_the_repository() -> None:
    assert _spec(surface.Remote("github-labels"), surface.Scope.OUTSIDE).capability is (
        surface.Capability.CORE
    )
    with pytest.raises(ValueError, match="outside"):
        _spec(surface.Remote("github-labels"), surface.Scope.COMMITTED)


@pytest.mark.parametrize(
    "make",
    [make for name, make in FILE_POLICIES.items() if name != "link"],
    ids=[name for name in FILE_POLICIES if name != "link"],
)
def test_a_repository_file_surface_never_lies_outside_the_repository(
    make: Callable[[str], Any],
) -> None:
    with pytest.raises(ValueError, match="inside the repository"):
        _spec(make("a.md"), surface.Scope.OUTSIDE)


def test_a_spec_rejects_an_unknown_policy_variant() -> None:
    with pytest.raises(AssertionError, match="unhandled"):
        _spec(object())


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"id": ""}, "id"),
        ({"id": "two words"}, "id"),
        ({"modes": frozenset()}, "modes"),
        ({"placements": frozenset()}, "placements"),
        ({"modes": frozenset({"full"})}, "modes"),
        ({"modes": {surface.Mode.FULL}}, "modes"),
        ({"placements": [surface.Placement.IN_REPO]}, "placements"),
        ({"placements": frozenset({surface.Mode.FULL})}, "placements"),
        ({"since": "v0.9"}, "version"),
        ({"changed_in": "0.68.x"}, "version"),
        ({"since": "0.68.0", "changed_in": "0.9.0"}, "changed_in"),
    ],
)
def test_a_spec_rejects_each_illegal_field(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _spec(FILE_POLICIES["seed"]("L.md"), **overrides)


def test_a_spec_compares_versions_as_dotted_integers_not_as_text() -> None:
    # As text "0.10.0" sorts before "0.9.0"; as dotted integers it comes after.
    later = _spec(FILE_POLICIES["seed"]("L.md"), since="0.9.0", changed_in="0.10.0")

    assert later.changed_in == "0.10.0"
    with pytest.raises(ValueError, match="precedes"):
        _spec(FILE_POLICIES["seed"]("L.md"), since="0.10.0", changed_in="0.9.0")


def test_a_spec_defaults_to_core_in_every_mode_and_placement() -> None:
    spec = _spec(FILE_POLICIES["seed"]("L.md"))

    assert spec.capability is surface.Capability.CORE
    assert spec.modes == frozenset(surface.Mode)
    assert spec.placements == frozenset(surface.Placement)


def test_a_spec_is_immutable() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        _spec(FILE_POLICIES["seed"]("L.md")).id = "other"  # type: ignore[misc]


def test_the_vocabularies_have_their_wire_spellings() -> None:
    assert [scope.value for scope in surface.Scope] == ["committed", "local", "outside"]
    assert [klass.value for klass in surface.Klass] == ["machinery", "record", "asset"]
    assert [decision.value for decision in surface.Decision] == ["pending", "kept"]
    assert [mode.value for mode in surface.Mode] == ["full", "hackathon"]
    assert [placement.value for placement in surface.Placement] == ["in-repo", "sidecar"]
    assert [capability.value for capability in surface.Capability] == [
        "core",
        "observability",
        "arch",
        "quality",
        "tests",
        "ci",
        "aac",
        "ml",
        "obsidian",
        "codex",
        "cursor",
    ]
    assert [condition.value for condition in surface.Condition] == ["chosen", "not-chosen"]


def test_the_module_imports_only_the_standard_library() -> None:
    tree = ast.parse(Path(surface.__file__).read_text(encoding="utf-8"))
    imported = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imported |= {
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert imported <= set(sys.stdlib_module_names)


def _every_state() -> list[Any]:
    return [
        surface.Ok(),
        surface.Absent(),
        surface.Stale(),
        surface.Modified(surface.Decision.PENDING),
        surface.Modified(surface.Decision.KEPT),
        surface.Foreign("a husky hook"),
        surface.Unchecked("could not read: permission denied"),
    ]


def _example(kind: type) -> Any:
    return next(state for state in _every_state() if type(state) is kind)
