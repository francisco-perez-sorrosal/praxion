"""Driver for the context instrument over the transcripts of a repository and its worktrees.

Claude Code keeps a session's transcripts under `~/.claude/projects/<mangled cwd>/`: the
session as `<session>.jsonl`, each subagent it spawned as `<session>/subagents/agent-<id>.jsonl`.
The mangled name is the working directory with every character outside `[A-Za-z0-9]` turned
into `-`, so a worktree at `<root>/.claude/worktrees/<name>` writes under
`<mangled root>--claude-worktrees-<name>` and a sibling checkout `<root>-other` under a name
that begins with the primary's.

The scenarios build a scratch repository with worktrees, a scratch home holding those
directories, and run `scripts/context_baseline.py` against them with every other location out
of reach. How a caller asks for the combined reading is not bound yet:
`combined_reading_options` raises until a binding step names the option.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from tests.acceptance.drivers.kernel_sandbox import isolated_env

REPO_ROOT = Path(__file__).resolve().parents[3]
INSTRUMENT = REPO_ROOT / "scripts" / "context_baseline.py"
GIT_IDENTITY = ("-c", "user.name=Scratch", "-c", "user.email=scratch@example.invalid")
USAGE = {"input_tokens": 1000, "cache_creation_input_tokens": 500, "cache_read_input_tokens": 0}


def mangled(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


@dataclass(frozen=True)
class Run:
    exit_code: int
    stdout: str
    stderr: str

    def report(self) -> dict:
        return json.loads(self.stdout)


@dataclass(frozen=True)
class Machine:
    """A scratch repository, its worktrees, and the home its sessions wrote transcripts in."""

    root: Path
    env: dict[str, str]

    @property
    def projects(self) -> Path:
        return Path(self.env["HOME"]) / ".claude" / "projects"

    def git(self, *args: str) -> None:
        subprocess.run(
            ["git", *GIT_IDENTITY, *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            check=True,
        )

    def worktree(self, name: str) -> Path:
        path = self.root / ".claude" / "worktrees" / name
        self.git("worktree", "add", "-q", "-b", f"wt-{name}", str(path))
        return path

    def transcripts_of(self, checkout: Path) -> Path:
        """The transcript directory of sessions run from `checkout`."""
        directory = self.projects / mangled(checkout)
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def session(self, checkout: Path, session_id: str, spawns: tuple[str, ...] = ()) -> Path:
        """A session run from `checkout`, with one subagent transcript per spawn id."""
        directory = self.transcripts_of(checkout)
        write_jsonl(directory / f"{session_id}.jsonl", _main_lines(checkout, session_id))
        for agent_id in spawns:
            write_jsonl(
                directory / session_id / "subagents" / f"agent-{agent_id}.jsonl",
                _subagent_lines(checkout, session_id, agent_id),
            )
        return directory

    def run(self, *args: str, cwd: Path | None = None) -> Run:
        result = subprocess.run(
            [sys.executable, str(INSTRUMENT), *args],
            cwd=cwd or self.root,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        return Run(result.returncode, result.stdout, result.stderr)

    def files(self) -> dict[str, bytes]:
        """Every readable file under the repository and the home, outside `.git`."""
        found: dict[str, bytes] = {}
        for base in (self.root, Path(self.env["HOME"])):
            for path in sorted(base.rglob("*")):
                if ".git" in path.relative_to(base).parts or not path.is_file():
                    continue
                try:
                    found[str(path)] = path.read_bytes()
                except OSError:
                    found[str(path)] = b"<unreadable>"
        return found


def machine(base: Path) -> Machine:
    base = base.resolve()
    env = isolated_env(base / "sandbox")
    root = base / "praxion"
    root.mkdir()
    scratch = Machine(root, env)
    scratch.git("init", "-q", "-b", "main")
    (root / "README.md").write_text("# scratch\n", encoding="utf-8")
    scratch.git("add", "README.md")
    scratch.git("commit", "-q", "-m", "scratch")
    return scratch


def write_jsonl(path: Path, lines: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")


def _main_lines(checkout: Path, session_id: str) -> list[dict]:
    common = {"sessionId": session_id, "cwd": str(checkout)}
    return [
        {**common, "type": "user", "message": {"role": "user", "content": "Start the task."}},
        {
            **common,
            "type": "assistant",
            "requestId": f"req_{session_id}_1",
            "message": {"id": f"msg_{session_id}_1", "usage": USAGE, "content": []},
        },
    ]


def _subagent_lines(checkout: Path, session_id: str, agent_id: str) -> list[dict]:
    common = {"sessionId": session_id, "cwd": str(checkout), "agentId": agent_id}
    return [
        {
            **common,
            "type": "user",
            "message": {"content": "You are the implementer. Task slug: scratch"},
        },
        {
            **common,
            "type": "assistant",
            "requestId": f"req_{agent_id}_1",
            "message": {"id": f"msg_{agent_id}_1", "usage": USAGE, "content": []},
        },
    ]


def plain_options(m: Machine) -> tuple[str, ...]:
    return ("--project-root", str(m.root), "--json")


# -- How a caller asks for the combined reading (not bound yet) ------------------------------


def combined_reading_options() -> tuple[str, ...]:
    """The command-line options that ask the instrument to read the worktree sessions with the
    primary checkout's in one invocation."""
    raise NotImplementedError(
        "the combined reading is not bound yet: the option that asks the context instrument to "
        "include the transcripts of the repository's worktree sessions with the primary "
        "checkout's in one invocation"
    )
