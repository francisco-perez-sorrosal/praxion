"""The one list of what a scratch run must not inherit, and the names of the per-user locations.

A process that stands in for a developer's own (a probe, a rendered project, a test's child) must not
read or speak for the machine's assistant session, credentials or git plumbing. This leaf holds that
list, the XDG names a scratch home is built from, and the two pure helpers every caller needs: a
copy of an environment without the scrubbed names, and the git variables that cut git off from the
machine's configuration. No I/O, stdlib only, so any pocket can import it by path.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

# A prefix, not a substring: `GITHUB_TOKEN` is not `GIT_`, `NOT_GIT_DIR` is not `GIT_DIR`.
SCRUBBED_PREFIXES = ("CLAUDE", "PRAXION_", "GIT_", "ANTHROPIC_")
SCRUBBED_NAMES = ("GH_TOKEN", "GITHUB_TOKEN")
XDG_HOMES = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")


def scrubbed(
    inherited: Mapping[str, str], names: tuple[str, ...] = SCRUBBED_NAMES
) -> dict[str, str]:
    """A copy of `inherited` without a name under `SCRUBBED_PREFIXES` or in `names`.

    A caller that never dropped the credential names passes `names=()`; the default is the full list.
    """
    return {
        name: value
        for name, value in inherited.items()
        if not name.startswith(SCRUBBED_PREFIXES) and name not in names
    }


def git_isolation(global_config: Path) -> dict[str, str]:
    """The git variables that read no system file and take `global_config` as the global one."""
    return {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(global_config)}
