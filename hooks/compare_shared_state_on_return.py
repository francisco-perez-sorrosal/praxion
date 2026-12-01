#!/usr/bin/env python3
"""Compare the shared state when an agent ends outside the step loop.

Two registrations, one command, told apart by the payload's `hook_event_name`.

**PostToolUse (`Agent|Task`), the foreground return.**

The step-loop driver compares at every return it drives. An agent the orchestrator starts
outside the loop (a researcher, an architect, a verifier) ends with no such comparison, so this
hook makes one: it runs `scripts/shared_state.py check <slug> --at agent-return --agent <name>`
in the checkout the session works in, and relays a disturbance's short report. The report names
the agent. A PostToolUse hook cannot block a call that already ran; exit 2 is how it puts the
report in front of the model.

It compares only what is not compared elsewhere:

* a launch (`tool_response.status` is `async_launched`) is the start of a background agent, not
  its end, so it is skipped; the background agent's own end is another check point;
* a spawn the driver issued (its prompt carries a `Spawn request:` line) is compared once, by
  the driver, at its `record` call;
* a prompt that states no `Task slug:` names no pipeline, so there is no reference to compare.

**SubagentStop, the background end.** A background agent's launch returned long before, so its
own end is the check point. That payload carries the agent's type and no prompt, hence no task
slug: the slug is the one pipeline the checkout holds an active reference for. Zero or several
end the hook silently (no pipeline to name, or none to pick). The comparison writes the
`disturbance` event and `DISTURBANCE_<n>.md`, and the hook always exits 0: exit 2 would keep the
subagent running, so it cannot be the reporting channel. The next shell commit's check or the
driver's next check point refuses on the event it left. The checkout is the payload's `cwd`
as given, so a session working in a subdirectory of its checkout finds no `.ai-work/` and ends
the hook silently (a declared limit).

Fail-open by contract: any error of the hook's own (a payload it cannot read, a comparison that
cannot run or cannot read the state, a timeout) prints one line on stderr and exits 0, because a
hook that fails must not hold up a session that did nothing wrong. Only a foreground disturbance
exits 2. Stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`.

The foreground registration is synchronous (`async: false`: the report must reach the model with
the tool result), once under `PostToolUse` with matcher `Agent|Task`; the background one is
synchronous too (the event must be on the log before the next commit), once under `SubagentStop`;
both in `hooks/hooks.json`.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from _hook_utils import stated_task_slug

EXIT_CLEAN = 0
EXIT_DISTURBED = 2  # the PostToolUse code that shows stderr to the model

# The comparison's exit codes (`scripts/shared_state.py`): 0 clean, 1 disturbed, 2 cannot read.
COMPARISON_DISTURBED = 1
# Under the 20 s and the 10 s the two registrations give this hook, so a slow read ends here, not
# by a kill.
COMPARISON_TIMEOUT_SECONDS = 15
RECORD_TIMEOUT_SECONDS = 8

LAUNCHED_STATUS = "async_launched"
SUBAGENT_STOP_EVENT = "SubagentStop"
UNNAMED_AGENT = "agent"
SHARED_STATE_COMMAND = Path(__file__).resolve().parent.parent / "scripts" / "shared_state.py"

# The driver's pointer prompt carries this line (`scripts/_step_loop_render.py`); a line of its
# own, as `hooks/_skill_delivery.py` reads it.
_SPAWN_REQUEST_LINE = re.compile(r"^Spawn request:", re.MULTILINE)


@dataclass(frozen=True)
class Return:
    """An agent's return that is to be compared: whose, in which pipeline, in which checkout."""

    agent: str
    slug: str
    checkout: Path


def main() -> int:
    # One handler for the whole body, by contract: a hook that cannot look lets the call through.
    try:
        payload = _read_payload(sys.stdin.read())
        if payload.get("hook_event_name") == SUBAGENT_STOP_EVENT:
            call = _stopped_agent_to_record(payload)
            return (
                EXIT_CLEAN
                if call is None
                else _compare(call, relay_disturbance=False, timeout=RECORD_TIMEOUT_SECONDS)
            )
        call = _return_to_compare(payload)
        return (
            EXIT_CLEAN
            if call is None
            else _compare(call, relay_disturbance=True, timeout=COMPARISON_TIMEOUT_SECONDS)
        )
    except Exception as error:  # noqa: BLE001
        return _gave_up(f"{type(error).__name__}: {error}")


def _read_payload(raw: str) -> dict:
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("the payload is not a JSON object")
    return payload


def _return_to_compare(payload: dict) -> Optional[Return]:  # noqa: UP045
    """The foreground return the payload describes, or `None` when it is not one to compare."""
    if _status(payload) == LAUNCHED_STATUS:
        return None
    tool_input = payload.get("tool_input")
    prompt = tool_input.get("prompt") if isinstance(tool_input, dict) else None
    if not isinstance(prompt, str) or _SPAWN_REQUEST_LINE.search(prompt):
        return None
    slug = stated_task_slug(prompt)
    if slug is None:
        return None
    return Return(agent=_agent_name(tool_input), slug=slug, checkout=_checkout(payload))


def _stopped_agent_to_record(payload: dict) -> Optional[Return]:  # noqa: UP045
    """The ended agent, in the one pipeline its checkout holds an active reference for."""
    checkout = _checkout(payload)
    slugs = _active_slugs(checkout)
    if len(slugs) != 1:
        return None
    return Return(agent=_agent_name(payload, key="agent_type"), slug=slugs[0], checkout=checkout)


def _active_slugs(checkout: Path) -> tuple:
    # The store belongs to the scripts tree, which this hook reads only in this mode.
    sys.path.append(str(SHARED_STATE_COMMAND.parent))
    from _shared_state_store import active_references

    return active_references(checkout)


def _status(payload: dict) -> object:
    response = payload.get("tool_response")
    return response.get("status") if isinstance(response, dict) else None


def _agent_name(fields: dict, key: str = "subagent_type") -> str:
    name = fields.get(key)
    return name if isinstance(name, str) and name.strip() else UNNAMED_AGENT


def _checkout(payload: dict) -> Path:
    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not Path(cwd).is_dir():
        raise ValueError("the payload names no working directory that exists")
    return Path(cwd)


def _compare(call: Return, *, relay_disturbance: bool, timeout: int) -> int:
    """Run the comparison, which logs a disturbance itself, and relay it when asked to.

    A relayed disturbance is the only exit that is not 0.
    """
    command = [
        sys.executable,
        str(SHARED_STATE_COMMAND),
        "check",
        call.slug,
        "--at",
        "agent-return",
        "--agent",
        call.agent,
    ]
    done = subprocess.run(
        command,
        cwd=call.checkout,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if done.returncode == EXIT_CLEAN:
        return EXIT_CLEAN
    # Exit 1 is also what an uncaught crash of the comparison leaves, with a traceback on stderr
    # and nothing on stdout: only a report on stdout makes it a disturbance.
    report = done.stdout.strip()
    if done.returncode == COMPARISON_DISTURBED and report:
        if not relay_disturbance:
            return EXIT_CLEAN
        sys.stderr.write(report + "\n")
        return EXIT_DISTURBED
    reason = " ".join((done.stderr or done.stdout).split()) or f"exit {done.returncode}"
    return _gave_up(f"the comparison of {call.slug} could not run ({reason})")


def _gave_up(reason: str) -> int:
    print(f"compare_shared_state_on_return: {reason}; not compared.", file=sys.stderr)
    return EXIT_CLEAN


if __name__ == "__main__":
    sys.exit(main())
