"""The newest release a fresh install naming no version resolves today, asked of the registries.

For a Python tool that is the version PyPI reports as the project's current release (pre-releases
left out, as a plain install leaves them out); for a JavaScript tool it is the version npm's
`latest` tag points at, which a plain `npm install <name>` installs. Asked live, so a scenario
using this needs the network and is marked `large`.
"""

from __future__ import annotations

import json
import urllib.request

# The registry and the package that carries each canonical tool name.
TOOL_PACKAGES: dict[str, tuple[str, str]] = {
    "import-linter": ("pypi", "import-linter"),
    "pytest": ("pypi", "pytest"),
    "ruff": ("pypi", "ruff"),
    "mypy": ("pypi", "mypy"),
    "pre-commit": ("pypi", "pre-commit"),
    "biome": ("npm", "@biomejs/biome"),
    "eslint": ("npm", "eslint"),
    "prettier": ("npm", "prettier"),
    "typescript": ("npm", "typescript"),
}
_TIMEOUT_SECONDS = 30


def newest_release(tool: str) -> str:
    registry, package = TOOL_PACKAGES[tool]
    if registry == "pypi":
        return _get(f"https://pypi.org/pypi/{package}/json")["info"]["version"]
    return _get(f"https://registry.npmjs.org/{package}/latest")["version"]


def _get(url: str) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
        return json.load(response)
