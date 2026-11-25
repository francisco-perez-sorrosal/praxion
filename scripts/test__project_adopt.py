"""Adopting a repository with `apply`: what the user already wrote in a shared file survives it.

Each test builds a repository under `tmp_path` whose shared files carry one awkward shape (a CRLF
file, a file with no final newline, a tab-indented document, a section under a heading Praxion
ships) and runs the real command in-process. A user's line or entry is never dropped or
reordered, and Praxion's additions follow the file's own line endings.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest
from _project_cli import main

SCRIPTS = Path(__file__).resolve().parent
TOOL = SCRIPTS / "praxion-project"
BARE_LINE_FEED = b"\n"
CRLF = b"\r\n"


def adopt(root: Path, files: dict[str, bytes]) -> tuple[int, str]:
    """Write `files` into a new repository at `root` and run `apply` there."""
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    out, err = io.StringIO(), io.StringIO()
    environ = {"HOME": str(root)}
    status = main(["apply"], tool_path=TOOL, cwd=root, environ=environ, stdout=out, stderr=err)
    return status, out.getvalue() + err.getvalue()


def has_bare_line_feed(content: bytes) -> bool:
    return BARE_LINE_FEED in content.replace(CRLF, b"")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "adopted"


def test_instruction_text_in_crlf_stays_in_order_and_what_is_added_follows_its_endings(root):
    users = b"# Team notes\r\n\r\nRun `make check`.\r\n\r\n## Testing\r\n\r\nOurs.\r\n"

    status, said = adopt(root, {"CLAUDE.md": users, "AGENTS.md": users})

    assert status == 0, said
    for name in ("CLAUDE.md", "AGENTS.md"):
        text = (root / name).read_bytes()
        assert text.startswith(users), f"{name} lost the user's own bytes"
        assert not has_bare_line_feed(text), f"{name} now mixes line endings"


def test_settings_in_crlf_keep_every_entry_and_their_line_endings(root):
    users = (
        b'{\r\n  "permissions": {"allow": ["Bash(make check)"]},\r\n  "env": {"FLAG": "1"}\r\n}\r\n'
    )

    status, said = adopt(root, {".claude/settings.json": users})

    assert status == 0, said
    text = (root / ".claude" / "settings.json").read_bytes()
    settings = json.loads(text)
    assert settings["permissions"]["allow"][0] == "Bash(make check)"
    assert settings["env"] == {"FLAG": "1"}
    assert not has_bare_line_feed(text)


def test_settings_indented_by_tabs_with_no_final_newline_keep_both_habits(root):
    users = b'{\n\t"env": {"FLAG": "1"},\n\t"model": "opus"\n}'

    status, said = adopt(root, {".claude/settings.json": users})

    assert status == 0, said
    text = (root / ".claude" / "settings.json").read_bytes()
    assert list(json.loads(text))[:2] == ["env", "model"]
    assert text.startswith(b'{\n\t"env": {\n\t\t"FLAG": "1"\n\t},\n\t"model": "opus"')
    assert not text.endswith(b"\n")


@pytest.mark.parametrize("ending", [b"\n", b"\r\n"], ids=["lf", "crlf"])
def test_a_gitignore_with_no_final_newline_keeps_its_lines_in_order(root, ending):
    users = ending.join([b"node_modules/", b"*.log", b"dist/"])

    status, said = adopt(root, {".gitignore": users})

    assert status == 0, said
    text = (root / ".gitignore").read_bytes()
    assert text.startswith(users + ending)
    assert text.count(ending) == text.count(b"\n")


def test_a_section_under_a_heading_praxion_ships_stays_as_the_user_wrote_it(root):
    users = (
        b"# Mine\n\n## Testing\n\nrun make test\n\n## Behavioral Contract\n\nours\n\n"
        b"## Agent Pipeline\n\nhand-written\n\n## Other\nkeep\n"
    )

    status, said = adopt(root, {"CLAUDE.md": users})

    assert status == 0, said
    assert (root / "CLAUDE.md").read_bytes().startswith(users)


def test_a_settings_file_that_does_not_parse_is_left_byte_identical(root):
    broken = b'{"env": '

    status, said = adopt(root, {".claude/settings.json": broken})

    assert status == 0, said
    assert (root / ".claude" / "settings.json").read_bytes() == broken
