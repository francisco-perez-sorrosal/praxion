"""The `tests` capability of the project contract: the outer-loop test directories and the declared
test-dependency list a project that chose the capability carries.

`tests_surfaces()` is the one entry point. Every row is a `Seed` of an `asset`-class file copied
from `claude/project-baseline/tests/`, where each file already lives, so this module adds no
template of its own. A seed is judged by presence alone: the READMEs and the dependency list
are the project's to edit. An untouched copy of an earlier release's template still reads stale.

Three surfaces of the capability are no row here. The test and scheduled test-health workflows
hold values filled in per project (the full-suite command, the coverage floor) and the pinned hub
revision, so no seed could match a render byte for byte; they join the contract with the step
that pins that revision. The test-runner config is a `[tool.pytest.ini_options]` table appended to
a `pyproject.toml` only when the project has no pytest configuration anywhere, and only for a
Python stack: a row cannot say either, so it would read absent forever in a JavaScript project and,
applied over a project that configures pytest elsewhere, would write a second, conflicting table.
The `testing` block of the instruction file is a row of `_contract_blocks.py`.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from _project_surface import Capability, Klass, Scope, Seed, SurfaceSpec

BASELINE = "claude/project-baseline/tests"
RELEASE = "0.70.0"

# (id, path in the project, template under `BASELINE`)
SEEDED_FILES = (
    ("tests-acceptance-readme", "tests/acceptance/README.md", "acceptance-README.md"),
    ("tests-e2e-readme", "tests/e2e/README.md", "e2e-README.md"),
    ("tests-declared-deps", "tests/declared-deps.toml", "declared-deps.toml"),
)


def tests_surfaces() -> tuple[SurfaceSpec, ...]:
    return tuple(_row(*file) for file in SEEDED_FILES)


def _row(surface_id: str, path: str, template: str) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=Scope.COMMITTED,
        klass=Klass.ASSET,
        policy=Seed(path, f"{BASELINE}/{template}"),
        since=RELEASE,
        changed_in=RELEASE,
        capability=Capability.TESTS,
    )
