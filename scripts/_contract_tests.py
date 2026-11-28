"""The `tests` capability of the project contract: the outer-loop test directories, the declared
test-dependency list and the two test workflows a project that chose the capability carries, and
what fills the workflows and the instruction file's `testing` block in.

`tests_surfaces()` is the entry point for the rows, `stack_conditions()` names the stacks each
workflow is kept for, `read_test_facts(root, stacks, new_project=...)` reads at the edge what the
fills need, and `tests_template_fills(facts)` returns the fills. Every row is a `Seed` of an
`asset`-class file copied from `claude/project-baseline/tests/`. A seed is judged by presence
alone: the READMEs and the dependency list are the project's to edit, and the workflows and the
block are rendered once, at creation, from the project as it was then, so no later render could
match them byte for byte. An untouched copy of an earlier release's template still reads stale.

A workflow keeps the stack blocks of the stacks the project has, each running its stack's
full-suite command, and strips the rest; a project with none of its stacks never selects it, so
a Rust-only project gets no scheduled workflow (that one has no Rust block). The workflows are
in-repo only: a sidecar project's repository is a team's, whose CI is not Praxion's to wire.

The test-runner config is no row: it is a `[tool.pytest.ini_options]` table appended to a
`pyproject.toml` only when the project has no pytest configuration anywhere, and only for a
Python stack. A row cannot say either, so it would read absent forever in a JavaScript project
and, applied over a project that configures pytest elsewhere, would write a second, conflicting
table. The `testing` block of the instruction file is a row of `_contract_blocks.py`.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import re
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath

from _contract_blocks import row_id
from _contract_ci import HUB_SHA, PRAXION_HUB, fill
from _contract_quality import Stack
from _git_runner import GitUnavailableError, run_git
from _project_surface import (
    EVERY_PLACEMENT,
    Capability,
    Klass,
    Placement,
    Scope,
    Seed,
    SurfaceSpec,
)

BASELINE = "claude/project-baseline/tests"
RELEASE = "0.70.0"

# (id, path in the project, template under `BASELINE`)
SEEDED_FILES = (
    ("tests-acceptance-readme", "tests/acceptance/README.md", "acceptance-README.md"),
    ("tests-e2e-readme", "tests/e2e/README.md", "e2e-README.md"),
    ("tests-declared-deps", "tests/declared-deps.toml", "declared-deps.toml"),
)
JS_TS_STACKS = frozenset({Stack.JS_TS, Stack.JS_TS_FRAMEWORK})
# A workflow template's stack blocks, by the name its `# --- NAME (keep iff ...)` marker gives.
STACK_BLOCKS: Mapping[str, frozenset[Stack]] = {
    "PYTHON": frozenset({Stack.PYTHON}),
    "JS/TS": JS_TS_STACKS,
    "RUST": frozenset({Stack.RUST}),
}
# (id, path in the project, template under `BASELINE`, the blocks the template holds). Selection
# reads the blocks from here and the render from the template's markers: keep the two equal (a
# test pins it), or a selected project's render is refused.
WORKFLOWS = (
    ("tests-workflow", ".github/workflows/test.yml", "test.yml.tmpl", ("PYTHON", "JS/TS", "RUST")),
    (
        "tests-scheduled-workflow",
        ".github/workflows/test-scheduled.yml",
        "test-scheduled.yml.tmpl",
        ("PYTHON", "JS/TS"),
    ),
)
TESTING_BLOCK = row_id("testing")
# Filled per kept block, so each block runs its own stack's suite.
FULL_TEST_COMMAND = "{{FULL_TEST_COMMAND}}"

# Each stack's full-suite command; parallelism comes from the runner config, not from flags.
FULL_RUNS: Mapping[Stack, str] = {
    Stack.PYTHON: "uv run pytest",
    Stack.JS_TS: "npx vitest run",
    Stack.JS_TS_FRAMEWORK: "npx vitest run",
    Stack.RUST: "cargo test --workspace",
    Stack.GO: "go test ./...",
}
# The stack a project with none detected is shown in the `testing` block: Praxion's own default.
FALLBACK_STACK = Stack.PYTHON
NEW_PROJECT_COVERAGE_FLOOR = 80
COVERAGE_REPORT = "coverage.xml"
DEFAULT_BRANCH = "main"
TESTS_TREE = "tests/"
_TEST_FILE = re.compile(r"(^test_.+\.py|.+_test\.(py|go)|.+\.(test|spec)\.[cm]?[jt]sx?)$")
_BLOCK_MARKER = re.compile(r"  # --- (\S+) \(keep iff ")


class Layout(enum.Enum):
    CO_LOCATED = "co-located"
    MIRRORED = "mirrored"


# Per stack, one example pair: the source file, its co-located test and its mirrored test.
EXAMPLE_PAIRS: Mapping[Stack, tuple[str, str, str]] = {
    Stack.PYTHON: ("src/core.py", "src/test_core.py", "tests/test_core.py"),
    Stack.JS_TS: ("src/core.ts", "src/core.test.ts", "tests/core.test.ts"),
    Stack.JS_TS_FRAMEWORK: ("src/core.ts", "src/core.test.ts", "tests/core.test.ts"),
    Stack.RUST: ("src/core.rs", "src/core.rs", "tests/core.rs"),
    Stack.GO: ("core.go", "core_test.go", "tests/core_test.go"),
}


@dataclass(frozen=True)
class SuiteFacts:
    """What the workflows and the `testing` block are filled from, read once from the project."""

    stacks: frozenset[Stack]
    layout: Layout
    base_branch: str
    coverage_floor: int


def tests_surfaces() -> tuple[SurfaceSpec, ...]:
    seeds = tuple(_row(surface_id, path, template) for surface_id, path, template in SEEDED_FILES)
    workflows = tuple(
        _row(surface_id, path, template, placements=frozenset({Placement.IN_REPO}))
        for surface_id, path, template, _ in WORKFLOWS
    )
    return (*seeds, *workflows)


def stack_conditions() -> Mapping[str, frozenset[Stack]]:
    """Each workflow's id and the stacks that select it: those of the blocks it holds."""
    return {
        surface_id: frozenset().union(*(STACK_BLOCKS[block] for block in blocks))
        for surface_id, _, _, blocks in WORKFLOWS
    }


