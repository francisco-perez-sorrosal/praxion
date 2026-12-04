"""A top-level key of a YAML file, read and replaced as the block it owns, by lines and with no
YAML parser.

The block of a key is the key line through its last non-blank line before the next top-level line
(a line starting in column 0, a comment included), together with the comment lines directly above
the key. The blank lines after it, and the end of the file's last line, are the project's layout
and stay as they were, so replacing a block with its own text changes nothing.
`.github/labels.yml` keeps its Praxion-owned `baseline:` block this way: replacing it leaves
every other key of the project's manifest, and the comments around them, as the project wrote
them.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import re


def key_block(text: str, key: str) -> str | None:
    """The block of top-level `key` in `text`, `None` when the file has no such key."""
    lines = text.split("\n")
    span = _span(lines, key)
    return None if span is None else "\n".join(lines[span[0] : span[1]])


def replace_key_block(text: str, key: str, source: str) -> str:
    """`text` with the block of `key` replaced by the block of `key` in `source`, every other
    line untouched; a file with no such key gets the block appended after a blank line. Raises
    ValueError when `source` has no block of `key`."""
    shipped = key_block(source, key)
    if shipped is None:
        raise ValueError(f"top-level key {key!r} not found in the source")
    lines = text.split("\n")
    span = _span(lines, key)
    if span is None:
        return text.rstrip("\n") + "\n\n" + shipped.rstrip("\n") + "\n"
    return "\n".join([*lines[: span[0]], *shipped.split("\n"), *lines[span[1] :]])


def without_key_block(text: str, key: str) -> str:
    """`text` without the block of `key`; unchanged when the file has no such key."""
    lines = text.split("\n")
    span = _span(lines, key)
    if span is None:
        return text
    return "\n".join([*lines[: span[0]], *lines[span[1] :]])


def _span(lines: list[str], key: str) -> tuple[int, int] | None:
    pattern = re.compile(rf"^{re.escape(key)}:")
    key_index = next((index for index, line in enumerate(lines) if pattern.match(line)), None)
    if key_index is None:
        return None
    return _leading_comment_start(lines, key_index), _block_end(lines, key_index)


def _leading_comment_start(lines: list[str], key_index: int) -> int:
    start = key_index
    while start > 0 and lines[start - 1].startswith("#"):
        start -= 1
    return start


def _block_end(lines: list[str], key_index: int) -> int:
    next_top_level = next(
        (index for index in range(key_index + 1, len(lines)) if _is_top_level_line(lines[index])),
        len(lines),
    )
    end = next_top_level
    while end > key_index + 1 and not lines[end - 1].strip():
        end -= 1
    return end


def _is_top_level_line(line: str) -> bool:
    return bool(line) and not line[0].isspace()
