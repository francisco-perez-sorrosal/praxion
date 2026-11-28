"""Driver for what a Claude Code session start shows the user and gives the model about a project.

Runs every SessionStart command the plugin registers in `hooks/hooks.json`, as the harness runs
them (stdin the event, cwd the project, `CLAUDE_PLUGIN_ROOT` this checkout), inside the
sandbox of `project_lifecycle`. The user sees each hook's `systemMessage`; the model receives
each hook's `additionalContext`.

The project line is isolated by difference: the same start with the project nudge switched
off (`PRAXION_DISABLE_PROJECT_NUDGE=1`) is the start without it, so the lines a start adds over
that one are the nudge's.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from tests.acceptance.drivers import project_lifecycle as lc

NUDGE_OFF = {"PRAXION_DISABLE_PROJECT_NUDGE": "1"}


@dataclass(frozen=True)
class Start:
    user_lines: tuple[str, ...]
    model_lines: tuple[str, ...]


def session_start(sb: lc.Sandbox, project: Path, *, source: str = "startup", **extra: str) -> Start:
    hooks = json.loads((lc.REPO_ROOT / "hooks" / "hooks.json").read_text())["hooks"]
    env = {**sb.env, "CLAUDE_PLUGIN_ROOT": str(lc.REPO_ROOT), "CLAUDE_PROJECT_DIR": str(project)}
    env.update(extra)
    event = {
        "hook_event_name": "SessionStart",
        "source": source,
        "cwd": str(project),
        "session_id": "s-1",
    }
    user, model = [], []
    for group in hooks.get("SessionStart", []):
        if group.get("matcher", "") not in ("", "*") and not re.fullmatch(group["matcher"], source):
            continue
        for hook in group["hooks"]:
            if hook.get("async"):
                continue
            proc = subprocess.run(
                ["/bin/sh", "-c", hook["command"]],
                input=json.dumps(event),
                cwd=project,
                env=env,
                capture_output=True,
                text=True,
                timeout=int(hook.get("timeout", 60)) + 30,
            )
            message, context = _outputs(proc.stdout)
            user += message.splitlines()
            model += context.splitlines()
    return Start(tuple(user), tuple(model))


def _outputs(stdout: str) -> tuple[str, str]:
    try:
        parsed = json.loads(stdout)
    except ValueError:
        return "", ""
    if not isinstance(parsed, dict):
        return "", ""
    inner = parsed.get("hookSpecificOutput") or {}
    context = inner.get("additionalContext") if isinstance(inner, dict) else None
    return str(parsed.get("systemMessage") or ""), str(context or "")


def added_lines(sb: lc.Sandbox, project: Path, *, source: str = "startup") -> Start:
    """The user and model lines a start adds over the same start with the project nudge off."""
    on = session_start(sb, project, source=source)
    off = session_start(sb, project, source=source, **NUDGE_OFF)
    return Start(
        tuple(line for line in on.user_lines if line not in off.user_lines),
        tuple(line for line in on.model_lines if line not in off.model_lines),
    )
