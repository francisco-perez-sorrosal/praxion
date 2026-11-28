#!/usr/bin/env bash
# Uninstall paths of the Claude Code installer.
#
# Sourced by install_claude.sh and install.sh; must not be executed directly. Runs in the
# caller's scope and relies on what install_claude.sh defines (install.sh uses only
# confirm_removal, which needs just the output helpers): SCRIPT_DIR,
# CLAUDE_CONFIG_DIR, PLUGIN_NAME, MARKETPLACE_NAME, PRAXION_BACKUP_SUFFIX,
# CLAUDE_MD_RENDERED, PERSONAL_INFO_ENV, the output helpers (info, warn, step,
# header, ask, B, D, R), and the helpers shared with the install and check
# paths (is_praxion_link, remove_stale_new_project_symlink, plugin_is_installed,
# marketplace_is_registered, legacy_chub_cleanup_claude). The parsers of `--yes` set
# UNINSTALL_ASSUME_YES=true: it accepts the removal of what Praxion installed and owns, and
# no function here reads it for a shared tool. Every function runs only after the whole
# script is parsed, so the sourcing line sits with the constants, ahead of those definitions.

# Guard against direct execution
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "Error: this script must be sourced, not executed directly." >&2
    exit 1
fi

# The one grant the install adds to settings.json (install_plugin_permissions in
# install_claude.sh), and the plugin id install-obsidian-deps.sh manages.
# Checklist: change each together with its twin.
# shellcheck disable=SC2088  # the entry is the literal text, tilde included
PLUGIN_PERMISSION_ENTRY="~/.claude/plugins/**"
OBSIDIAN_PLUGIN_ID="obsidian@obsidian-skills"

# =============================================================================
# Uninstall
# =============================================================================

uninstall_claude_code() {
    header "Uninstalling Claude Code config"

    # First, while the plugin's tools still work: a project's commit gate needs the plugin.
    release_registered_projects

    # What the install linked into the home goes only when it is Praxion's: a
    # link is Praxion's when it points into a Praxion tree, and whatever else
    # stands at those paths is the person's and stays (release_praxion_link).
    release_config_links
    remove_rendered_config

    release_rule_links "${HOME}/.claude/rules"

    uninstall_plugin

    release_script_links
    remove_stale_new_project_symlink

    remove_praxion_settings_entries "${HOME}/.claude/settings.json"

    # LEGACY-CHUB-CLEANUP: offer to remove any leftover context-hub state
    # from ~/.claude.json and the legacy ~/.claude/settings.json location.
    legacy_chub_cleanup_claude offer

    uninstall_phoenix_and_dashboard
    offer_shared_tool_removals

    printf "\n"
    info "Uninstall complete"
}

# =============================================================================
# Registered projects: this machine's machinery goes, the project's own files stay
# =============================================================================

# Lists every project in the registry and what happens to it, then runs
# `praxion-project remove --local-only --yes` in each. A path is acted on only when it can be
# confirmed (confirm_project_removal); one that cannot is listed, skipped and left exactly as it
# is. A removal that fails is named and does not stop the others.
release_registered_projects() {
    local tool="${SCRIPT_DIR}/scripts/praxion-project" roots root reason confirmed=""
    step "Registered projects"
    if ! roots="$(registered_project_roots)"; then
        warn "The project registry is not readable, so no project is touched"
        roots=""
    fi
    if [ -n "$roots" ]; then
        step "Each loses only this machine's machinery: its hooks and git settings go, a replaced hook comes back byte-identical, and its committed files are never touched. A full removal is 'praxion-project remove', run in that project."
    fi
    while IFS= read -r root; do
        [ -z "$root" ] && continue
        if reason="$(confirm_project_removal "$tool" "$root")"; then
            step "${root}: local machinery will be removed"
            confirmed="${confirmed}${root}"$'\n'
        else
            warn "${root}: skipped, ${reason}"
        fi
    done <<< "$roots"
    step "A project that is not registered keeps its local machinery, and its commit gate refuses with a message naming the missing plugin"
    step "'praxion-project list --scan <folder>' registers such projects: run it before the uninstall"
    while IFS= read -r root; do
        [ -z "$root" ] && continue
        "$tool" remove -C "$root" --local-only --yes \
            || warn "Could not remove Praxion's local machinery from ${root}"
    done <<< "$confirmed"
}

