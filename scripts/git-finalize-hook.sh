#!/usr/bin/env bash
# scripts/git-finalize-hook.sh — multiplexed git hook dispatcher.
#
# A single script handles the four finalize hooks: post-merge, post-commit,
# post-checkout and post-rewrite. Each `.git/hooks/<name>` runs this file through
# the `praxion-run` shim and names itself in PRAXION_HOOK_NAME; a hook set up
# before the shim is a symlink to this file and is named by the basename of the
# invocation path ($0). The name selects the matching entry point in finalize_chain.sh. This
# collapses one near-identical hook script per trigger into one, replacing the earlier
# single-trigger git-post-merge-hook.sh.
#
# Trigger coverage:
#
#   post-merge     — every git merge, and every git pull that merges or
#                    fast-forwards (ff and non-ff, squash; `git pull --rebase`
#                    with no local commits fast-forwards). Runs the full chain:
#                    reconcile + worktree-log merge-in + finalize-on-main +
#                    squash-safety.
#   post-commit    — every commit. Merges in the worktree logs a merge commit
#                    brought in when the merge was finished by `git commit` or
#                    `git merge --continue` (after a conflict or --no-commit);
#                    then runs finalize when on main.
#   post-checkout  — every branch switch (or fresh clone). Runs finalize when
#                    arriving on main; links a worktree's state mount under
#                    sidecar placement.
#   post-rewrite   — after `git commit --amend` and after a rebase that
#                    rewrote at least one commit. Merges in the worktree logs a
#                    finished rebase brought in (`git pull --rebase` over local
#                    commits included); an amend does nothing.
#
# The finalize is state-driven: together these cover every path that lands
# drafts on main. Merge-in is event-relative: each merge-in step judges
# "brought in" against its own operation's before-revision. Two landings reach
# no merge-in step: a squash merge (the landed commit is not the worktree's
# HEAD), and a rebase that rewrites no commit (a fast-forward by `git rebase`,
# or one that drops every local commit), for which git runs no post-rewrite.
# /merge-worktree step 9.5 and P14 cover both. All logic lives in
# finalize_chain.sh.
#
# Installed by install_claude.sh (Praxion self-install), install_git_hooks.py
# (the contract's hook rows, applied by `praxion-project`).
# The names are declared once in install_git_hooks.py FINALIZE_HOOK_NAMES; the
# case arms below mirror them (scripts/test_finalize_hook_names.py).

set -eo pipefail

# Resolve the directory containing this script, following any symlinks.
# When invoked via .git/hooks/<name> -> scripts/git-finalize-hook.sh, the
# resolution finds the plugin's scripts/ directory where finalize_chain.sh
# and the python scripts live as siblings.
_resolve_script_dir() {
    local source="$1"
    while [ -L "$source" ]; do
        local target
        target="$(readlink "$source")"
        case "$target" in
            /*) source="$target" ;;
            *) source="$(cd -P "$(dirname "$source")" >/dev/null 2>&1 && pwd)/$target" ;;
        esac
    done
    (cd -P "$(dirname "$source")" >/dev/null 2>&1 && pwd)
}

# shellcheck source=./finalize_chain.sh
. "$(_resolve_script_dir "${BASH_SOURCE[0]}")/finalize_chain.sh"

# Dispatch by hook name. A hook run through `praxion-run` hands its own name in
# PRAXION_HOOK_NAME, since this script is then exec'd under its own name; a hook
# that is a symlink to this script (a project set up before the shim) names
# itself through the basename of $0 instead. The variable is read once and
# dropped, so a git command a finalize step runs cannot pass its name on to
# the hook that command triggers.
HOOK_NAME="${PRAXION_HOOK_NAME:-$(basename "$0")}"
unset PRAXION_HOOK_NAME
case "$HOOK_NAME" in
    post-merge)    finalize_chain_post_merge "$@" ;;
    post-commit)   finalize_chain_post_commit "$@" ;;
    post-checkout) finalize_chain_post_checkout "$@" ;;
    post-rewrite)  finalize_chain_post_rewrite "$@" ;;
    *)
        # Direct invocation (basename = git-finalize-hook.sh) or unknown hook
        # name. Print usage and exit cleanly — git would never invoke us this
        # way, so this only fires from a misconfigured manual run.
        echo "git-finalize-hook.sh: invoked as '$HOOK_NAME'; expected" \
             "post-merge / post-commit / post-checkout / post-rewrite. No-op." >&2
        ;;
esac
