"""Tests for the on-touch counter `measure_token_budget.py` wires into its report.

`_read_on_touch` reads each directory guide on the same ruler as the always-loaded reading:
the tokenizer when the report was measured, the byte estimate when it was not. The guide
listing and the tokenizer are replaced, so no test here reads git or the network.
"""

from __future__ import annotations

from pathlib import Path

import measure_token_budget as mtb
import pytest


def _guided_repo(root: Path, text: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    (root / "docs").mkdir()
    (root / "docs" / "CLAUDE.md").write_text(text, encoding="utf-8")
    monkeypatch.setattr(mtb.guide_budget, "guide_paths", lambda *args: ("docs/CLAUDE.md",))
    return root


def test_on_touch_counts_on_the_tokenizer_when_the_report_was_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _guided_repo(tmp_path, "héllo\n", monkeypatch)
    asked: list[tuple] = []

    def _tokenizer(text: str, api_key: str, timeout: float, model: str) -> int:
        asked.append((text, api_key, timeout, model))
        return 3

    monkeypatch.setattr(mtb, "count_tokens", _tokenizer)
    report = {"measured": True, "basis": "tokenizer", "ruler": "a-model"}

    readings = mtb._read_on_touch(root, report, "key", "a-model")

    assert readings == (mtb.guide_budget.Read("docs/CLAUDE.md", 7, 3, "tokenizer", "a-model"),)
    assert asked == [("héllo\n", "key", mtb._TIMEOUT, "a-model")]


def test_on_touch_names_a_guide_unreadable_when_the_tokenizer_request_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _guided_repo(tmp_path, "text\n", monkeypatch)
    monkeypatch.setattr(mtb, "count_tokens", lambda *args: None)
    report = {"measured": True, "basis": "tokenizer", "ruler": "a-model"}

    readings = mtb._read_on_touch(root, report, "key", "a-model")

    assert readings == (
        mtb.guide_budget.Unreadable("docs/CLAUDE.md", "the token-count request failed"),
    )


def test_on_touch_estimates_from_bytes_and_never_calls_the_tokenizer_when_not_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _guided_repo(tmp_path, "x" * 36, monkeypatch)

    def _no_request(*args: object) -> int:
        raise AssertionError("the tokenizer was called on an estimate run")

    monkeypatch.setattr(mtb, "count_tokens", _no_request)
    basis = f"estimate (bytes / {mtb._FALLBACK_DIVISOR})"
    report = {"measured": False, "basis": basis, "ruler": None}

    readings = mtb._read_on_touch(root, report, None, "a-model")

    assert readings == (mtb.guide_budget.Read("docs/CLAUDE.md", 36, 10, basis, None),)
