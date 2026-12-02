"""The dedupe moves each script's statements from the README into its docstring, on record.

Every entry the dedupe reduces has a committed coverage record that splits the entry's base
text into consecutive parts, each carried (by a named file and a verbatim passage), kept, or
superseded. Afterwards the README holds one pointer per script plus text that spans several
scripts or is recorded as kept. These checks read the record and the README only: whether each
quoted passage existed at the commit that landed the record is judged against that commit.
"""

from __future__ import annotations

import re

from tests.acceptance.drivers.scripts_catalogue import (
    README,
    REPO_ROOT,
    base_heads,
    base_script_names,
    coverage_records,
    entry_by_head,
    head_of,
    joins_back,
    names_in,
    read,
    readme_entries,
    tracked_files,
)

DISPOSITIONS = {"carried", "kept", "superseded"}
ORIGINS = {"added", "existing"}
KEPT_REASONS = {"spans-scripts", "line-ceiling"}
# A part this long cannot stay in the README by coincidence with cross-script text.
DISTINCT_PART = 40
_PATH_SPAN = re.compile(r"`([^`]+)`|\]\(([^)]+)\)")


def _fold(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# -- Every statement the README loses has a recorded home ------------------------------------


def _records_that_do_not_give_their_entry_back() -> list[str]:
    entries = entry_by_head()
    return [
        head
        for head, record in coverage_records().items()
        if head not in entries
        or not joins_back([part.text for part in record.parts], entries[head])
    ]


def _parts_without_their_named_home() -> list[str]:
    return [
        f"{head}: {part.disposition}: {part.text[:80]}"
        for head, record in coverage_records().items()
        for part in record.parts
        if not _names_its_home(part)
    ]


def _names_its_home(part) -> bool:
    if part.disposition == "carried":
        return bool(part.file and part.passage) and part.origin in ORIGINS
    if part.disposition == "superseded":
        return bool(part.file and part.passage)
    return part.disposition == "kept" and part.reason in KEPT_REASONS


def _records_outside_the_repository() -> list[str]:
    tracked = set(tracked_files())
    return [
        record.location
        for record in coverage_records().values()
        if record.location not in tracked or record.location.startswith(".ai-work/")
    ]


def test_every_coverage_record_splits_its_base_entry_in_full():
    assert _records_that_do_not_give_their_entry_back() == []


def test_every_part_has_exactly_one_disposition_naming_its_home():
    assert _parts_without_their_named_home() == []


def test_the_coverage_record_is_kept_in_the_repository():
    assert _records_outside_the_repository() == []


# -- After the dedupe the README holds pointers and cross-script text ------------------------


def _single_script_entries_without_a_record() -> list[str]:
    records = coverage_records()
    return [head for head in base_heads() if len(names_in(head)) == 1 and head not in records]


def _names_resolving(item: str, name: str) -> bool:
    for code, link in _PATH_SPAN.findall(item):
        candidate = (code or link).strip()
        if name.rstrip("/") not in candidate:
            continue
        if any((base / candidate).exists() for base in (REPO_ROOT, REPO_ROOT / "scripts")):
            return True
    return False


def _scripts_without_exactly_one_pointer() -> list[str]:
    items = readme_entries()
    missing = []
    for name in base_script_names():
        pointing = [item for item in items if f"`{name}`" in head_of(item)]
        if len(pointing) != 1 or not _names_resolving(pointing[0], name):
            missing.append(name)
    return missing


def _carried_or_superseded_parts_still_in_the_readme() -> list[str]:
    readme = _fold(read(README) or "")
    return [
        f"{head}: {part.text[:80]}"
        for head, record in coverage_records().items()
        for part in record.parts
        if part.disposition in {"carried", "superseded"}
        and len(part.text) >= DISTINCT_PART
        and _fold(part.text) in readme
    ]


def _carried_parts_outside_their_scripts() -> list[str]:
    return [
        f"{head}: {part.file}"
        for head, record in coverage_records().items()
        for part in record.parts
        if part.disposition == "carried"
        and not any(name.rstrip("/") in (part.file or "") for name in names_in(head))
    ]


def test_every_entry_about_one_script_is_reduced_through_a_coverage_record():
    assert _single_script_entries_without_a_record() == []


def test_the_readme_holds_one_pointer_per_script_naming_the_file_that_carries_it():
    assert (REPO_ROOT / README).is_file(), f"{README} does not exist"
    assert _scripts_without_exactly_one_pointer() == []


def test_the_readme_no_longer_holds_a_statement_the_record_says_moved():
    assert _carried_or_superseded_parts_still_in_the_readme() == []


def test_a_carried_statement_lands_in_the_file_of_a_script_its_entry_names():
    assert _carried_parts_outside_their_scripts() == []
