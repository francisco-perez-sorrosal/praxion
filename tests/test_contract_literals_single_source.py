"""Each literal of the managed-project contract has one home, so the copies cannot drift apart.

The contract is data: the rows in `scripts/_contract_*.py` and the templates under
`claude/project-contract/`. A gitignore line, a hook name, a merge-driver setting, a settings
entry or a hook-block fence typed into any other file is a second source that nothing keeps equal
to the first, which is how the contract once lived in skill prose, bash and two Python writers
that disagreed. This test derives the distinctive literals from the contract itself, so a row
added tomorrow is guarded without an edit here, and fails naming the file and the literal when
one appears outside its home.

A literal is distinctive when it cannot pass for ordinary prose or a plain path: it holds a
space, a glob or call mark, or an assignment, or it is a git config key, the set of finalize hook
names, or a fence. Plain words and paths (`tmp/`, `.env`, `post-merge` alone) appear everywhere
for unrelated reasons and are not guarded one by one.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from _hook_composition import WRAPPER_MARKER  # noqa: E402
from _project_contract import load_contract  # noqa: E402
from _project_surface import (  # noqa: E402
    EnsureLines,
    GitConfig,
    HookSlot,
    JsonEntries,
    SurfaceSpec,
)

# --- Where a literal may live ----------------------------------------------------------------

# Declared exemptions: the outer loop reads what the system wrote, the record and the guides
# quote history, and Praxion's own checkout is the contract applied to itself.
EXEMPT_PREFIXES = ("tests/acceptance/", "tests/e2e/", "docs/", ".ai-state/")
EXEMPT_FILES = (
    "CHANGELOG.md",
    "claude/project-contract/history.json",
    ".gitignore",
    ".gitattributes",
    ".claude/settings.json",
    # This gate's own canaries plant the literals they prove it catches.
    "tests/test_contract_literals_single_source.py",
)

# The contract's own definition, its templates and the module that composes hook text. A test
# named `test_<module>.py` for one of these modules is part of its home: it asserts the module's
# own output.
HOME_PREFIXES = (
    "claude/project-contract/",
    "claude/canonical-blocks/",
    "scripts/_contract_",
    "scripts/_project_contract.py",
    "scripts/_hook_composition.py",
)

# The writers being replaced by the contract engine, each still carrying its own copy. Every
# deletion removes its entries; the table is empty once the last of them is gone.
_TERMINAL_COMMAND = "the terminal onboarding command"
_PINS_RECONCILER = "the pins reconciler"
_PHASE_PROSE = "phase prose whose content moved into the contract"
_JUDGMENT_LAYER = "a skill thinned to the judgment layer, with no literal of its own"
RETIRING: Mapping[str, str] = {
    "scripts/onboard-project": _TERMINAL_COMMAND,
    "tests/onboard_project_test.sh": _TERMINAL_COMMAND,
    "scripts/upgrade_project_pins.sh": _PINS_RECONCILER,
    "scripts/test_upgrade_project_pins.py": _PINS_RECONCILER,
    "skills/onboard-project/references/phases-core.md": _PHASE_PROSE,
    "skills/onboard-project/references/phases-optional.md": _PHASE_PROSE,
    "skills/onboard-project/SKILL.md": _JUDGMENT_LAYER,
    "skills/upgrade-project/SKILL.md": _JUDGMENT_LAYER,
    "tests/commands/test_onboard_permissions_allow_install.py": "reads the retired phase prose",
    "scripts/CLAUDE.md": "catalog prose about the retired writers",
}

# Copies that live on after the retirement. Each is an obligation to read the literal from the
# contract instead; a new file never joins this table, it imports the contract.
_ASSERTS = "asserts the literal a writer wrote"
_PRE_CONTRACT_WRITER = "a writer or reader that predates the contract's data"
_HOOK_NAMES_HELD_EQUAL = "names the hooks it dispatches; test_finalize_hook_names holds it equal"
_CHECK_HELD_EQUAL = "the session-start check imports no contract (it runs under `-S`); test_project_check holds it equal"
KNOWN_COPIES: Mapping[str, str] = {
    "scripts/_sidecar_init.py": _PRE_CONTRACT_WRITER,
    "scripts/_sidecar_link.py": _PRE_CONTRACT_WRITER,
    "scripts/_project_snapshot.py": _PRE_CONTRACT_WRITER,
    "scripts/merge_driver_observations.py": _PRE_CONTRACT_WRITER,
    "scripts/build_contract_history.py": _PRE_CONTRACT_WRITER,
    "scripts/assets/praxion-hook-wrapper.sh.tmpl": _PRE_CONTRACT_WRITER,
    "hooks/project_check.py": _CHECK_HELD_EQUAL,
    "scripts/install_git_hooks.py": _HOOK_NAMES_HELD_EQUAL,
    "scripts/check_hook_installation.py": _HOOK_NAMES_HELD_EQUAL,
    "scripts/finalize_chain.sh": _HOOK_NAMES_HELD_EQUAL,
    "scripts/git-finalize-hook.sh": _HOOK_NAMES_HELD_EQUAL,
    "README_DEV.md": "lists the hooks for a contributor",
    "scripts/test__project_apply_local.py": _ASSERTS,
    "scripts/test__project_classify.py": _ASSERTS,
    "scripts/test__project_clone.py": _ASSERTS,
    "scripts/test__project_remove_local.py": _ASSERTS,
    "scripts/test__project_sidecar.py": _ASSERTS,
    "scripts/test__project_snapshot.py": _ASSERTS,
    "scripts/test__project_snapshot_worldread.py": _ASSERTS,
    "scripts/test__project_surface.py": _ASSERTS,
    "scripts/test_finalize_chain.py": _ASSERTS,
    "scripts/test_finalize_hook_names.py": _ASSERTS,
    "scripts/test_goal_run_guards.py": _ASSERTS,
    "scripts/test_install_git_hooks.py": _ASSERTS,
    "scripts/test_install_git_hooks_uninstall.py": _ASSERTS,
    "scripts/test_merge_driver_observations.py": _ASSERTS,
    "scripts/test_praxion_sidecar.py": _ASSERTS,
    "scripts/test_reconcile_ai_state.py": _ASSERTS,
    "scripts/test_sidecar_link.py": _ASSERTS,
    "tests/test_contract_history.py": _ASSERTS,
    "tests/test_install_own_repo_setup.py": _ASSERTS,
    "tests/commands/test_onboard_hackathon_teardown.py": _ASSERTS,
    "tests/test_project_contract_templates.py": _ASSERTS,
}

FINALIZE_HOOK_NAMES_LABEL = "finalize hook names"
FENCE_LABEL = "hook-block fence"
GENERIC_MARKS = " *(="


@dataclass(frozen=True)
class ContractLiteral:
    """A literal the contract owns. It is copied into a file when every needle appears there."""

    label: str
    needles: tuple[str, ...]

    def appears_in(self, text: str) -> bool:
        return all(needle in text for needle in self.needles)


@dataclass(frozen=True)
class Copy:
    path: str
    literal: ContractLiteral

    def describe(self) -> str:
        return f"{self.path}: {self.literal.label} {' + '.join(map(repr, self.literal.needles))}"


# --- Reading the literals out of the contract ------------------------------------------------


def literals_of(rows: Iterable[SurfaceSpec]) -> tuple[ContractLiteral, ...]:
    """Every distinctive literal the rows hold, once each."""
    found: dict[tuple[str, ...], ContractLiteral] = {}
    for spec in rows:
        for literal in _row_literals(spec):
            found.setdefault(literal.needles, literal)
    return tuple(found.values())


def _row_literals(spec: SurfaceSpec) -> Iterable[ContractLiteral]:
    policy = spec.policy
    if isinstance(policy, EnsureLines):
        yield from _distinctive(spec, (*policy.lines, *policy.retired))
        if "Praxion" in policy.block_id:
            yield _single(spec, f"# {policy.block_id}")
    elif isinstance(policy, JsonEntries):
        yield from _distinctive(spec, (*policy.entries, *policy.retired))
    elif isinstance(policy, GitConfig):
        yield _single(spec, policy.key)
        yield _single(spec, _rendered_tail(policy.value_template))


def _distinctive(spec: SurfaceSpec, texts: Iterable[str]) -> Iterable[ContractLiteral]:
    return (_single(spec, text) for text in texts if any(mark in text for mark in GENERIC_MARKS))


def _single(spec: SurfaceSpec, text: str) -> ContractLiteral:
    return ContractLiteral(spec.id, (text,))


def _rendered_tail(value_template: str) -> str:
    """The part of a git config value that is the same in every clone: what follows the shim path."""
    return value_template.split('" ', 1)[1]


def hook_names_literal(
    rows: Iterable[SurfaceSpec], finalize_names: tuple[str, ...]
) -> ContractLiteral:
    """The finalize hooks named together: a file listing them all holds a copy of the set."""
    declared = {spec.policy.name for spec in rows if isinstance(spec.policy, HookSlot)}
    missing = sorted(set(finalize_names) - declared)
    if missing:
        raise ValueError(f"the contract declares no hook slot for {missing}")
    return ContractLiteral(FINALIZE_HOOK_NAMES_LABEL, finalize_names)


def fence_literals() -> tuple[ContractLiteral, ...]:
    return (
        ContractLiteral(FENCE_LABEL, ("# >>> praxion:",)),
        ContractLiteral(FENCE_LABEL, ("# <<< praxion:",)),
        ContractLiteral(FENCE_LABEL, (WRAPPER_MARKER,)),
    )


# Copies that must never follow the contract: they pin what an earlier release wrote or what its
# hooks call, so reading the literal from today's contract would let a rename pass unseen.
FROZEN_PAST: Mapping[str, str] = {
    "tests/test_stable_entry_points.py": "the scripts and arguments v0.68.0 hooks call",
}


# --- Judging a file ---------------------------------------------------------------------------


def is_excused(path: str) -> bool:
    return (
        path in EXEMPT_FILES
        or path.startswith(EXEMPT_PREFIXES)
        or _is_home(path)
        or path in RETIRING
        or path in KNOWN_COPIES
        or path in FROZEN_PAST
    )


def _is_home(path: str) -> bool:
    if path.startswith(HOME_PREFIXES):
        return True
    name = PurePosixPath(path).name
    return path.startswith("scripts/test_") and f"scripts/{name[len('test_') :]}".startswith(
        HOME_PREFIXES
    )


def find_copies(texts: Mapping[str, str], literals: Iterable[ContractLiteral]) -> list[Copy]:
    guarded = tuple(literals)
    return [
        Copy(path, literal)
        for path, text in sorted(texts.items())
        if not is_excused(path)
        for literal in guarded
        if literal.appears_in(text)
    ]


def failure_message(copies: Iterable[Copy]) -> str:
    lines = "\n".join(f"  {copy.describe()}" for copy in copies)
    return (
        "a contract literal is copied outside the contract's definition and templates; "
        f"read it from the contract instead:\n{lines}"
    )


# --- The effects: the contract and the tracked files ------------------------------------------


@pytest.fixture(scope="module")
def contract_rows() -> tuple[SurfaceSpec, ...]:
    return load_contract(REPO_ROOT).every_row


@pytest.fixture(scope="module")
def literals(contract_rows) -> tuple[ContractLiteral, ...]:
    from _contract_machinery import FINALIZE_HOOK_NAMES

    return (
        *literals_of(contract_rows),
        hook_names_literal(contract_rows, FINALIZE_HOOK_NAMES),
        *fence_literals(),
    )


@pytest.fixture(scope="module")
def tracked_texts() -> dict[str, str]:
    listing = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    texts: dict[str, str] = {}
    for path in filter(None, listing.split("\0")):
        try:
            texts[path] = (REPO_ROOT / path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # a binary or a deleted-but-staged file holds no prose to copy from
    return texts


# --- Behaviour --------------------------------------------------------------------------------


def test_no_file_outside_the_contract_copies_one_of_its_literals(literals, tracked_texts):
    copies = find_copies(tracked_texts, literals)
    assert not copies, failure_message(copies)


def test_a_planted_copy_fails_naming_the_file_and_the_literal(literals):
    planted = {"scripts/new_writer.py": 'IGNORE = ".ai-state/*.lock"\n'}

    copies = find_copies(planted, literals)

    assert copies, "a gitignore line copied into a new file must be found"
    message = failure_message(copies)
    assert "scripts/new_writer.py" in message
    assert "'.ai-state/*.lock'" in message


def test_the_literals_cover_every_kind_the_contract_owns(literals):
    needles = {needle for literal in literals for needle in literal.needles}

    assert ".ai-state/*.lock" in needles  # a gitignore line
    assert "merge.observations-jsonl.driver" in needles  # a merge-driver setting
    assert "merge_driver_observations.py %O %A %B" in needles
    assert "Edit(.ai-work/**)" in needles  # a settings entry
    assert "# >>> praxion:" in needles  # a block fence
    hook_group = next(item for item in literals if item.label == FINALIZE_HOOK_NAMES_LABEL)
    assert set(hook_group.needles) == {"post-merge", "post-commit", "post-checkout", "post-rewrite"}


@pytest.mark.parametrize(
    "path",
    [
        "docs/onboarding.md",
        "tests/e2e/test_journey.py",
        ".gitignore",
        "claude/project-contract/history.json",
        "scripts/_contract_core.py",
        "scripts/test__contract_core.py",
    ],
)
def test_a_declared_home_or_exemption_may_hold_a_literal(literals, path):
    assert find_copies({path: 'x = ".ai-state/*.lock"\n'}, literals) == []


def test_every_declared_excuse_names_a_file_that_exists():
    """An entry for a deleted file is stale; one for a file not yet committed is not."""
    declared = {**RETIRING, **KNOWN_COPIES, **FROZEN_PAST}
    assert set(RETIRING).isdisjoint(KNOWN_COPIES), "a file is retiring or it stays, not both"
    gone = sorted(path for path in declared if not (REPO_ROOT / path).is_file())
    assert not gone, f"entries for files that no longer exist, remove them: {gone}"
