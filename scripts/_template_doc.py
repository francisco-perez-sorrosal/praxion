"""The text a template installs: the template less its maintainer header.

A template may open with a block that documents the template for Praxion's maintainers (where
it is installed from, what fills it). That block is fenced, opened by a line starting
`# -- template-doc` and closed by the next rule line of dashes, and is never written into a
project. Only the fence decides: an unfenced leading comment belongs to the installed file (a
`declared-deps.toml` documents its own entry kinds), so nothing is stripped by guesswork.
Both the writer and the renders read templates through `installed_text`, so what is written
and what a surface is judged against are the same bytes.
"""

from __future__ import annotations

import re

DOC_OPENING = "# -- template-doc"
_DOC_CLOSING = re.compile(r"# -{10,}\s*")


def installed_text(template: str) -> str:
    """`template` without its fenced maintainer header (and the blank line after it, if any).

    Raises ValueError when the header is opened and never closed."""
    lines = template.splitlines(keepends=True)
    if not lines or not lines[0].startswith(DOC_OPENING):
        return template
    for index, line in enumerate(lines[1:], start=1):
        if _DOC_CLOSING.fullmatch(line.rstrip("\r\n")):
            rest = lines[index + 1 :]
            if rest and not rest[0].strip():
                rest = rest[1:]
            return "".join(rest)
    raise ValueError("a template-doc header is opened and never closed")
