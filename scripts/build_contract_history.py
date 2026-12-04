"""Write `claude/project-contract/history.json`: what each release's onboarding gave a project.

Praxion-only and run by hand, never shipped to a managed project and never at collection: it
reads git history, which the suite must not (CI clones at depth 1). From a checkout holding the
release tags:

    python3 scripts/build_contract_history.py

A past onboarding was model-executed skill prose, so a release's templates live in fences of its
own prose or in files of its own tree. The generator `git archive`s each release and reads those
sources through the same extractors that froze the past-release fixtures
(`tests/acceptance/fixtures/past_releases/build_fixtures.py`), so a fixture and the history it is
checked against come from one reading of the tags. The tags read are `v0.8.0` and `v0.9.0`, which
the older fixtures were built by, and every release from `v0.60.0` to `v0.69.0`.

The history is keyed by the contract's surface ids, then by release. It covers the rows whose
past is a template or an element set:

    Seed, ManagedHeader   {"sha256": ...}                   the template's bytes
    EnsureLines           {"block_id": ..., "lines": [...]} the heading and lines the block held
    JsonEntries           {"entries": [...]}                the entries the release wrote

Those rows are the seeds, the ledger headers, the gitignore and gitattributes lines and the
settings entries.

Links, the merge driver and the instruction-file blocks have no history here, and the blocks
keep theirs in `block-history.json`. A release that shipped no template for a covered row is
reported on stderr, not recorded. Only a row that is untouched can be told from its template's
hash: rows a project appends below a header are the project's own.

The commit gate has a history of its own under `hooks`, keyed by hook name, then release, holding
the sha256 of the file the release's onboarding put in `.git/hooks/`: every release's hook
resolved the plugin when it ran, so those bytes hold no machine path and an upgrade can tell
Praxion's own old gate from a hook the team wrote. A hook that does hold the scratch path would
match no project, so it is reported and not recorded.

It is Praxion-only, so deliberately not executable: the installer links only executable scripts
onto `PATH`. Its tests are in `tests/test_contract_history.py`.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CHECKOUT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CHECKOUT / "scripts"))
sys.path.insert(0, str(CHECKOUT / "tests/acceptance/fixtures/past_releases"))

from _contract_core import RECORD_TEMPLATES, commented_block  # noqa: E402
from _project_contract import load_contract  # noqa: E402
from _project_surface import (  # noqa: E402
    EnsureLines,
    JsonEntries,
    ManagedHeader,
    Seed,
    SurfaceSpec,
)
from build_fixtures import (  # noqa: E402
    ExtractionError,
    Release,
    add_hooks,
    first_fence,
    git_env,
    run,
    section,
    skeleton_files,
    unpack,
)

HISTORY_PATH = CHECKOUT / "claude/project-contract/history.json"
HISTORY_SCHEMA = 1

# The tags read: the two releases the older fixtures were built by (the no-stamp shape and the
# onboarding of the version-only stamp), then every release from the first to the last of the
# range the contract answers for.
FIXTURE_ORIGIN_TAGS = ("v0.8.0", "v0.9.0")
FIRST_RANGE_TAG = "v0.60.0"
LAST_RANGE_TAG = "v0.69.0"

# Where a release's prose put the lines of each `EnsureLines` row: (phase heading, fence language).
# Keyed by row, not by path: a capability's own ignore block shares the core block's file and has
# no fence in any past prose, so it has no past.
PROSE_FENCES = {
    "gitignore": ("Phase 1", "gitignore"),
    "gitattributes": ("Phase 3", "gitattributes"),
}
# The one `JsonEntries` row a release's prose gave a baseline for; a capability's own entries
# (the Obsidian deny list) are in no past release's settings fence, so they have no past.
SETTINGS_ROW = "settings"
SETTINGS_PHASE = "Phase 5"
# The permission the prose of a release names without putting it in the settings fence.
PROSE_PERMISSION = "Write(.ai-work/**)"

COVERED_POLICIES = (Seed, ManagedHeader, EnsureLines, JsonEntries)

# The hooks with a history: the commit gate is the one slot every release filled with Praxion's
# own text and the one a project's team may also have written.
HOOKS_WITH_HISTORY = ("pre-commit",)


@dataclass(frozen=True)
class Gap:
    """A release that left no history for a covered row, and why."""

    release: str
    surface: str
    reason: str


def main() -> None:
    rows = covered_rows(load_contract(CHECKOUT).surfaces)
    with tempfile.TemporaryDirectory() as scratch_name:
        scratch = Path(scratch_name).resolve()
        releases = [unpack(tag, scratch) for tag in tags_to_read()]
        history, gaps = read_history(releases, rows)
        history["hooks"], hook_gaps = read_hook_history(releases)
    gaps.extend(hook_gaps)
    HISTORY_PATH.write_text(render_history(history), encoding="utf-8")
    print(f"wrote {HISTORY_PATH.relative_to(CHECKOUT)}: {len(rows)} rows, {len(releases)} releases")
    for gap in gaps:
        print(f"no history: {gap.release} {gap.surface}: {gap.reason}", file=sys.stderr)


def tags_to_read() -> list[str]:
    listing = subprocess.run(
        ["git", "tag", "--sort=version:refname"],
        cwd=CHECKOUT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    in_range = listing[listing.index(FIRST_RANGE_TAG) : listing.index(LAST_RANGE_TAG) + 1]
    return [*FIXTURE_ORIGIN_TAGS, *in_range]


def covered_rows(surfaces: Sequence[SurfaceSpec]) -> tuple[SurfaceSpec, ...]:
    return tuple(spec for spec in surfaces if isinstance(spec.policy, COVERED_POLICIES))


def read_history(
    releases: Sequence[Release], rows: Sequence[SurfaceSpec]
) -> tuple[dict[str, Any], list[Gap]]:
    surfaces: dict[str, dict[str, Any]] = {spec.id: {} for spec in rows}
    gaps: list[Gap] = []
    for release in releases:
        for spec in rows:
            try:
                surfaces[spec.id][release.version] = read_row(release, spec)
            except ExtractionError as missing:
                gaps.append(Gap(release.version, spec.id, str(missing)))
    history = {
        "schema": HISTORY_SCHEMA,
        "releases": [release.version for release in releases],
        "surfaces": surfaces,
    }
    return history, gaps


def read_hook_history(
    releases: Sequence[Release],
) -> tuple[dict[str, dict[str, str]], list[Gap]]:
    """The digest of each hook in `HOOKS_WITH_HISTORY` as each release's onboarding left it."""
    hooks: dict[str, dict[str, str]] = {name: {} for name in HOOKS_WITH_HISTORY}
    gaps: list[Gap] = []
    for release in releases:
        for name in HOOKS_WITH_HISTORY:
            try:
                hooks[name][release.version] = hashlib.sha256(
                    onboarded_hook(release, name)
                ).hexdigest()
            except ExtractionError as missing:
                gaps.append(Gap(release.version, f"hook-{name}", str(missing)))
    return hooks, gaps


