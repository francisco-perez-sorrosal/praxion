"""The kernel tooling's one reader of a `resident_of:` frontmatter key.

A path-scoped rule may keep a one-line projection of itself that stays always loaded; the
projection declares which rule it stands for with `resident_of: <repository-relative path>`.
The kernel tooling asks here to treat such a file as a projection, not an independent source.
Read by `kernel_sources.py`. `resident_parent(text)` returns that path, or `None` for a top-level
key that is absent, empty, indented, in the body or in a block never closed.

The Cursor exporter (`cursor/config/export-cursor-rules.py`) and the Codex bridge
(`codex/config/rules_bridge_parsing.py`) check the key themselves, so they still run from a copy
that carries their own directory alone: each keeps a deliberate copy of the check, since it cannot
import from `scripts/`. `tests/test_export_cursor_rules_resident.py` and
`tests/test_codex_rules_bridge_parsing.py` hold each copy equal to this reader over a table of
shapes, so a drift fails there. The rule injector (`hooks/_rule_blacklist.py`) keeps a third copy
for the same reason, held equal by a parity test in `hooks/test_inject_rules.py`.

Stdlib-only and Python 3.9-safe.

Tests: `scripts/test__resident_of.py`
"""

from __future__ import annotations

import re

_DELIMITER = "---"
_KEY = re.compile(r"""^["']?resident_of["']?\s*:\s*(.*?)\s*$""")  # top level only: no leading space
_QUOTES = "\"'"


def resident_parent(text: str) -> str | None:
    """The rule path a file's frontmatter names in `resident_of`, or None when it names none."""
    lines = text.splitlines()
    if not lines or lines[0].rstrip() != _DELIMITER:
        return None
    closing = next((i for i in range(1, len(lines)) if lines[i].rstrip() == _DELIMITER), None)
    if closing is None:  # never closed: not frontmatter
        return None
    for line in lines[1:closing]:
        match = _KEY.match(line)
        if match:
            return match.group(1).strip(_QUOTES) or None
    return None
