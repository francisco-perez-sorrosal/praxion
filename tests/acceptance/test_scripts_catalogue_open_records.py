"""A coverage record a step has written quotes only passages its file really holds.

The dedupe checks, while a step is open, that every passage of the records it adds or changes
is verbatim in the file it names. A record that has landed is never re-checked: a later change
to a docstring may reword a passage, and the record is history, not a pin on that wording.
"""

from __future__ import annotations

from tests.acceptance.drivers.scripts_catalogue import (
    README,
    REPO_ROOT,
    open_records,
    parse_records,
    passages_missing,
)

QUOTED_SENTENCE = "Prints the ledger's open rows, oldest first."
KEPT_SENTENCE = "Exits 1 when a row is older than 90 days."


def test_every_passage_a_new_record_quotes_exists_in_its_file():
    assert passages_missing(open_records(), REPO_ROOT) == []


def test_a_record_quoting_a_passage_its_file_lacks_is_reported(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "ledger_tool.py").write_text(
        f'"""{QUOTED_SENTENCE}"""\n', encoding="utf-8"
    )
    (tmp_path / README).write_text(f"- `ledger_tool.py` — {KEPT_SENTENCE}\n", encoding="utf-8")
    records = parse_records(
        {
            "schema": 1,
            "base_commit": "0" * 40,
            "records": [
                {
                    "head": "`ledger_tool.py`",
                    "parts": [
                        _carried("scripts/ledger_tool.py", QUOTED_SENTENCE),
                        _carried("scripts/ledger_tool.py", "Lists the ledger's open rows."),
                        _carried("scripts/absent_tool.py", QUOTED_SENTENCE),
                        _kept(KEPT_SENTENCE),
                        _kept("Exits 1 when a row is stale."),
                    ],
                }
            ],
        }
    )

    assert passages_missing(records, tmp_path) == [
        ("`ledger_tool.py`", 1, "scripts/ledger_tool.py", "Lists the ledger's open rows."),
        ("`ledger_tool.py`", 2, "scripts/absent_tool.py", QUOTED_SENTENCE),
        ("`ledger_tool.py`", 4, README, "Exits 1 when a row is stale."),
    ]


def _carried(file: str, passage: str) -> dict:
    return {
        "text": passage,
        "disposition": "carried",
        "file": file,
        "passage": passage,
        "origin": "existing",
    }


def _kept(passage: str) -> dict:
    return {
        "text": passage,
        "disposition": "kept",
        "reason": "line-ceiling",
        "readme_passage": passage,
    }
