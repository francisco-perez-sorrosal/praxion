#!/usr/bin/env bash
# Uninstall paths of the Claude Code installer.
#
# Sourced by install_claude.sh; must not be executed directly. Runs in the
# caller's scope and relies on what install_claude.sh defines: SCRIPT_DIR,
# CLAUDE_CONFIG_DIR, PLUGIN_NAME, CLAUDE_MD_RENDERED, PERSONAL_INFO_ENV, the
# output helpers (info, warn, step, header, ask), and the helpers shared with
# the install and check paths (remove_stale_new_project_symlink,
# plugin_is_installed, legacy_chub_cleanup_claude). Both functions run only
# after the whole script is parsed, so the sourcing line sits with the
# constants, ahead of those definitions.

# Guard against direct execution
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "Error: this script must be sourced, not executed directly." >&2
    exit 1
fi

# =============================================================================
# Uninstall
# =============================================================================

uninstall_claude_code() {
    header "Uninstalling Claude Code config"

    local dest_dir="${HOME}/.claude"

    # Remove config symlinks (same list as config_items.txt)
    local list_file="${CLAUDE_CONFIG_DIR}/config_items.txt"
    if [ -f "$list_file" ]; then
        while IFS= read -r item || [ -n "$item" ]; do
            [ -z "$item" ] && continue
            local target="$dest_dir/$item"
            if [ -L "$target" ]; then
                rm "$target"
                info "Removed $item"
            fi
        done < "$list_file"
    fi

    # Remove rendered CLAUDE.md + saved personal info (both gitignored —
    # regenerated cleanly on next install).
    if [ -f "$CLAUDE_MD_RENDERED" ]; then
        rm "$CLAUDE_MD_RENDERED"
        info "Removed rendered CLAUDE.md"
    fi
    if [ -f "$PERSONAL_INFO_ENV" ]; then
        rm "$PERSONAL_INFO_ENV"
        info "Removed $(basename "$PERSONAL_INFO_ENV")"
    fi

    # Remove rule symlinks
    local rules_dir="${dest_dir}/rules"
    if [ -d "$rules_dir" ]; then
        find "$rules_dir" -type l -delete 2>/dev/null
        find "$rules_dir" -type d -empty -delete 2>/dev/null
        info "Removed rule symlinks"
    fi

    # Uninstall plugin
    if command -v claude &>/dev/null && plugin_is_installed; then
        step "Uninstalling plugin..."
        claude plugin uninstall "$PLUGIN_NAME" 2>/dev/null \
            && info "Plugin removed" \
            || warn "Plugin removal failed"
    fi

    # Remove every link into scripts/, whatever the filter says today: a link an
    # earlier installer made under an older filter (dec-042) is still ours.
    local bin_dir="${HOME}/.local/bin"
    for script in "${SCRIPT_DIR}/scripts"/*; do
        local name
        name="$(basename "$script")"
        if [ -L "${bin_dir}/${name}" ] && [ "$(readlink "${bin_dir}/${name}")" = "$script" ]; then
            rm "${bin_dir}/${name}"
            info "Removed ${name} from ~/.local/bin/"
        fi
    done

    # Remove new-project entry (lives at repo root, not scripts/)
    remove_stale_new_project_symlink

    # Remove only the hooks earlier Praxion versions registered in
    # settings.json; the user's own and other tools' hooks there stay.
    local settings_file="${HOME}/.claude/settings.json"
    if [ -f "$settings_file" ]; then
        local hooks_result
        if hooks_result="$(python3 "${SCRIPT_DIR}/lib/settings_hooks.py" remove "$settings_file" 2>/dev/null)"; then
            info "settings.json: ${hooks_result}"
        fi
    fi

    # LEGACY-CHUB-CLEANUP: offer to remove any leftover context-hub state
    # from ~/.claude.json and the legacy ~/.claude/settings.json location.
    legacy_chub_cleanup_claude offer

    # Uninstall Phoenix daemon
    if [ -f "${HOME}/Library/LaunchAgents/com.praxion.phoenix.plist" ]; then
        "${SCRIPT_DIR}/scripts/phoenix-ctl" uninstall 2>/dev/null || true
    fi

    printf "\n"
    info "Uninstall complete"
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
