"""The text a template installs: its fenced maintainer header stripped, nothing else."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _template_doc import installed_text  # noqa: E402

FENCED = (
    "# -- template-doc (stripped at install) --------------------------------\n"
    "# Installed by onboarding when absent.\n"
    "# ------------------------------------------------------------------------\n"
    "\n"
    "root = true\n"
)
REPO_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "claude").is_dir())


def test_a_fenced_maintainer_header_is_stripped_with_the_blank_line_after_it():
    assert installed_text(FENCED) == "root = true\n"


def test_a_leading_comment_with_no_fence_belongs_to_the_installed_file():
    own = "# schema = 1 lists [[dep]] and [[inert]] entries\nschema = 1\n"

    assert installed_text(own) == own


def test_a_header_opened_and_never_closed_is_refused():
    with pytest.raises(ValueError, match="never closed"):
        installed_text("# -- template-doc\n# no closing rule\nroot = true\n")


@pytest.mark.parametrize(
    ("template", "first_line"),
    [
        ("claude/project-baseline/principles.yaml.tmpl", "# This file is YOURS, project"),
        ("claude/project-baseline/editorconfig", "root = true"),
    ],
)
def test_a_shipped_template_installs_without_its_maintainer_header(template, first_line):
    text = installed_text((REPO_ROOT / template).read_text(encoding="utf-8"))

    assert text.startswith(first_line), text[:120]
    assert "template-doc" not in text
