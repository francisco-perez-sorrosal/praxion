"""Driver for the budget command's on-touch reading of directory guides.

Builds a scratch git repository with a small always-loaded set (a root `CLAUDE.md`, one
unscoped rule, a global `CLAUDE.md` under the scratch home) and directory guides placed as a
scenario needs, then runs `scripts/measure_token_budget.py --repo-root <scratch>` with no API
key, so every reading is an estimate and no request leaves the machine.

The text output is read as a reader reads it: the line that names a guide's path. The `--json`
report carries the reading under one additive key, `on_touch`:
`{"basis": ..., "ruler": ... | null, "guides": [{"path", "bytes", "tokens"} | {"path", "reason"}]}`,
paths POSIX and relative to the repository root, sorted by path, the key absent under
`--ratchet`. `on_touch_readings` maps it to `GuideReading`s and `without_on_touch` takes the key
out so the rest of a report can be compared.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from tests.acceptance.drivers.kernel_sandbox import isolated_env

REPO_ROOT = Path(__file__).resolve().parents[3]
COMMAND = REPO_ROOT / "scripts" / "measure_token_budget.py"
BASELINE = Path(".ai-state") / "token_budget_baseline.json"
GIT_IDENTITY = ("-c", "user.name=Scratch", "-c", "user.email=scratch@example.invalid")
# Large enough that counting it in the always-loaded set would pass the 25,000-token ceiling.
LARGE_GUIDE = "# Guide\n\n" + ("A directory guide line that an agent receives on touch.\n" * 2400)
SMALL_GUIDE = "# Small guide\n\nRead the scripts' docstrings before running them.\n"


@dataclass(frozen=True)
class Run:
    exit_code: int
    stdout: str
    stderr: str

    def report(self) -> dict:
        return json.loads(self.stdout)


@dataclass(frozen=True)
class GuideReading:
    """One guide as the `--json` report carries it: a readable guide has bytes and tokens,
    an unreadable one has neither and names its reason."""

    path: str
    bytes: int | None
    tokens: int | None
    basis: str | None
    reason: str | None


@dataclass(frozen=True)
class Scratch:
    root: Path
    env: dict[str, str]

    def git(self, *args: str, cwd: Path | None = None) -> None:
        subprocess.run(
            ["git", *GIT_IDENTITY, *args],
            cwd=cwd or self.root,
            env=self.env,
            capture_output=True,
            check=True,
        )

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def track(self, *relatives: str) -> None:
        self.git("add", "--", *relatives)
        self.git("commit", "-q", "-m", "scratch")

    def run(self, *args: str) -> Run:
        result = subprocess.run(
            [sys.executable, str(COMMAND), "--repo-root", str(self.root), *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        return Run(result.returncode, result.stdout, result.stderr)

    def files(self) -> dict[str, bytes]:
        """Every file under the scratch root and home, outside `.git`, keyed by where it lies
        relative to them, with its bytes."""
        found: dict[str, bytes] = {}
        for label, base in (("project", self.root), ("home", Path(self.env["HOME"]))):
            for path in sorted(base.rglob("*")):
                relative = path.relative_to(base)
                if ".git" in relative.parts or not path.is_file():
                    continue
                key = f"{label}/{relative.as_posix()}"
                found[key] = path.read_bytes() if _readable(path) else b"<unreadable>"
        return found


def _readable(path: Path) -> bool:
    try:
        path.read_bytes()
    except OSError:
        return False
    return True


def scratch_repository(base: Path) -> Scratch:
    """A git repository whose always-loaded set is small and known."""
    base = base.resolve()
    env = isolated_env(base / "sandbox")
    env.pop("ANTHROPIC_API_KEY", None)
    env.pop("CLAUDE_PLUGIN_ROOT", None)
    home = Path(env["HOME"])
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    (home / ".claude" / "CLAUDE.md").write_text("# global\n", encoding="utf-8")
    root = base / "project"
    root.mkdir()
    scratch = Scratch(root, env)
    scratch.git("init", "-q", "-b", "main")
    scratch.write("CLAUDE.md", "# project\n\nThe root project file.\n")
    scratch.write("rules/always.md", "# an always-loaded rule\n")
    scratch.write(".gitignore", "ignored/\n.claude/worktrees/\n")
    scratch.track("CLAUDE.md", "rules/always.md", ".gitignore")
    return scratch


def seed_baseline(scratch: Scratch) -> Path:
    """A ratchet baseline the run may judge against (and, recording, rewrite)."""
    baseline = scratch.root / BASELINE
    baseline.parent.mkdir(parents=True, exist_ok=True)
    baseline.write_text(
        json.dumps(
            {
                "listing_ceiling": 999_999,
                "samples": [{"date": "2026-01-01", "governed_tokens": 50, "governed_bytes": 180}],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return baseline


def lines_naming(output: str, relative: str) -> list[str]:
    """The output lines naming a path, a longer path that ends in it excluded."""
    return [
        line
        for line in output.splitlines()
        if relative in line and any(not line[:i].endswith("/") for i in _starts(line, relative))
    ]


def _starts(line: str, relative: str) -> list[int]:
    found, start = [], line.find(relative)
    while start != -1:
        found.append(start)
        start = line.find(relative, start + 1)
    return found


@dataclass(frozen=True)
class Differential:
    """One mode of the command run twice over the same repository: without directory guides,
    then with them tracked, the ratchet baseline put back to its seed in between."""

    without: Run
    with_guides: Run
    files_without: dict[str, bytes]
    files_with: dict[str, bytes]
    baseline_without: bytes
    baseline_with: bytes


def differential(scratch: Scratch, guides: dict[str, str], args: tuple[str, ...]) -> Differential:
    baseline = seed_baseline(scratch)
    seeded = baseline.read_bytes()
    without = scratch.run(*args)
    files_without, baseline_without = scratch.files(), baseline.read_bytes()
    baseline.write_bytes(seeded)
    for relative, text in guides.items():
        scratch.write(relative, text)
    scratch.track(*guides)
    with_guides = scratch.run(*args)
    files_with = {
        key: data
        for key, data in scratch.files().items()
        if key.removeprefix("project/") not in guides
    }
    return Differential(
        without, with_guides, files_without, files_with, baseline_without, baseline.read_bytes()
    )


# -- The --json shape of the on-touch reading -----------------------------------------------

ON_TOUCH_KEY = "on_touch"


def on_touch_readings(report: dict) -> list[GuideReading]:
    """The on-touch reading the `--json` report carries, one `GuideReading` per guide.

    A readable guide has bytes, tokens and the run's basis; an unreadable one has its reason
    and none of those (not even a basis, since it was never counted)."""
    if ON_TOUCH_KEY not in report:
        raise AssertionError(
            f"the --json report has no {ON_TOUCH_KEY!r} key; keys: {sorted(report)}"
        )
    on_touch = report[ON_TOUCH_KEY]
    return [_reading_of(guide, on_touch["basis"]) for guide in on_touch["guides"]]


def _reading_of(guide: dict, basis: str) -> GuideReading:
    if "reason" in guide:
        return GuideReading(guide["path"], None, None, None, guide["reason"])
    return GuideReading(guide["path"], guide["bytes"], guide["tokens"], basis, None)


def without_on_touch(report: dict) -> dict:
    """The `--json` report with the on-touch reading taken out, every other key as it is."""
    return {key: value for key, value in report.items() if key != ON_TOUCH_KEY}