def onboarded_hook(release: Release, name: str) -> bytes:
    """The bytes `release` left in `.git/hooks/<name>` of a scratch repository, written by the
    fixture builder's own `add_hooks` so a fixture and this history share one reading."""
    with tempfile.TemporaryDirectory() as scratch_name:
        scratch = Path(scratch_name).resolve()
        repository = scratch / "repository"
        repository.mkdir()
        env = git_env(scratch / "home")
        run("git", "init", "-q", cwd=repository, env=env)
        add_hooks(release, repository, env)
        hook = (repository / ".git/hooks" / name).read_bytes()
    if str(scratch).encode() in hook or str(release.tree).encode() in hook:
        raise ExtractionError(f"{release.tag} {name} names the machine it was written on")
    return hook


def render_history(history: dict[str, Any]) -> str:
    return json.dumps(history, indent=2, ensure_ascii=False) + "\n"


def read_row(release: Release, spec: SurfaceSpec) -> dict[str, Any]:
    policy = spec.policy
    match policy:
        case Seed() | ManagedHeader():
            return {"sha256": hashlib.sha256(template_bytes(release, policy)).hexdigest()}
        case EnsureLines():
            block_id, lines = commented_block(prose_block(release, spec.id))
            return {"block_id": block_id, "lines": list(lines)}
        case JsonEntries():
            return {"entries": settings_entries(release, spec.id)}
        case _:
            raise TypeError(f"{type(policy).__name__} has no history reader")


def template_bytes(release: Release, policy: Seed | ManagedHeader) -> bytes:
    """A record file comes from the skeleton its Phase 2 prose names; any other seed is a file of
    the release's own tree, read at the path the current row names."""
    if policy.template.startswith(RECORD_TEMPLATES):
        skeletons = skeleton_files(section(release.phases, "Phase 2"))
        if policy.path not in skeletons:
            raise ExtractionError(f"{release.tag} Phase 2 names no skeleton for {policy.path}")
        return skeletons[policy.path].encode("utf-8")
    shipped = release.tree / policy.template
    if not shipped.is_file():
        raise ExtractionError(f"{release.tag} has no {policy.template}")
    return shipped.read_bytes()


def prose_block(release: Release, surface_id: str) -> str:
    if surface_id not in PROSE_FENCES:
        raise ExtractionError(f"{release.tag} prose holds no block for {surface_id}")
    phase, language = PROSE_FENCES[surface_id]
    return first_fence(section(release.phases, phase), language, surface_id)


def settings_entries(release: Release, surface_id: str) -> list[str]:
    if surface_id != SETTINGS_ROW:
        raise ExtractionError(f"{release.tag} prose holds no settings baseline for {surface_id}")
    phase_five = section(release.phases, SETTINGS_PHASE)
    first_fence(phase_five, "json", "the settings baseline")
    return [PROSE_PERMISSION] if PROSE_PERMISSION in phase_five else []


if __name__ == "__main__":
    main()
