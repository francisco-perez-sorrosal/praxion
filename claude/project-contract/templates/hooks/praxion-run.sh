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

script_name="${1:-}"
if [ -z "$script_name" ] || [ "$script_name" != "${script_name##*/}" ]; then
  echo "praxion-run: usage: praxion-run <script-name> [args...] (a bare file name under Praxion's scripts/)" >&2
  exit 2
fi
shift

checkout_root() {
  top="$(git rev-parse --show-toplevel 2>/dev/null)" || return 1
  [ -f "$top/.claude-plugin/plugin.json" ] && [ -f "$top/scripts/$script_name" ] || return 1
  printf '%s\n' "$top"
}

installed_plugin_root() {
  command -v python3 >/dev/null 2>&1 || return 1
  python3 -I - "${HOME:-}/.claude/plugins/installed_plugins.json" "$script_name" "$REGISTRY_KEYS" <<'PY' 2>/dev/null
import json
import os
import sys

registry, script, keys = sys.argv[1], sys.argv[2], sys.argv[3].split()
try:
    with open(registry, encoding="utf-8") as handle:
        plugins = json.load(handle)["plugins"]
    for key in keys:
        for entry in plugins.get(key) or []:
            root = entry.get("installPath")
            if isinstance(root, str) and os.path.isfile(os.path.join(root, "scripts", script)):
                print(root)
                sys.exit(0)
except (OSError, ValueError, KeyError, TypeError, AttributeError):
    pass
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
  echo "  To commit once without a commit gate: git commit --no-verify" >&2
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
  give_up "this repository is not a Praxion checkout and no installed Praxion plugin provides scripts/$script_name (registry: ~/.claude/plugins/installed_plugins.json)"
fi
give_up "python3 is not on PATH, and this repository is not a Praxion checkout"
