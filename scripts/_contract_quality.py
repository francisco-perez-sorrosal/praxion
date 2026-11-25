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

Which stack a project has is not yet part of what selects rows (`Answers` carries capabilities,
not stacks), so `load_contract` brings in the universal rows alone; a stack's rows join when the
selection can name the stack.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
from collections.abc import Iterable

from _project_surface import Capability, CreateIfAbsent, Klass, Scope, SurfaceSpec

PROJECT_BASELINE = "claude/project-baseline"
TYPESCRIPT_ASSETS = "skills/typescript-development/assets"
RUST_ASSETS = "skills/rust-development/assets"
RELEASE = "0.70.0"


class Stack(enum.Enum):
    RUST = "rust"
    JS_TS = "js-ts"
    JS_TS_FRAMEWORK = "js-ts-framework"


# (id, path in the project, template under the plugin)
UNIVERSAL_FILES = (("quality-editorconfig", ".editorconfig", f"{PROJECT_BASELINE}/editorconfig"),)
TYPESCRIPT_CONFIG = ("quality-tsconfig", "tsconfig.json", f"{TYPESCRIPT_ASSETS}/tsconfig.json")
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
        (*UNIVERSAL_FILES, *(file for stack in stacks for file in STACK_FILES[stack]))
    )
    return tuple(_row(*file) for file in files)


def _row(surface_id: str, path: str, template: str) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=Scope.COMMITTED,
        klass=Klass.ASSET,
        policy=CreateIfAbsent(path, template),
        since=RELEASE,
        changed_in=RELEASE,
        capability=Capability.QUALITY,
    )
