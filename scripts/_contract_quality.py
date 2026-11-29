"""The `quality` capability of the project contract: the editor, lint, format and type-check
baselines a project that chose the capability carries.

`quality_surfaces(stacks)` is the one entry point. Every row is a `CreateIfAbsent` of class
`asset`, copied whole from the baseline each file already lives in (`claude/project-baseline/`
and the language skills' `assets/`), so this module adds no template of its own. A different
file in the place is the project's own: it reads `foreign` and is never overwritten.

The stack is the render parameter. The universal rows apply to every project that chose the
capability; a stack adds the rows of its own files, and a stack's name is the only thing that
selects them, so a Rust project is never offered `biome.json`. The two JS/TS shapes differ in the
files they get, as the language skill's Biome-or-ESLint rule says: a framework project takes
ESLint with Prettier where any other takes Biome.

Surfaces of the capability that are no row here, each for a reason a row cannot say:

- The Python lint, format and type-check baselines are tables appended to the project's own
  `pyproject.toml`, and the Rust lint policy a `[lints]` table appended to its `Cargo.toml`: a row
  names a whole file, never a table inside the project's manifest.
- The pre-commit config, the contributing guide and the dependency-scanning config are filled in
  per project (the hook blocks of the stacks it has, its commands, the directories of its
  manifests), so no seed could match a render byte for byte.

`Stack` is the one vocabulary of the stacks a project has, read by `detect_stacks(root)` from its
manifests; the `tests` capability keys its workflows and its test commands by the same values.
`load_contract` brings in every stack's rows and `stack_conditions()` names the stacks that select
each, so the contract keeps a stack's rows only for a project that has the stack.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from _project_surface import Capability, CreateIfAbsent, Klass, Scope, SurfaceSpec

PROJECT_BASELINE = "claude/project-baseline"
TYPESCRIPT_ASSETS = "skills/typescript-development/assets"
RUST_ASSETS = "skills/rust-development/assets"
RELEASE = "0.70.0"
# Rows whose template bytes changed after `RELEASE` was tagged: id -> the release that changed them.
CHANGED_IN = {"quality-biome": "0.71.0", "quality-eslint": "0.71.0"}


class Stack(enum.Enum):
    PYTHON = "python"
    JS_TS = "js-ts"
    JS_TS_FRAMEWORK = "js-ts-framework"
    RUST = "rust"
    GO = "go"


# The manifests that show a stack; `package.json` shows one of the two JS/TS shapes.
STACK_MARKERS: Mapping[Stack, tuple[str, ...]] = {
    Stack.PYTHON: ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt"),
    Stack.RUST: ("Cargo.toml",),
    Stack.GO: ("go.mod",),
}
JS_MANIFEST = "package.json"
# Frameworks whose ESLint plugins have no Biome equivalent.
FRAMEWORK_DEPENDENCIES = frozenset({"react", "vue", "next"})
_DEPENDENCY_TABLES = ("dependencies", "devDependencies", "peerDependencies")


# (id, path in the project, template under the plugin)
UNIVERSAL_FILES = (("quality-editorconfig", ".editorconfig", f"{PROJECT_BASELINE}/editorconfig"),)
TYPESCRIPT_CONFIG = ("quality-tsconfig", "tsconfig.json", f"{TYPESCRIPT_ASSETS}/tsconfig.json")
# Python and Go have no file here: each configures its tools inside its own manifest.
STACK_FILES: dict[Stack, tuple[tuple[str, str, str], ...]] = {
    Stack.RUST: (
        ("quality-rustfmt", "rustfmt.toml", f"{RUST_ASSETS}/rustfmt.toml"),
        ("quality-rust-toolchain", "rust-toolchain.toml", f"{RUST_ASSETS}/rust-toolchain.toml"),
    ),
    Stack.JS_TS: (
        ("quality-biome", "biome.json", f"{TYPESCRIPT_ASSETS}/biome.json"),
        TYPESCRIPT_CONFIG,
    ),
    Stack.JS_TS_FRAMEWORK: (
        ("quality-eslint", "eslint.config.mjs", f"{TYPESCRIPT_ASSETS}/eslint.config.mjs"),
        ("quality-prettier", ".prettierrc.json", f"{TYPESCRIPT_ASSETS}/prettierrc.json"),
        TYPESCRIPT_CONFIG,
    ),
}


def quality_surfaces(stacks: Iterable[Stack] = ()) -> tuple[SurfaceSpec, ...]:
    """The universal rows, then the rows of each stack in `stacks`; a file two stacks share is
    one row."""
    files = dict.fromkeys(
        (*UNIVERSAL_FILES, *(file for stack in stacks for file in STACK_FILES.get(stack, ())))
    )
    return tuple(_row(*file) for file in files)


def stack_conditions() -> Mapping[str, frozenset[Stack]]:
    """Each stack row's id and the stacks that select it."""
    owners: dict[str, set[Stack]] = {}
    for stack, files in STACK_FILES.items():
        for surface_id, _, _ in files:
            owners.setdefault(surface_id, set()).add(stack)
    return {surface_id: frozenset(stacks) for surface_id, stacks in owners.items()}


def detect_stacks(root: Path) -> frozenset[Stack]:
    """The stacks the manifests at `root` show."""
    found = {
        stack
        for stack, markers in STACK_MARKERS.items()
        if any((root / marker).is_file() for marker in markers)
    }
    manifest = root / JS_MANIFEST
    if manifest.is_file():
        found.add(Stack.JS_TS_FRAMEWORK if _names_a_framework(manifest) else Stack.JS_TS)
    return frozenset(found)


def _names_a_framework(manifest: Path) -> bool:
    # A `package.json` no JSON reader accepts shows no framework: the project is still JS/TS, and
    # it gets the plain shape, which needs no plugin its dependencies might lack.
    try:
        document = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(document, dict):
        return False
    tables = (document.get(name) for name in _DEPENDENCY_TABLES)
    return any(
        isinstance(table, dict) and FRAMEWORK_DEPENDENCIES & table.keys() for table in tables
    )


def _row(surface_id: str, path: str, template: str) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=Scope.COMMITTED,
        klass=Klass.ASSET,
        policy=CreateIfAbsent(path, template),
        since=RELEASE,
        changed_in=CHANGED_IN.get(surface_id, RELEASE),
        capability=Capability.QUALITY,
    )
