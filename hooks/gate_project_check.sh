#!/bin/sh
# SessionStart gate for the project check: a session in a directory Praxion does
# not manage starts no interpreter and prints nothing at all, because anything a
# SessionStart hook prints on stdout is added to the model's context.
#
# A repository is managed when its git top-level holds `.ai-state/`: the stamp
# lives inside it, and a record directory without a stamp is a project set up
# before stamps existed, which the check must still tell is behind. `-d` follows
# a symlink, so a sidecar project's `.ai-state/` (a link into its mount) answers
# like a directory; a dangling link does not, as in `hooks/_project_scope.py`.
# Keep the two in step: `test_gate_project_check.py` drives both over the same trees.
#
# Only the git top-level is asked, never the working directory's ancestors: a
# record directory below the top-level is not a project the lifecycle manages,
# and a separate clone nested in a managed project is its own repository.
#
# The opt-out comparison mirrors `_hook_utils.is_disabled`'s truthy set
# ({1, true, yes}, case-insensitive).
#
# Usage: gate_project_check.sh  (the SessionStart event on stdin)

set -e

input=$(cat)

flag=$(printf '%s' "${PRAXION_DISABLE_PROJECT_NUDGE:-}" | tr '[:upper:]' '[:lower:]')
case "$flag" in
    1 | true | yes) exit 0 ;;
esac

cwd=$(printf '%s\n' "$input" | sed -n 's/.*"cwd" *: *"\([^"]*\)".*/\1/p' | head -n 1)
[ -n "$cwd" ] || cwd="$PWD"

top=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null) || exit 0
[ -d "$top/.ai-state" ] || exit 0

# The event goes on to the check, which needs its `source`.
printf '%s\n' "$input" | python3 -S "${0%/*}/project_check.py" "$top"
