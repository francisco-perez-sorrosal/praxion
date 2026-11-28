"""The core file templates a project is brought to carry bytes that exist and read.

`claude/project-contract/templates/` holds the literal text Praxion writes into a managed
project: the ignore block, the attributes lines, the settings baseline and the `.ai-state/`
record skeletons. Each file bears a `.tmpl` suffix, so no template carries a live state file's
bare name. A template that is missing, empty, unparseable or ignores too
little would reach a project as a broken file, and nothing inside Praxion would show it,
because Praxion's own files were written by hand. So each template is read the way its
consumer reads it.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
TEMPLATES = REPO_ROOT / "claude" / "project-contract" / "templates"
RECORD = TEMPLATES / "record"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import check_state_ledgers  # noqa: E402

# The two logs are written by hooks as rows arrive; a template seeding a row would be
# indistinguishable from an observation, so these hold no bytes by design.
ROW_LOGS = ("observations.jsonl", "observations_summary.jsonl")
TEMPLATE_SUFFIX = ".tmpl"
TABLE_SKELETONS = (
    "DECISIONS_INDEX.md",
    "TECH_DEBT_LEDGER.md",
    "calibration_log.md",
    "CONSULT_LEDGER.md",
    "CONSULT_COSTS.md",
    "CONSULT_PRIORS.md",
)
TEXT_TEMPLATES = (
    "gitignore-block.txt",
    "gitattributes-lines.txt",
    "settings-baseline.json",
    "record/praxion_feedback/PENDING.md",
    *(f"record/{name}" for name in TABLE_SKELETONS),
)

# What a log rotation writes beside the active log: numbered archives, then the pre-numbering one.
ROTATION_ARCHIVES = (
    ".ai-state/observations.jsonl",
    ".ai-state/observations.jsonl.1",
    ".ai-state/observations.jsonl.2",
    ".ai-state/observations.jsonl.12",
)


@pytest.mark.parametrize("relative", TEXT_TEMPLATES)
def test_every_text_template_is_present_and_non_empty(relative):
    template = TEMPLATES / (relative + TEMPLATE_SUFFIX)

    assert template.is_file(), f"missing template {relative}"
    assert template.read_text(encoding="utf-8").strip(), f"empty template {relative}"


@pytest.mark.parametrize("name", ROW_LOGS)
def test_a_row_log_template_is_present_and_seeds_no_row(name):
    template = RECORD / (name + TEMPLATE_SUFFIX)

    assert template.is_file(), f"missing template record/{name}"
    assert template.read_bytes() == b"", f"record/{name} must not seed a row"


def test_the_settings_baseline_parses_and_names_edit_not_write():
    settings = json.loads(
        (TEMPLATES / ("settings-baseline.json" + TEMPLATE_SUFFIX)).read_text(encoding="utf-8")
    )

    assert settings["baseline"]["permissions"]["allow"] == ["Edit(.ai-work/**)"]
    assert settings["retired"]["permissions"]["allow"] == ["Write(.ai-work/**)"]


@pytest.mark.parametrize("name", TABLE_SKELETONS)
def test_a_table_skeleton_holds_only_header_rows_and_never_seeds_a_data_row(name):
    rows = [
        line
        for line in (RECORD / (name + TEMPLATE_SUFFIX)).read_text(encoding="utf-8").splitlines()
        if line[:1] == "|"
    ]

    followers = rows[1:] + [""]
    seeded = [
        row
        for row, follower in zip(rows, followers, strict=True)
        if not _is_separator(row) and not _is_separator(follower)
    ]
    assert not seeded, f"rows that are neither a header nor a separator: {seeded}"


def _is_separator(row: str) -> bool:
    cells = row.strip().strip("|").split("|")
    return bool(row.strip()) and all(cell.strip() and set(cell.strip()) == {"-"} for cell in cells)


def test_the_record_skeletons_pass_the_ledger_checker(tmp_path):
    shutil.copytree(
        RECORD,
        tmp_path / ".ai-state",
        # the checker reads the file names a project carries, so the suffix comes off
        copy_function=lambda src, dst: shutil.copy2(src, dst.removesuffix(TEMPLATE_SUFFIX)),
    )

    blocking = [
        f"{finding.kind} {finding.path}: {finding.message}"
        for finding in check_state_ledgers.run_checks(tmp_path)
        if finding.blocking
    ]

    assert not blocking, blocking


def test_the_gitignore_block_ignores_every_archive_a_rotation_writes(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text(
        (TEMPLATES / ("gitignore-block.txt" + TEMPLATE_SUFFIX)).read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    unignored = [
        path
        for path in ROTATION_ARCHIVES
        if subprocess.run(
            ["git", "-C", str(tmp_path), "check-ignore", "-q", path], check=False
        ).returncode
        != 0
    ]

    assert not unignored, f"a rotation writes these and the block does not ignore them: {unignored}"
