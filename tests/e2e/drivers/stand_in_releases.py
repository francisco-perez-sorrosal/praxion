"""Stand-in releases of the tools the shipped-template check installs, newer than any upstream one.

Each stand-in is a pure-Python wheel at version 9999.0.0, built into a flat directory a run of the
check is pointed at, so a fresh install naming no version resolves it ahead of every upstream
release. A stand-in behaves in one known way the real tool can only be waited for:

- `strict_import_linter` rejects a contract carrying an option named description, and otherwise
  passes while warning of a deprecation; it records every argv it is run with.
- `lenient_import_linter` accepts every contract, the canary included.
- `fix_only_ruff` fails in every checking mode and passes only when told to fix or rewrite.
- `uninstallable("mypy")` offers newest releases that cannot be installed, so the install fails.

Nothing here reads the check's code: the stand-ins are the tools' public command lines.
"""

from __future__ import annotations

import base64
import hashlib
import json
import zipfile
from pathlib import Path

STAND_IN_VERSION = "9999.0.0"
DEPRECATION_WORDS = "the stand-in will drop --no-cache in its next release"
RUFF_FAULT_WORDS = "stand-in ruff finds a fault it can only fix"
IMPORT_LINTER_REJECTION_WORDS = "stand-in import-linter does not define option description"

_STRICT_IMPORT_LINTER = """
import json, re, sys
from pathlib import Path

LOG = Path({log!r})

def main():
    args = sys.argv[1:]
    with LOG.open("a", encoding="utf-8") as log:
        log.write(json.dumps(args) + "\\n")
    if "--version" in args:
        print("import-linter {version}")
        return 0
    config = args[args.index("--config") + 1] if "--config" in args else ".importlinter"
    text = Path(config).read_text(encoding="utf-8")
    if re.search(r"(?m)^\\s*description\\s*=", text):
        print("{rejection}", file=sys.stderr)
        return 1
    print("DeprecationWarning: {deprecation}", file=sys.stderr)
    print("Contracts: 1 kept, 0 broken.")
    return 0
"""

_LENIENT_IMPORT_LINTER = """
import sys

def main():
    if "--version" in sys.argv[1:]:
        print("import-linter {version}")
        return 0
    print("Contracts: 1 kept, 0 broken.")
    return 0
"""

_FIX_ONLY_RUFF = """
import sys

def main():
    args = sys.argv[1:]
    if not args or args[0] in ("--version", "version", "-V"):
        print("ruff {version}")
        return 0
    fixing = "--fix" in args or (args[0] == "format" and "--check" not in args and "--diff" not in args)
    if fixing:
        return 0
    print("{fault}")
    return 1
"""


def strict_import_linter(packages: Path, argv_log: Path) -> Path:
    source = _STRICT_IMPORT_LINTER.format(
        log=str(argv_log),
        version=STAND_IN_VERSION,
        rejection=IMPORT_LINTER_REJECTION_WORDS,
        deprecation=DEPRECATION_WORDS,
    )
    return _wheel(packages, "import-linter", {"lint-imports": source})


def lenient_import_linter(packages: Path) -> Path:
    return _wheel(
        packages,
        "import-linter",
        {"lint-imports": _LENIENT_IMPORT_LINTER.format(version=STAND_IN_VERSION)},
    )


def fix_only_ruff(packages: Path) -> Path:
    source = _FIX_ONLY_RUFF.format(version=STAND_IN_VERSION, fault=RUFF_FAULT_WORDS)
    return _wheel(packages, "ruff", {"ruff": source})


def uninstallable(packages: Path, distribution: str) -> Path:
    """Two newest releases that no installer can install and none skips past to an older one.

    Probed 2026-11-25 with uv and pip: uv skips a file that is not a zip and installs the upstream
    release, but fails outright on a wheel whose metadata disagrees with its file name; pip skips
    that one and fails outright on the file that is not a zip. Offered together, both fail.
    """
    packages.mkdir(parents=True, exist_ok=True)
    name = _normalised(distribution)
    garbage = packages / f"{name}-{STAND_IN_VERSION}-py3-none-any.whl"
    garbage.write_bytes(b"this stand-in release is not a wheel and cannot be installed\n")
    info = f"{name}-9999.0.1.dist-info"
    with zipfile.ZipFile(packages / f"{name}-9999.0.1-py3-none-any.whl", "w") as wheel:
        wheel.writestr(
            f"{info}/METADATA", f"Metadata-Version: 2.1\nName: {distribution}\nVersion: 9998.0.0\n"
        )
        wheel.writestr(
            f"{info}/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
        )
        wheel.writestr(f"{info}/RECORD", "")
    return packages


def recorded_argvs(argv_log: Path) -> list[list[str]]:
    if not argv_log.exists():
        return []
    return [json.loads(line) for line in argv_log.read_text(encoding="utf-8").splitlines() if line]


# -- Building a wheel ---------------------------------------------------------------------------


def _normalised(distribution: str) -> str:
    return distribution.replace("-", "_").lower()


def _wheel(packages: Path, distribution: str, scripts: dict[str, str]) -> Path:
    packages.mkdir(parents=True, exist_ok=True)
    name = _normalised(distribution)
    module = f"stand_in_{name}"
    info = f"{name}-{STAND_IN_VERSION}.dist-info"
    entry_points = "[console_scripts]\n" + "".join(
        f"{script} = {module}.{_function(script)}:main\n" for script in scripts
    )
    files = {
        f"{module}/__init__.py": "",
        **{f"{module}/{_function(script)}.py": source for script, source in scripts.items()},
        f"{info}/METADATA": (
            f"Metadata-Version: 2.1\nName: {distribution}\nVersion: {STAND_IN_VERSION}\n"
            "Requires-Python: >=3.8\nSummary: A stand-in release for acceptance scenarios\n"
        ),
        f"{info}/WHEEL": (
            "Wheel-Version: 1.0\nGenerator: stand-in-releases\nRoot-Is-Purelib: true\n"
            "Tag: py3-none-any\n"
        ),
        f"{info}/entry_points.txt": entry_points,
    }
    record = "".join(
        f"{path},{_digest(text)},{len(text.encode())}\n" for path, text in files.items()
    )
    record += f"{info}/RECORD,,\n"
    target = packages / f"{name}-{STAND_IN_VERSION}-py3-none-any.whl"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as wheel:
        for path, text in {**files, f"{info}/RECORD": record}.items():
            wheel.writestr(path, text)
    return target


def _function(script: str) -> str:
    return script.replace("-", "_")


def _digest(text: str) -> str:
    raw = hashlib.sha256(text.encode()).digest()
    return "sha256=" + base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
