#!/bin/sh
# praxion-run <script-name> [args...]: run one of Praxion's scripts from wherever it is today.
#
# Git hooks and the merge driver call this shim instead of a path into the plugin's versioned
# cache, so a plugin update never leaves them pointing at a version that is gone. The scripts
# root is this repository when it is a Praxion checkout, else the installed plugin the registry
# names. When neither provides the script, the finalize dispatcher (which must never block git)
# warns once and exits 0; every other caller is refused with the cause and the fix.
#
# POSIX sh and python3 stdlib only (no jq): dash runs this, and a managed project has no more
# than a stock python3.

# The pre-rename registry key is still read, so a project onboarded before the rename keeps working.
REGISTRY_KEYS="praxion@bit-agora i-am@bit-agora"
NON_BLOCKING_SCRIPT="git-finalize-hook.sh"
# The merge driver is not a commit gate: its refusal must not suggest `git commit --no-verify`.
MERGE_DRIVER_SCRIPT="merge_driver_observations.py"
USER_REGISTRY="${HOME:-}/.claude/plugins/installed_plugins.json"
# Claude Code keeps its registry under CLAUDE_CONFIG_DIR when that is set; ~/.claude is the fallback.
CONFIG_DIR_REGISTRY="${CLAUDE_CONFIG_DIR:+$CLAUDE_CONFIG_DIR/plugins/installed_plugins.json}"

script_name="${1:-}"
if [ -z "$script_name" ] || [ "$script_name" != "${script_name##*/}" ]; then
  echo "praxion-run: usage: praxion-run <script-name> [args...] (a bare file name under Praxion's scripts/)" >&2
  exit 2
fi
shift

project_root="$(git rev-parse --show-toplevel 2>/dev/null)" || project_root=""

registry_label="~/.claude/plugins/installed_plugins.json"
if [ -n "$CONFIG_DIR_REGISTRY" ]; then
  registry_label="$CONFIG_DIR_REGISTRY or $registry_label"
fi

# A Praxion checkout's linked worktrees share its hooks, so they run its main working tree's
# scripts, not their own: a worktree branched before the dispatcher read PRAXION_HOOK_NAME would
# dispatch on its invocation name, which is then the dispatcher's own, and never finalize. The
# running worktree is the fallback when the main tree is no checkout (a bare repository or a
# submodule keeps its git directory where no working tree is).
checkout_root() {
  [ -n "$project_root" ] || return 1
  for candidate in "$(main_working_tree)" "$project_root"; do
    if [ -n "$candidate" ] && [ -f "$candidate/.claude-plugin/plugin.json" ] \
      && [ -f "$candidate/scripts/$script_name" ]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  return 1
}

# The parent of the common git directory, which is the main working tree's `.git`.
main_working_tree() {
  common_dir="$(cd "$project_root" && git rev-parse --git-common-dir 2>/dev/null)" || return 0
  (cd "$project_root" && cd "$common_dir" && cd .. && pwd -P) 2>/dev/null || :
}

# Registries are read in turn (CLAUDE_CONFIG_DIR's, then ~/.claude's) and the first install that
# provides the script wins. Within one registry an install scoped to this very repository outranks
# a user-scope one, which outranks one scoped to another repository; that last still runs when it
# is all there is, since its scripts run the same.
installed_plugin_root() {
  command -v python3 >/dev/null 2>&1 || return 1
  python3 -I - "$script_name" "$REGISTRY_KEYS" "$project_root" "$CONFIG_DIR_REGISTRY" "$USER_REGISTRY" <<'PY' 2>/dev/null
import json
import os
import sys

script, keys, project = sys.argv[1], sys.argv[2].split(), sys.argv[3]
registries = [path for path in sys.argv[4:] if path]


def entries(registry):
    try:
        with open(registry, encoding="utf-8") as handle:
            plugins = json.load(handle)["plugins"]
        found = [entry for key in keys for entry in plugins.get(key) or []]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    found = [entry for entry in found if isinstance(entry, dict)]
    here = os.path.realpath(project) if project else None

    def rank(entry):
        scope_path = entry.get("projectPath")
        if not isinstance(scope_path, str):
            return 1
        return 0 if here and os.path.realpath(scope_path) == here else 2

    return sorted(found, key=rank)


for registry in registries:
    for entry in entries(registry):
        root = entry.get("installPath")
        if isinstance(root, str) and os.path.isfile(os.path.join(root, "scripts", script)):
            print(root)
            sys.exit(0)
sys.exit(1)
PY
}

give_up() {
  if [ "$script_name" = "$NON_BLOCKING_SCRIPT" ]; then
    echo "praxion-run: skipped $script_name: $1. Reinstall the Praxion plugin to restore Praxion's git hooks." >&2
    exit 0
  fi
  echo "praxion-run: cannot run $script_name: $1." >&2
  echo "  Fix: install the Praxion plugin (claude plugin install praxion@bit-agora --scope user), then retry." >&2
  echo "  If this project no longer uses Praxion, delete the hook or merge driver that called this." >&2
  if [ "$script_name" != "$MERGE_DRIVER_SCRIPT" ]; then
    echo "  To commit once without a commit gate: git commit --no-verify" >&2
  fi
  exit 1
}

if root="$(checkout_root)" || root="$(installed_plugin_root)"; then
  # A Python script runs through the interpreter: a checkout does not always keep its execute bit.
  case "$script_name" in
    *.py)
      command -v python3 >/dev/null 2>&1 || give_up "python3 is not on PATH"
      exec python3 "$root/scripts/$script_name" "$@"
      ;;
    *) exec "$root/scripts/$script_name" "$@" ;;
  esac
fi
if command -v python3 >/dev/null 2>&1; then
  give_up "this repository is not a Praxion checkout and no installed Praxion plugin provides scripts/$script_name (registry: $registry_label)"
fi
give_up "python3 is not on PATH, and this repository is not a Praxion checkout"