def tests_template_fills(facts: SuiteFacts, hub_sha: str) -> Mapping[str, Callable[[str], str]]:
    """Per row whose template holds placeholders, the function that fills them from `facts`,
    pinning the hub at `hub_sha`."""
    return {
        **{
            surface_id: lambda text: render_workflow(text, facts, hub_sha)
            for surface_id, _, _, _ in WORKFLOWS
        },
        TESTING_BLOCK: lambda text: render_testing_block(text, facts),
    }


# --- Compute: the renders --------------------------------------------------------------------


def render_workflow(template: str, facts: SuiteFacts, hub_sha: str = HUB_SHA) -> str:
    """`template` with the blocks of `facts.stacks` kept, each running its stack's full suite,
    and the others stripped. Raises ValueError when no block is kept or a placeholder survives."""
    preamble, blocks = _split_blocks(template)
    kept = []
    for name, body in blocks:
        matched = _ordered(STACK_BLOCKS[name] & facts.stacks)
        if matched:
            kept.append(body.replace(FULL_TEST_COMMAND, FULL_RUNS[matched[0]]))
    if not kept:
        raise ValueError("the workflow holds no block of the project's stacks")
    text = preamble + "".join(kept)
    values = {"COVERAGE_FLOOR": str(facts.coverage_floor), "PRAXION_HUB": PRAXION_HUB}
    return fill(text, {**values, "HUB_SHA": hub_sha}).rstrip("\n") + "\n"


