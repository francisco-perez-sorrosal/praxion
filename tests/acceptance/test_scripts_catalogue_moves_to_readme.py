"""The scripts catalogue moves whole to `scripts/README.md`, and the guide keeps an index.

Every entry of the catalogue the guide held at the base commit is a line of the README byte for
byte, in base order, or split in full by the coverage record; the guide keeps its title and
opening line, guidance and one index line per README entry (name, purpose, and for a script the
agents are shown running, its usage shape), and its closing sections. No current document still
sends a reader to the guide for catalogue text.
"""

from __future__ import annotations

import re

from tests.acceptance.drivers.scripts_catalogue import (
    GUIDE,
    README,
    REPO_ROOT,
    base_entries,
    coverage_records,
    description_of,
    guidance_before_index,
    head_of,
    index_lines,
    readme_entries,
    readme_lines,
    scripts_shown_running,
    shows_usage,
    tracked_files,
)

# An index line may be its entry word for word only when the entry is this short.
SHORT_ENTRY_BYTES = 300
CATALOGUE_WORDS = re.compile(
    r"catalog|Available Scripts|\bentr(?:y|ies)\b|\brows?\b|\blisted\b", re.I
)
DATED_PATH = re.compile(r"\d{4}-\d{2}-\d{2}")
DATED_RECORDS = ("CHANGELOG.md", "docs/independent-analysis/", "tests/", ".ai-work/")


# -- The move is lossless ---------------------------------------------------------------------


def _entries_neither_in_the_readme_nor_split() -> list[str]:
    lines = set(readme_lines())
    missing = [entry for entry in base_entries() if entry not in lines]
    if not (REPO_ROOT / README).is_file() or not missing:
        return [head_of(entry) for entry in missing]
    records = coverage_records()
    return [head_of(entry) for entry in missing if head_of(entry) not in records]


def _whole_entries_out_of_base_order() -> list[str]:
    position = {line: number for number, line in enumerate(readme_lines())}
    kept = [entry for entry in base_entries() if entry in position]
    return [
        head_of(later)
        for earlier, later in zip(kept, kept[1:], strict=False)
        if position[later] < position[earlier]
    ]


def test_every_base_catalogue_entry_is_a_readme_line_or_split_by_the_coverage_record():
    assert _entries_neither_in_the_readme_nor_split() == []


def test_the_readme_keeps_the_entries_it_holds_whole_in_base_order():
    assert (REPO_ROOT / README).is_file(), f"{README} does not exist"
    assert _whole_entries_out_of_base_order() == []


def _index_lines_that_are_long_entries() -> list[str]:
    entries = set(base_entries())
    return [
        head_of(line)
        for line in index_lines()
        if line in entries and len(line.encode("utf-8")) > SHORT_ENTRY_BYTES
    ]


def test_the_guide_no_longer_carries_the_catalogue_entries():
    assert _index_lines_that_are_long_entries() == []


# -- One index line per entry, both ways ------------------------------------------------------


def _readme_heads() -> list[str]:
    return [head_of(entry) for entry in readme_entries()]


def _index_heads() -> list[str]:
    return [head_of(line) for line in index_lines()]


def test_the_readme_holds_catalogue_entries():
    assert _readme_heads(), f"{README} holds no catalogue entry"


def test_every_readme_entry_has_an_index_line():
    index = set(_index_heads())

    assert _readme_heads(), f"{README} holds no catalogue entry"
    assert [head for head in _readme_heads() if head not in index] == []


def test_no_two_index_lines_name_one_entry():
    heads = _index_heads()

    assert sorted({head for head in heads if heads.count(head) > 1}) == []


def test_every_index_line_names_a_readme_entry():
    entries = set(_readme_heads())

    assert [line[:120] for line in index_lines() if head_of(line) not in entries] == []


# -- An index line says enough to act on ------------------------------------------------------


def _index_lines_without_a_purpose() -> list[str]:
    return [
        head_of(line)
        for line in index_lines()
        if len(re.findall(r"[A-Za-z]{2,}", description_of(line))) < 2
    ]


def _scripts_shown_running_without_a_usage_shape() -> list[str]:
    by_name = {
        name: line for line in index_lines() for name in re.findall(r"`([^`]+)`", head_of(line))
    }
    return [
        name
        for name in scripts_shown_running()
        if name not in by_name or not shows_usage(by_name[name], name)
    ]


def test_every_index_line_gives_a_purpose():
    assert index_lines(), f"{GUIDE} holds no index line"
    assert _index_lines_without_a_purpose() == []


def test_every_script_the_agents_are_shown_running_has_its_usage_shape_on_its_index_line():
    assert scripts_shown_running(), "no catalogued script is shown running anywhere"
    assert _scripts_shown_running_without_a_usage_shape() == []


def test_the_guidance_before_the_index_says_where_the_catalogue_lives():
    assert "README.md" in guidance_before_index(), guidance_before_index()


def test_the_guidance_says_to_read_the_entry_or_docstring_before_running_or_changing_a_script():
    guidance = guidance_before_index()

    assert re.search(r"docstring", guidance, re.I), guidance
    assert re.search(r"\bbefore\b", guidance, re.I), guidance
    assert re.search(r"\brun", guidance, re.I), guidance
    assert re.search(r"\b(chang|edit|modif)", guidance, re.I), guidance


def test_the_guidance_says_how_to_reach_one_entry_without_reading_the_whole_catalogue():
    guidance = guidance_before_index()

    assert re.search(r"\b(grep|rg|search|find|Grep)\b", guidance), guidance


# -- Pointers follow the catalogue ------------------------------------------------------------


def _is_current_text(path: str) -> bool:
    if path in (GUIDE, README) or path.startswith(DATED_RECORDS) or DATED_PATH.search(path):
        return False
    if path.startswith(".ai-state/"):
        return path == ".ai-state/DESIGN.md"
    return not path.rsplit("/", 1)[-1].startswith("test_")


def _pointers_to_the_guide_for_catalogue_text() -> list[str]:
    found = []
    for path in filter(_is_current_text, tracked_files()):
        try:
            text = (REPO_ROOT / path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found.extend(
            f"{path}:{number}: {line.strip()[:160]}"
            for number, line in enumerate(text.splitlines(), start=1)
            if GUIDE in line and CATALOGUE_WORDS.search(line) and "README" not in line
        )
    return found


def test_no_current_document_sends_a_reader_to_the_guide_for_catalogue_text():
    assert _pointers_to_the_guide_for_catalogue_text() == []
