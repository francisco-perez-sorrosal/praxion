#!/usr/bin/env bash
# The uninstall's questions about tools that may be shared, and its leftover context-hub cleanup.
#
# Sourced by lib/uninstall.sh, which every installer sources; must not be executed directly.
# Runs in the caller's scope and relies on what the sourcing installer defines: the output helpers
# (info, warn, step, fail, header), `ask`, the formatting variables (B, D, R), SCRIPT_DIR,
# MARKETPLACE_NAME, OBSIDIAN_PLUGIN_ID, plugin_is_installed, marketplace_is_registered and, for
# the Claude Code uninstall, legacy_chub_cleanup_claude. install.sh uses confirm_removal,
# offer_legacy_chub_home_and_package and legacy_chub_cleanup from here without the rest of the
# Claude Code uninstall.

# Guard against direct execution
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "Error: this script must be sourced, not executed directly." >&2
    exit 1
fi

# The plugin id install-obsidian-deps.sh manages.
# Checklist: change it together with its twin.
OBSIDIAN_PLUGIN_ID="obsidian@obsidian-skills"

# =============================================================================
# Shared tools the install may have added: each asked separately, kept without a yes
# =============================================================================

# An earlier Praxion left context-hub entries in the home's JSON files, ~/.chub and an npm package;
# asked for here so they sit with the other questions, before the plugin goes.
offer_legacy_chub_removal() {
    legacy_chub_cleanup_claude offer
    offer_legacy_chub_home_and_package
}

# The part of that offer every target shares, for install.sh's non-Claude-Code uninstalls.
offer_legacy_chub_home_and_package() {
    legacy_chub_cleanup offer
}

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
                || { warn "Marketplace removal failed"; return 1; }
        fi
    fi
}

uninstall_scc_cli() {
    if ! command -v scc &>/dev/null; then
        return
    fi
    confirm_removal "scc (the metrics tool)" \
        "Praxion's installer adds it; other tools of yours may use it." || return 0
    step "Removing scc..."
    if command -v brew &>/dev/null && brew list scc &>/dev/null; then
        brew uninstall scc 2>/dev/null \
            && info "scc removed (brew)" \
            || { warn "scc removal via brew failed"; return 1; }
    else
        warn "scc was likely installed via 'go install'; remove manually from \$(go env GOPATH)/bin"
        return 1
    fi
}

# ============================================================================
# LEGACY-CHUB-CLEANUP — transitional. Praxion no longer installs context-hub.
# Detects and offers to remove state that earlier Praxion installers wrote.
# Remove this function and every call site together; see the tech-debt row
# td-285 in .ai-state/TECH_DEBT_LEDGER.md. Do not cite ADR ids here.
# ============================================================================

# Prints the manual removal command for each present kind (used by both
# `report` mode and a non-TTY `offer`, so the two never drift apart).
# Must always return 0: called as a bare statement under `set -e`, and a
# `cond && cmd` tail whose cond is false would otherwise abort the caller.
_legacy_chub_cleanup_manual_commands() {
    local chub_home=$1 npm_global=$2
    if $chub_home; then
        step "rm -rf ~/.chub   # review first: may hold your annotations"
    fi
    if $npm_global; then
        step "npm uninstall -g @aisuite/chub"
    fi
}

_legacy_chub_cleanup_report() {
    local chub_home=$1 npm_global=$2
    printf "\n  ${B}Legacy context-hub (chub) state found:${R}\n"
    $chub_home && warn "~/.chub is still present"
    $npm_global && warn "@aisuite/chub is still installed globally (npm)"
    _legacy_chub_cleanup_manual_commands "$chub_home" "$npm_global"
}

_legacy_chub_cleanup_offer_chub_home() {
    $1 || return 0
    local entries
    entries="$(ls -1A "${HOME}/.chub" 2>/dev/null | tr '\n' ' ')"
    cat <<EOF

  ${B}Legacy context-hub data: ~/.chub${R}
      ${D}Holds chub CLI config and any saved annotations.${R}
      ${D}Contents: ${entries:-(empty)}${R}
EOF
    if [ -d "${HOME}/.chub/annotations" ]; then
        warn "~/.chub/annotations/ present — holds your saved doc annotations"
    fi
    if [ -f "${HOME}/.chub/config.yaml" ] && grep -q '^sources:' "${HOME}/.chub/config.yaml" 2>/dev/null; then
        warn "~/.chub/config.yaml configures custom sources beyond Praxion's default"
    fi
    printf "\n  ${B}[1] Keep${R}\n"
    if command -v chub &>/dev/null; then
        cat <<EOF
      ${D}Leave ~/.chub in place. Export annotations first if you want${R}
      ${D}them later: chub annotate --list > ~/chub-annotations.txt${R}
EOF
    else
        printf "      ${D}Leave ~/.chub in place.${R}\n"
    fi
    cat <<EOF
  ${B}[2] Remove${R}
      ${D}Delete ~/.chub.${R}
EOF
    ask 1 2
    if [ "$REPLY" -eq 2 ]; then
        rm -rf "${HOME}/.chub" && info "~/.chub removed" || { warn "~/.chub removal failed"; return 1; }
    else
        step "~/.chub kept"
    fi
}

_legacy_chub_cleanup_offer_npm_global() {
    $1 || return 0
    cat <<EOF

  ${B}Legacy context-hub CLI: @aisuite/chub (global npm package)${R}

  ${B}[1] Remove${R}
      ${D}npm uninstall -g @aisuite/chub${R}
  ${B}[2] Keep${R}
EOF
    ask 1 2
    if [ "$REPLY" -eq 1 ]; then
        npm uninstall -g @aisuite/chub 2>/dev/null \
            && info "chub CLI removed" \
            || { warn "chub CLI removal failed"; return 1; }
    else
        step "chub CLI kept"
    fi
}

# Detects leftover context-hub state written by earlier Praxion installers
# and either reports it (mode=report) or offers to remove it (mode=offer).
# Kinds owned here: chub-home (~/.chub), npm-global (@aisuite/chub via npm).
# Fails only when a removal the person asked for failed; the install paths report that and go on.
legacy_chub_cleanup() {
    local mode=$1
    case "$mode" in
        report|offer) ;;
        *) fail "legacy_chub_cleanup: invalid mode '$mode'" ;;
    esac

    local npm_global_present=false chub_home_present=false
    if command -v npm &>/dev/null; then
        npm ls -g --depth=0 @aisuite/chub &>/dev/null && npm_global_present=true
    elif command -v chub &>/dev/null; then
        warn "chub binary at $(command -v chub) not installed via npm; leaving it"
    fi
    [ -d "${HOME}/.chub" ] && chub_home_present=true

    if ! $chub_home_present && ! $npm_global_present; then
        return 0
    fi

    if [ "$mode" = "report" ]; then
        _legacy_chub_cleanup_report "$chub_home_present" "$npm_global_present"
        return 0
    fi

    if [ ! -t 0 ]; then
        warn "Non-interactive — leaving legacy context-hub state in place"
        _legacy_chub_cleanup_manual_commands "$chub_home_present" "$npm_global_present"
        return 0
    fi

    header "Legacy context-hub cleanup"
    local failed=0
    _legacy_chub_cleanup_offer_chub_home "$chub_home_present" || failed=1
    _legacy_chub_cleanup_offer_npm_global "$npm_global_present" || failed=1
    return "$failed"
}