def render_testing_block(template: str, facts: SuiteFacts) -> str:
    """The `testing` block with its layout, one example pair, the base branch and the full run."""
    stacks = _ordered(facts.stacks) or [FALLBACK_STACK]
    source, co_located, mirrored = EXAMPLE_PAIRS[stacks[0]]
    test_file = co_located if facts.layout is Layout.CO_LOCATED else mirrored
    full_run = "; ".join(dict.fromkeys(FULL_RUNS[stack] for stack in stacks))
    values = {
        "<layout>": facts.layout.value,
        "<source file>": source,
        "<test file>": test_file,
        "<base branch>": facts.base_branch,
        "<full run>": full_run,
    }
    for placeholder, value in values.items():
        template = template.replace(placeholder, value)
    return template


def _split_blocks(template: str) -> tuple[str, list[tuple[str, str]]]:
    """The text before the first stack block, and each block by name, its trailing blank lines
    included."""
    preamble: list[str] = []
    blocks: list[tuple[str, list[str]]] = []
    for line in template.splitlines(keepends=True):
        marker = _BLOCK_MARKER.match(line)
        if marker is not None:
            if marker.group(1) not in STACK_BLOCKS:
                raise ValueError(f"the workflow names an unknown stack block {marker.group(1)!r}")
            blocks.append((marker.group(1), []))
        (blocks[-1][1] if blocks else preamble).append(line)
    return "".join(preamble), [(name, "".join(lines)) for name, lines in blocks]


def _ordered(stacks: frozenset[Stack]) -> list[Stack]:
    return [stack for stack in Stack if stack in stacks]


# --- Gather: what the fills read from the project --------------------------------------------


def read_test_facts(root: Path, stacks: frozenset[Stack], *, new_project: bool) -> SuiteFacts:
    """The facts of the project at `root`. A new project's coverage floor is the starting
    ratchet; an existing one's is what its last coverage report measured, else none."""
    tracked = _tracked_files(root)
    floor = NEW_PROJECT_COVERAGE_FLOOR if new_project else _measured_coverage(root)
    return SuiteFacts(stacks, _layout(tracked), _default_branch(root), floor)


def _layout(tracked: tuple[str, ...]) -> Layout:
    # Tests beside the source count only where there is no `tests/` tree; a project with no tests
    # yet starts mirrored, the layout the outer-loop directories already use.
    if any(path.startswith(TESTS_TREE) for path in tracked):
        return Layout.MIRRORED
    is_test = (_TEST_FILE.match(PurePosixPath(path).name) for path in tracked)
    return Layout.CO_LOCATED if any(is_test) else Layout.MIRRORED


def _measured_coverage(root: Path) -> int:
    """The report's root `line-rate` as a whole percentage, rounded down; 0, no floor yet, for no
    report or a rate that is not a fraction in [0, 1]. Decimal, since a float reads 0.29 as 28.
    A report declaring an encoding the parser cannot read (`ValueError`, `LookupError`) is no
    report either."""
    try:
        rate = Decimal(ElementTree.parse(root / COVERAGE_REPORT).getroot().get("line-rate", ""))
    except (OSError, ElementTree.ParseError, InvalidOperation, ValueError, LookupError):
        return 0
    return int(rate * 100) if rate.is_finite() and 0 <= rate <= 1 else 0


def _default_branch(root: Path) -> str:
    remote_head = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    return remote_head.split("/", 1)[1] if remote_head and "/" in remote_head else DEFAULT_BRANCH


def _tracked_files(root: Path) -> tuple[str, ...]:
    listing = _git(root, "ls-files")
    return tuple(listing.splitlines()) if listing else ()


def _git(root: Path, *args: str) -> str | None:
    """git's answer, or `None` when it has none (a failure, or git itself missing)."""
    try:
        result = run_git(root, *args)
    except GitUnavailableError:
        return None
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None


def _row(
    surface_id: str,
    path: str,
    template: str,
    *,
    placements: frozenset[Placement] = EVERY_PLACEMENT,
) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=Scope.COMMITTED,
        klass=Klass.ASSET,
        policy=Seed(path, f"{BASELINE}/{template}"),
        since=RELEASE,
        changed_in=RELEASE,
        capability=Capability.TESTS,
        placements=placements,
    )
