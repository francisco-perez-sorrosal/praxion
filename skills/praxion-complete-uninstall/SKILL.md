---
name: praxion-complete-uninstall
description: Remove Praxion from this machine, the pair of /praxion-complete-install — check its state, ask whether your Praxion data goes too, then hand you the exact command to run in your own terminal. It lists what goes, asks before removing, and takes the plugin out last.
allowed-tools: [Bash]
disable-model-invocation: true
---

<!-- LEGACY-CHUB-CLEANUP: when the shim is deleted, also drop this sentence and step 3 below's "legacy remnants" clause. -->
Remove what Praxion put on this machine: the rule and script links, the rendered `~/.claude/CLAUDE.md`, the local hooks of each registered project, Praxion's entries in `~/.claude/settings.json`, any leftover state from earlier Praxion versions, and finally the plugin itself. This skill checks the state, asks the one question that decides a flag, and hands you the exact `install.sh` command to run in your own terminal. It removes nothing itself: the plugin it would remove is the one running it.

The same command serves a clone install: `./install.sh --uninstall` from the checkout runs the identical sequence.

## Procedure

1. **Resolve the plugin root and run the read-only health check.** One block does both: it takes the root Claude Code substituted for the plugin-root token, else the install path the plugin registry records for Praxion, and runs the check from there. Text that was not substituted is only ever data to it, and it never lists the plugin cache.

```bash
root=$(cat <<'PRAXION_ROOT'
${CLAUDE_PLUGIN_ROOT}
PRAXION_ROOT
)
[ -d "$root" ] || root=$(python3 - <<'PY'
import json, os

registry = os.path.expanduser("~/.claude/plugins/installed_plugins.json")
try:
    with open(registry, encoding="utf-8") as f:
        plugins = json.load(f)["plugins"]
    entries = [e for key, listed in plugins.items() if key.startswith("praxion@") for e in listed]
    entries.sort(key=lambda e: e.get("scope") != "user")
    print(next(e["installPath"] for e in entries
               if isinstance(e.get("installPath"), str) and os.path.isdir(e["installPath"])))
except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration):
    pass
PY
)
if [ -n "$root" ]; then
  echo "Praxion plugin root: $root"
  "$root/install.sh" code --check
else
  echo "Praxion plugin not found — nothing to uninstall"
fi
```

   If it prints "Praxion plugin not found" (plugin not installed), stop there: there is no plugin to hand a command from. A clone install is removed with `./install.sh --uninstall` from the checkout, in your own terminal.

2. **Summarize what the check reported:** which rule and script links point at the plugin cache and would be removed, plus any leftover legacy remnants it warns about. `--check` is read-only — it never prompts and never writes.

3. **Ask the one question that decides a flag:** whether Praxion's own data goes too. That data is the sidecar repositories under `~/.praxion/sidecars` (the repositories behind sidecar-placement projects), the project registry, the Phoenix traces and the launcher recipes. The default is to keep it; deleting it is permanent. Everything else is asked in the terminal, where the person answers: each shared tool the install added (scc, the Obsidian plugin, the `bit-agora` marketplace) separately, and the one question that covers everything else the list shows.

4. **Hand the user the exact command to run in their own terminal, after closing every Claude Code session:** <!-- LEGACY-CHUB-CLEANUP -->

   ```text
   "<resolved-plugin-root>/install.sh" code --complete-uninstall
   ```

   Substitute `<resolved-plugin-root>` with the root the block printed, and append `--purge` when the person chose to delete the data. Say what the command does: it lists what it would remove, read from the home at that moment, and asks once before removing anything. It takes each registered project's local hooks and git config only, never a committed file, so a project missing from the registry keeps its local hooks and its commits are refused until it is registered with `praxion-project list --scan <folder>` or its hook is deleted. It removes the plugin last, so no separate `claude plugin uninstall praxion` follows; if a part fails it stops before the plugin, names the part, and rerunning the command after the cause is fixed is safe. Adding `--dry-run` prints the list and changes nothing.

   The prompts need an interactive terminal. This skill's own Bash tool invocation has no TTY, so running `--complete-uninstall` from here would abort at the first prompt (stdin EOF), and the plugin it removes is the one this session runs: never run it yourself; only run `--check`.

## Safety

Only links that **point at the plugin cache** (`${CLAUDE_PLUGIN_ROOT}/...`) or at a Praxion checkout are removed. Rules or scripts from other sources in `~/.claude/rules/` or `~/.local/bin/` are left alone, and a `~/.claude/CLAUDE.md` that is your own regular file stays. Your data goes only with `--purge`.

## Idempotence

Safe to re-run. After the first run of the printed command, a second run finds nothing to remove and exits cleanly.
