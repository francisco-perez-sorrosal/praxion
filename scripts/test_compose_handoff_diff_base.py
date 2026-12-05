"""Tests for the diff base in the commands a handoff prints.

The composer diffs the position it reports against the pipeline's fork point. A reader who runs
the reconciler or `/resume-pipeline` as the handoff prints them must diff against the same base:
without it the reconciler compares the working tree with `HEAD`, every committed step reads
`mismatch`, and the resume action for a mismatch is a re-spawn over finished work.
"""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import compose_handoff  # noqa: E402

SLUG = "demo-task"
BOUNDARY = "planning-to-implementation"
BASE = "0123456789abcdef0123456789abcdef01234567"


def _composed(base_sha: str) -> dict:
    context = compose_handoff.ComposeContext(base_sha=base_sha)
    return compose_handoff.compose(SLUG, "/repo", BOUNDARY, None, context=context)


def test_printed_commands_name_the_resolved_base():
    result = _composed(BASE)

    assert f"reconcile_pipeline_state.py {SLUG} --base-ref {BASE} --json`" in result["text"]
    assert f"3. /resume-pipeline {SLUG} --base-ref {BASE}\n" in result["text"]
    assert f"run `/resume-pipeline {SLUG} --base-ref {BASE}`" in result["continuation_prompt"]


def test_an_unresolved_base_is_left_out_of_the_printed_commands():
    result = _composed(compose_handoff.UNKNOWN)

    assert "--base-ref" not in result["text"]
    assert "--base-ref" not in result["continuation_prompt"]
    assert f"reconcile_pipeline_state.py {SLUG} --json`" in result["text"]
    assert f"3. /resume-pipeline {SLUG}\n" in result["text"]
    assert f"run `/resume-pipeline {SLUG}`" in result["continuation_prompt"]
