"""The contract history agrees with the past-release fixtures and with the generator that reads the
tags.

The history (`claude/project-contract/history.json`) is generated from release tags, which the
suite never reads (CI clones at depth 1): these tests hold the committed file to the fixtures
frozen from the same tags, to the contract's own rows, and the generator's reading to a release
tree small enough to write by hand.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_contract_history as generator  # noqa: E402
from _project_contract import load_contract  # noqa: E402
from _project_surface import EnsureLines, JsonEntries, SurfaceSpec  # noqa: E402
from build_fixtures import Release  # noqa: E402

FIXTURES = REPO_ROOT / "tests/acceptance/fixtures/past_releases"
HISTORY = json.loads(generator.HISTORY_PATH.read_text(encoding="utf-8"))
COVERED_ROWS = generator.covered_rows(load_contract(REPO_ROOT).surfaces)

# A version-only stamp names the release that stamped it, while its files were written by the
# older onboarding its summary names; any other shape's files come from the manifest's own tag.
ONBOARDED_BY = re.compile(r"^onboarded by v(\d+\.\d+\.\d+)")

PHASES_PROSE = """\
## §Phase 1 — ignore
```gitignore
# AI assistants
.ai-work/
tmp/
```
## §Phase 2 — record
- `.ai-state/calibration_log.md`
  ```markdown
  # Calibration
  ```
## §Phase 3 — attributes
```gitattributes
# Praxion drivers
.ai-state/x.jsonl merge=x
```
## §Phase 5 — settings
```json
{"env": {}}
```
The baseline is `Write(.ai-work/**)`.
"""


@pytest.mark.parametrize("shape", ["version-only-stamp", "no-stamp", "partial-onboarding"])
def test_each_past_release_fixture_holds_what_the_history_records_for_its_release(
    shape: str,
) -> None:
    disagreements, compared = _compare_fixture(shape)

    assert compared > 0, "no frozen file is covered by the history"
    assert disagreements == []


def test_the_history_keys_exactly_the_rows_whose_past_it_covers() -> None:
    assert set(HISTORY["surfaces"]) == {spec.id for spec in COVERED_ROWS}


def test_the_history_reads_both_older_fixture_releases_and_the_whole_range() -> None:
    releases = set(HISTORY["releases"])

    assert {"0.8.0", "0.9.0", "0.60.0", "0.65.1", "0.69.0"} <= releases
    assert HISTORY["schema"] == generator.HISTORY_SCHEMA


def test_a_releases_prose_becomes_the_history_of_each_row_it_names(tmp_path: Path) -> None:
    release = _release_with_prose(tmp_path, PHASES_PROSE)

    history, _ = generator.read_history([release], COVERED_ROWS)

    recorded = {
        surface: by_release["9.9.9"]
        for surface, by_release in history["surfaces"].items()
        if by_release
    }
    assert recorded == {
        "gitignore": {"block_id": "AI assistants", "lines": [".ai-work/", "tmp/"]},
        "gitattributes": {
            "block_id": "Praxion drivers",
            "lines": [".ai-state/x.jsonl merge=x"],
        },
        "settings": {"entries": ["Write(.ai-work/**)"]},
        "calibration-log": {"sha256": hashlib.sha256(b"# Calibration\n").hexdigest()},
    }


def test_a_row_the_release_shipped_no_template_for_is_reported_and_not_recorded(
    tmp_path: Path,
) -> None:
    release = _release_with_prose(tmp_path, PHASES_PROSE)

    history, gaps = generator.read_history([release], COVERED_ROWS)

    reported = {gap.surface for gap in gaps}
    assert {"consult-ledger", "principles"} <= reported
    assert history["surfaces"]["consult-ledger"] == {}


def test_a_capabilitys_own_ignore_block_does_not_inherit_the_core_block_past(
    tmp_path: Path,
) -> None:
    release = _release_with_prose(tmp_path, PHASES_PROSE)

    history, gaps = generator.read_history([release], COVERED_ROWS)

    assert history["surfaces"]["ml-checkpoint-gitignore"] == {}
    assert "ml-checkpoint-gitignore" in {gap.surface for gap in gaps}


def test_a_capabilitys_own_settings_entries_do_not_inherit_the_settings_baseline_past(
    tmp_path: Path,
) -> None:
    release = _release_with_prose(tmp_path, PHASES_PROSE)

    history, gaps = generator.read_history([release], COVERED_ROWS)

    assert history["surfaces"]["obsidian-settings-deny"] == {}
    assert "obsidian-settings-deny" in {gap.surface for gap in gaps}


def test_a_release_whose_prose_lacks_a_phase_is_reported_for_every_row_that_reads_it(
    tmp_path: Path,
) -> None:
    release = _release_with_prose(tmp_path, "## §Phase 1 — ignore\nno fence\n")

    _, gaps = generator.read_history([release], COVERED_ROWS)

    assert {"gitignore", "gitattributes", "settings"} <= {gap.surface for gap in gaps}


@pytest.mark.parametrize("shape", ["version-only-stamp", "no-stamp", "partial-onboarding"])
def test_each_past_release_fixtures_commit_gate_is_the_one_the_history_records(
    shape: str,
) -> None:
    directory = FIXTURES / shape
    manifest = json.loads((directory / "MANIFEST.json").read_text(encoding="utf-8"))
    frozen = hashlib.sha256((directory / "hooks/pre-commit").read_bytes()).hexdigest()

    recorded = HISTORY["hooks"]["pre-commit"][_onboarding_release(manifest)]

    assert recorded == frozen


def test_the_history_records_a_commit_gate_for_every_release_it_reads() -> None:
    assert set(HISTORY["hooks"]["pre-commit"]) == set(HISTORY["releases"])


def test_a_release_with_an_installer_has_the_gate_it_installed_recorded(tmp_path: Path) -> None:
    release = _release_with_installer(tmp_path, "#!/bin/sh\necho gate\n")

    hooks, gaps = generator.read_hook_history([release])

    assert hooks == {"pre-commit": {"9.9.9": hashlib.sha256(b"#!/bin/sh\necho gate\n").hexdigest()}}
    assert gaps == []


def test_a_release_without_an_installer_has_its_phase_four_script_recorded(tmp_path: Path) -> None:
    script = "#!/usr/bin/env bash\necho gate"
    release = _release_with_prose(tmp_path, f"## §Phase 4 — hooks\n```bash\n{script}\n```\n")

    hooks, _ = generator.read_hook_history([release])

    assert hooks["pre-commit"]["9.9.9"] == hashlib.sha256(f"{script}\n".encode()).hexdigest()


def test_a_gate_that_names_the_machine_it_was_written_on_is_reported_and_not_recorded(
    tmp_path: Path,
) -> None:
    release = _release_with_installer(tmp_path, f"#!/bin/sh\necho {tmp_path}\n")

    hooks, gaps = generator.read_hook_history([release])

    assert hooks == {"pre-commit": {}}
    assert [gap.surface for gap in gaps] == ["hook-pre-commit"]


def _release_with_installer(root: Path, gate: str) -> Release:
    """A release tree whose installer leaves `gate` in the repository's pre-commit slot."""
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "install_git_hooks.py").write_text(
        "import pathlib, sys\n"
        "repo = pathlib.Path(sys.argv[sys.argv.index('--repo-root') + 1])\n"
        f"(repo / '.git/hooks/pre-commit').write_text({gate!r})\n",
        encoding="utf-8",
    )
    return Release("v9.9.9", root)