# Prints the registered roots, one per line; nothing for a machine without a registry. Reads
# through the registry's own parser so the two cannot disagree about its shape.
registered_project_roots() {
    python3 - "${SCRIPT_DIR}/scripts" "${HOME}" <<'PYEOF'
import sys
from pathlib import Path

scripts, home = sys.argv[1:3]
sys.path.insert(0, scripts)
from _project_registry import RegistryUnreadable, read_registry, registry_file

try:
    registry = read_registry(registry_file(Path(home)))
except RegistryUnreadable as problem:
    print(problem.cause, file=sys.stderr)
    sys.exit(1)
for entry in registry.entries:
    print(entry.root)
PYEOF
}

# Succeeds, printing nothing, when the project at $2 is certainly the one registered: an
# absolute path that exists and is the top of its own git repository, whose Praxion state the
# tool reads. Otherwise fails, printing the reason. A path inside some other repository is not
# confirmed: `-C` would resolve it to that repository.
#
# Arguments:
#   $1 — tool: absolute path of praxion-project
#   $2 — root: the registered path
confirm_project_removal() {
    local tool="$1" root="$2" top output status=0
    case "$root" in /*) ;; *) echo "its path is not absolute"; return 1 ;; esac
    [ -d "$root" ] || { echo "the folder no longer exists"; return 1; }
    top="$(git -C "$root" rev-parse --show-toplevel 2>/dev/null)" \
        || { echo "it is not a git repository"; return 1; }
    [ "$(cd "$top" && pwd -P)" = "$(cd "$root" && pwd -P)" ] \
        || { echo "it is inside another repository, not the top of its own"; return 1; }
    output="$("$tool" remove -C "$root" --local-only --dry-run 2>&1)" || status=$?
    # 0 and 1 are a plan, with or without changes; anything higher is a refusal or an error.
    if [ "$status" -gt 1 ]; then
        echo "its Praxion state cannot be confirmed: $(printf '%s\n' "$output" | sed -n '/./{p;q;}')"
        return 1
    fi
}

# =============================================================================
# What the install linked into the home: removed by ownership, restored from backups
# =============================================================================

# Removes the link at $1 when it is Praxion's own, then puts back what the install kept
# beside it ("$1.pre-praxion", see back_up_before_replacing). A link that points elsewhere, a
# file and a directory are the person's: kept, and said so. A failed removal is named and ends
# the script (set -e), so the plugin is never removed over a half-removed home.
#
# Arguments:
#   $1 — link: absolute path of the candidate
#   $2 — label: short name for the notes
release_praxion_link() {
    local link="$1" label="$2"
    local backup="${link}${PRAXION_BACKUP_SUFFIX}"
    [ -L "$link" ] || return 0
    if ! is_praxion_link "$link"; then
        step "Kept ${label}: it points outside Praxion"
        return 0
    fi
    rm "$link" || { warn "Could not remove ${label}"; return 1; }
    info "Removed ${label}"
    if [ -e "$backup" ] || [ -L "$backup" ]; then
        mv "$backup" "$link" || { warn "Could not restore ${label} from ${backup}"; return 1; }
        info "Restored ${label} from ${backup}"
    fi
}

release_config_links() {
    local list_file="${CLAUDE_CONFIG_DIR}/config_items.txt" item
    [ -f "$list_file" ] || return 0
    while IFS= read -r item || [ -n "$item" ]; do
        [ -z "$item" ] && continue
        release_praxion_link "${HOME}/.claude/${item}" "$item"
    done < "$list_file"
}

# Gitignored output of the install, regenerated cleanly on the next one.
remove_rendered_config() {
    if [ -f "$CLAUDE_MD_RENDERED" ]; then
        rm "$CLAUDE_MD_RENDERED"
        info "Removed rendered CLAUDE.md"
    fi
    if [ -f "$PERSONAL_INFO_ENV" ]; then
        rm "$PERSONAL_INFO_ENV"
        info "Removed $(basename "$PERSONAL_INFO_ENV")"
    fi
}

# Arguments:
#   $1 — rules_dir: absolute path of the rules directory in the home
release_rule_links() {
    local rules_dir="$1" link
    [ -d "$rules_dir" ] || return 0
    while IFS= read -r link; do
        # A backup of a link is itself a link: it comes back by its original's restore.
        case "$link" in *"$PRAXION_BACKUP_SUFFIX") continue ;; esac
        release_praxion_link "$link" "rules/${link#"${rules_dir}"/}"
    done < <(find "$rules_dir" -type l)
    find "$rules_dir" -type d -empty -delete
}

# Every link into scripts/, whatever the filter says today: a link an earlier installer made
# under an older filter is still ours.
release_script_links() {
    local bin_dir="${HOME}/.local/bin" script name
    for script in "${SCRIPT_DIR}/scripts"/*; do
        name="$(basename "$script")"
        release_praxion_link "${bin_dir}/${name}" "${name} in ~/.local/bin/"
    done
}

uninstall_plugin() {
    if command -v claude &>/dev/null && plugin_is_installed; then
        step "Uninstalling plugin..."
        claude plugin uninstall "$PLUGIN_NAME" 2>/dev/null \
            && info "Plugin removed" \
            || warn "Plugin removal failed"
    fi
}

# =============================================================================
# ~/.claude/settings.json: only the entries Praxion added
# =============================================================================

# Removes the hooks earlier Praxion versions registered and the plugin-directory grant; the
# user's own and other tools' entries stay, and containers left empty are dropped. Unreadable
# JSON is left untouched.
#
# Arguments:
#   $1 — settings_file: absolute path of settings.json
remove_praxion_settings_entries() {
    local settings_file="$1" result
    [ -f "$settings_file" ] || return 0
    if result="$(python3 "${SCRIPT_DIR}/lib/settings_hooks.py" remove "$settings_file" 2>/dev/null)"; then
        info "settings.json: ${result}"
    fi
    if result="$(remove_plugin_permission_grant "$settings_file" 2>/dev/null)"; then
        [ "$result" -eq 0 ] || info "settings.json: removed the ${PLUGIN_PERMISSION_ENTRY} access grant"
    else
        warn "settings.json: not readable as JSON, so its permissions are left as they are"
    fi
}

# Prints how many grants were removed (0 or 1); writes nothing when there is none.
remove_plugin_permission_grant() {
    python3 - "$1" "$PLUGIN_PERMISSION_ENTRY" <<'PYEOF'
import json, sys

path, entry = sys.argv[1:3]
with open(path) as handle:
    settings = json.load(handle)
if not isinstance(settings, dict):
    sys.exit(1)

permissions = settings.get("permissions")
directories = permissions.get("additionalDirectories") if isinstance(permissions, dict) else None
if not isinstance(directories, list) or entry not in directories:
    print(0)
    sys.exit(0)

directories.remove(entry)
if not directories:
    del permissions["additionalDirectories"]
if not permissions:
    del settings["permissions"]
with open(path, "w") as handle:
    json.dump(settings, handle, indent=2)
    handle.write("\n")
print(1)
PYEOF
}

# =============================================================================
# Praxion's own services: each through its own uninstaller
# =============================================================================

uninstall_phoenix_and_dashboard() {
    if [ -f "${HOME}/Library/LaunchAgents/com.praxion.phoenix.plist" ]; then
        "${SCRIPT_DIR}/scripts/phoenix-ctl" uninstall 2>/dev/null || warn "Phoenix removal failed"
    fi
    if [ -d "${HOME}/.praxion-dashboard" ]; then
        "${SCRIPT_DIR}/scripts/praxion-dashboard" uninstall --yes 2>/dev/null \
            || warn "Dashboard removal failed"
    fi
}

# =============================================================================
# Shared tools the install may have added: each asked separately, kept without a yes
# =============================================================================

# Asks once about $1. Only a typed yes removes: `--yes` never answers for a tool the person may
# use outside Praxion, and a closed stdin or anything else is no. Nothing in this section, nor in
# install.sh's scc removal, removes a shared tool without passing through here.
#
# Arguments:
#   $1 — what: the thing that would be removed
#   $2 — why: one line on why the person may want it kept
confirm_removal() {
    local what="$1" why="$2" answer=""
    printf "\n  ${B}Remove %s?${R}\n      ${D}%s${R}\n" "$what" "$why"
    printf "      [y/N]: "
    read -r answer || true
    case "$answer" in
        y|Y|yes|YES) return 0 ;;
        *) printf "\n"; step "Kept ${what}"; return 1 ;;
    esac
}

# Obsidian plugin and the marketplace; scc is asked by install.sh, which owns it, and uv is a notice.
offer_shared_tool_removals() {
    command -v claude &>/dev/null || return 0
    if claude plugin list 2>/dev/null | grep -q "${OBSIDIAN_PLUGIN_ID}"; then
        if confirm_removal "the Obsidian plugin (${OBSIDIAN_PLUGIN_ID})" \
            "Praxion's installer adds it; your notes outside Praxion may use it."; then
            bash "${SCRIPT_DIR}/scripts/install-obsidian-deps.sh" --uninstall
        fi
    fi
    if marketplace_is_registered; then
        if confirm_removal "the ${MARKETPLACE_NAME} plugin marketplace" \
            "Praxion is published from it; other plugins of yours may come from it too."; then
            claude plugin marketplace remove "$MARKETPLACE_NAME" \
                && info "Marketplace ${MARKETPLACE_NAME} removed" \
                || warn "Marketplace removal failed"
        fi
    fi
}

complete_uninstall_from_plugin() {
    header "Praxion Complete Uninstall (symlinks only)"

    printf "\n  This removes the rules and script symlinks installed by\n"
    printf "  '--complete-install'. The plugin body stays installed — use\n"
    printf "  'claude plugin uninstall praxion' to remove it separately.\n\n"
    printf "  You will be prompted before each removal.\n\n"

    # ---- Rules symlinks ----
    local rules_dir="${HOME}/.claude/rules"
    if [ -d "$rules_dir" ]; then
        printf "  ${B}[1] Remove Praxion rule symlinks from ~/.claude/rules/?${R}\n"
        printf "      ${D}Only removes links that target the plugin cache —\n"
        printf "      rules from other sources are left alone.${R}\n"
        printf "  ${B}[2] Skip${R}\n"
        ask 1 2
        if [ "$REPLY" -eq 1 ]; then
            local removed=0
            while IFS= read -r link; do
                local target
                target="$(readlink "$link" 2>/dev/null)" || continue
                if [[ "$target" == "${SCRIPT_DIR}"* ]]; then
                    rm "$link"
                    removed=$((removed + 1))
                fi
            done < <(find "$rules_dir" -type l 2>/dev/null)
            info "Rules: ${removed} symlink(s) removed"
            find "$rules_dir" -type d -empty -delete 2>/dev/null || true
        else
            step "Rules skipped"
        fi
    fi

    # ---- Script symlinks ----
    local bin_dir="${HOME}/.local/bin"
    if [ -d "$bin_dir" ]; then
        printf "\n  ${B}[1] Remove Praxion CLI script symlinks from ~/.local/bin/?${R}\n"
        printf "      ${D}Only removes links that target the plugin cache.${R}\n"
        printf "  ${B}[2] Skip${R}\n"
        ask 1 2
        if [ "$REPLY" -eq 1 ]; then
            local removed=0
            while IFS= read -r link; do
                local target
                target="$(readlink "$link" 2>/dev/null)" || continue
                if [[ "$target" == "${SCRIPT_DIR}"* ]]; then
                    rm "$link"
                    removed=$((removed + 1))
                fi
            done < <(find "$bin_dir" -maxdepth 1 -type l 2>/dev/null)
            info "Scripts: ${removed} symlink(s) removed"
        else
            step "Scripts skipped"
        fi
    fi

    # ---- LEGACY-CHUB-CLEANUP: offer to remove any leftover context-hub state ----
    legacy_chub_cleanup_claude offer

    printf "\n"
    info "Praxion complete uninstall done"
    step "Plugin body still installed — run 'claude plugin uninstall praxion' to remove it"
}
