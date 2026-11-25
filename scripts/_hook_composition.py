"""The text of Praxion's chaining hook wrappers, composed from values alone.

`install_git_hooks.py` observes a repository's hook configuration and writes
the shape that composes with it; this module is the pure half of that writer:
the wrapper body for one hook, and the marker that proves a written wrapper
still calls Praxion's own step. Nothing here reads a file or the repository,
so every input a body depends on is a parameter.

A leaf module: it imports nothing from the hook writer.
"""

from __future__ import annotations

from pathlib import Path

# Declared here, beside the text that names it; `install_git_hooks.py` imports
# it to recognise the plain finalize symlinks it installs.
FINALIZE_DISPATCHER = "git-finalize-hook.sh"
PRECOMMIT_HOOK_NAME = "pre-commit"
PRECOMMIT_STEP_TEMPLATE = "praxion-precommit-hook.sh.tmpl"

# The two exit-code policies are two distinct, statically-chosen bash
# snippets substituted at render time -- never a runtime `if $HOOK_CLASS`
# branch. A future edit to one class's handling cannot silently touch the
# other because there is no shared code path to edit.
_BLOCK_EXIT_HANDLING = (
    '    if [ "$_DELEGATE_STATUS" -ne 0 ]; then\n        exit "$_DELEGATE_STATUS"\n    fi\n'
)
_CONTINUE_EXIT_HANDLING = (
    '    if [ "$_DELEGATE_STATUS" -ne 0 ]; then\n'
    '        echo "praxion-hook-wrapper ({{HOOK_NAME}}): delegate exited'
    ' $_DELEGATE_STATUS (reported, chain continues)" >&2\n'
    "    fi\n"
)


def compose_wrapper(
    template: str, *, hook_name: str, delegate_raw: str, delegate_mode: str, plugin_root: Path
) -> str:
    """Fill one hook's wrapper `template`.

    ``delegate_mode`` is ``"dir"`` (the delegate is a directory; the wrapper
    appends ``/<hook_name>``) or ``"file"`` (the delegate is already the
    exact executable -- the ``<name>.pre-praxion`` backup case).
    """
    if hook_name == PRECOMMIT_HOOK_NAME:
        exit_handling = _BLOCK_EXIT_HANDLING
        praxion_step = f'bash "{plugin_root}/scripts/assets/{PRECOMMIT_STEP_TEMPLATE}"\n'
    else:
        exit_handling = _CONTINUE_EXIT_HANDLING.replace("{{HOOK_NAME}}", hook_name)
        # git-finalize-hook.sh dispatches on `basename "$0"`. A subprocess
        # exec (even `exec -a`) loses that identity the moment the target
        # re-execs through its own `#!/usr/bin/env bash` shebang -- the
        # kernel's shebang handling discards the caller-supplied argv[0].
        # Sourcing runs the dispatcher IN this process instead, so `$0`
        # stays exactly what git invoked this wrapper file as (which
        # already equals `{hook_name}`, since that is this file's own
        # name). The subshell isolates the dispatcher's own variables/exit
        # from the wrapper without touching `$0` (subshells inherit it).
        praxion_step = (
            f'if ( . "{plugin_root}/scripts/{FINALIZE_DISPATCHER}" "$@" ); then\n'
            "    :\n"
            "else\n"
            f'    echo "praxion-hook-wrapper ({hook_name}): Praxion finalize step reported'
            ' a failure (non-blocking)" >&2\n'
            "fi\n"
            "exit 0\n"
        )
    return (
        template.replace("{{HOOK_NAME}}", hook_name)
        .replace("{{DELEGATE_RAW}}", delegate_raw)
        .replace("{{DELEGATE_MODE}}", delegate_mode)
        .replace("{{DELEGATE_EXIT_HANDLING}}", exit_handling)
        .replace("{{PRAXION_STEP}}", praxion_step)
    )


def chain_call_marker(hook_name: str) -> str:
    """The literal `compose_wrapper` bakes into a hook's `{{PRAXION_STEP}}` block.

    Present in a wrapper's body iff the chain call to Praxion's own step
    survived, which is exactly what `hooks-chained` (`_sidecar_checks.py`)
    reports on.
    """
    return PRECOMMIT_STEP_TEMPLATE if hook_name == PRECOMMIT_HOOK_NAME else FINALIZE_DISPATCHER