def _release_with_prose(root: Path, prose: str) -> Release:
    references = root / "skills/onboard-project/references"
    references.mkdir(parents=True)
    (references / "phases-core.md").write_text(prose, encoding="utf-8")
    return Release("v9.9.9", root)


def _compare_fixture(shape: str) -> tuple[list[str], int]:
    """The covered rows whose frozen file the history does not explain, and how many rows were
    compared at all (a row the fixture lacks is not compared)."""
    directory = FIXTURES / shape
    manifest = json.loads((directory / "MANIFEST.json").read_text(encoding="utf-8"))
    onboarded_by = _onboarding_release(manifest)
    stamped_by = manifest["tag"].removeprefix("v")
    disagreements: list[str] = []
    compared = 0
    for spec in COVERED_ROWS:
        by_release = HISTORY["surfaces"][spec.id]
        onboarded = by_release.get(onboarded_by)
        frozen = _frozen_reading(spec, directory, manifest)
        if onboarded is None or frozen is None:
            continue
        compared += 1
        if not _explains(frozen, onboarded, by_release.get(stamped_by, onboarded)):
            disagreements.append(f"{spec.id}: frozen {frozen} but history {onboarded}")
    return disagreements, compared


def _explains(frozen: dict[str, Any], onboarded: dict[str, Any], stamped: dict[str, Any]) -> bool:
    """A file holds what the release that wrote it recorded. The one shape that was later pins-
    upgraded may also carry elements its stamping release's own script added to a shared file, so
    there the frozen elements need only come from one of the two releases."""
    if "sha256" in frozen or onboarded == stamped:
        return frozen == onboarded
    key = "lines" if "lines" in frozen else "entries"
    return set(frozen[key]) <= set(onboarded[key]) | set(stamped[key])


def _onboarding_release(manifest: dict[str, Any]) -> str:
    named = ONBOARDED_BY.match(manifest["summary"])
    return named.group(1) if named else manifest["tag"].removeprefix("v")


def _frozen_reading(
    spec: SurfaceSpec, directory: Path, manifest: dict[str, Any]
) -> dict[str, Any] | None:
    """What the fixture's file for `spec` holds, in the shape the history records; `None` when the
    fixture has no such file or its shared file holds no such block."""
    frozen_path = directory / "project" / spec.policy.path
    key = f"project/{spec.policy.path}"
    if key not in manifest["files"]:
        return None
    policy = spec.policy
    if isinstance(policy, EnsureLines):
        lines = _block_lines(frozen_path.read_text(encoding="utf-8"), policy.block_id)
        return None if lines is None else {"block_id": policy.block_id, "lines": lines}
    if isinstance(policy, JsonEntries):
        return {"entries": _entries_at(json.loads(frozen_path.read_text()), policy.pointer)}
    return {"sha256": manifest["files"][key]}


def _block_lines(text: str, block_id: str) -> list[str] | None:
    lines = text.splitlines()
    if f"# {block_id}" not in lines:
        return None
    return [line for line in lines[lines.index(f"# {block_id}") + 1 :] if line.strip()]


def _entries_at(document: dict[str, Any], pointer: str) -> list[str]:
    node: Any = document
    for key in pointer.strip("/").split("/"):
        node = node.get(key, []) if isinstance(node, dict) else []
    return node


def test_the_committed_history_is_what_the_generator_renders() -> None:
    text = generator.HISTORY_PATH.read_text(encoding="utf-8")

    assert generator.render_history(json.loads(text)) == text
