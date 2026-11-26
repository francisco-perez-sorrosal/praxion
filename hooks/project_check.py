"""The SessionStart project check: where a managed project stands against this plugin.

Started by `gate_project_check.sh` as `python3 -S project_check.py <top-level>`, only in a
repository whose git top-level holds `.ai-state/`, with the SessionStart event on stdin. A
project is behind when it has no stamp (a record directory from before stamps), a stamp with
no `schema` key (version 1: no baselines), or a stamp whose recorded contract is older than
the plugin's `CONTRACT_VERSION`, which advances exactly when what the contract renders does.
A stamp a newer plugin wrote reads as current: nothing here can bring a project backwards.

Prints nothing when the project is current, and nothing when anything fails: stdout of a
SessionStart hook is added to the model's context, so a hook with nothing true to say says
nothing. Reads files only; writes nothing.

Stdlib only, Python 3.9-safe (a stock `python3`), and `-S`: its one import of Praxion is the
plugin's `_contract_version`, a leaf that imports nothing.
"""

from __future__ import annotations

import enum
import json
import re
import sys
from pathlib import Path

STAMP_PATH = Path(".ai-state") / ".praxion-onboard.json"
PLUGIN_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
VERSION_PATTERN = re.compile(r"\d+(?:\.\d+)*")


class Standing(enum.Enum):
    CURRENT = "current"
    BEHIND = "behind"


def main(argv: list[str]) -> int:
    try:
        standing = standing_of(read_stamp(Path(argv[1])), plugin_contract())
    except Exception:  # noqa: BLE001 -- a check that cannot read the project has nothing to say
        return 0
    if standing is Standing.CURRENT:
        return 0
    # TODO(project-lifecycle): a project that is behind is read here but not yet announced;
    # its one user line and one model line are printed from this point.
    return 0


def standing_of(stamp_text: str | None, current_contract: str) -> Standing:
    """Where a project stands, from its stamp's text (`None` when there is no stamp file).

    Raises `ValueError` for a stamp that is not a JSON object, or a recorded contract that is
    not dotted integers: no standing can be told from it.
    """
    if stamp_text is None:
        return Standing.BEHIND
    document = json.loads(stamp_text)
    if not isinstance(document, dict):
        raise ValueError("the stamp must be a JSON object")
    if "schema" not in document:
        return Standing.BEHIND
    if version_key(document.get("contract")) < version_key(current_contract):
        return Standing.BEHIND
    return Standing.CURRENT


def version_key(version: object) -> tuple[int, ...]:
    if not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version):
        raise ValueError(f"a contract version is dotted integers, got {version!r}")
    return tuple(int(part) for part in version.split("."))


def read_stamp(top_level: Path) -> str | None:
    try:
        return (top_level / STAMP_PATH).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def plugin_contract() -> str:
    sys.path.insert(0, str(PLUGIN_SCRIPTS))
    from _contract_version import CONTRACT_VERSION  # noqa: PLC0415 -- the path is set just above

    return CONTRACT_VERSION


if __name__ == "__main__":
    sys.exit(main(sys.argv))
