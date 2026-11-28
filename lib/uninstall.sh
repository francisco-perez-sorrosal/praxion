#!/usr/bin/env bash
# Uninstall paths of the Claude Code installer.
#
# Sourced by install_claude.sh and install.sh; must not be executed directly. Runs in the
# caller's scope and relies on what install_claude.sh defines (install.sh uses only
# confirm_removal, require_usable_home, run_uninstall_parts, the two shared-tool parts and the
# legacy context-hub cleanup, which need just the output helpers (`fail` included), `ask` and
# SCRIPT_DIR): SCRIPT_DIR,
# CLAUDE_CONFIG_DIR, PLUGIN_NAME, MARKETPLACE_NAME, PRAXION_BACKUP_SUFFIX,
# CLAUDE_MD_RENDERED, PERSONAL_INFO_ENV, the output helpers (info, warn, step,
# header, ask, B, D, R), and the helpers shared with the install and check
# paths (is_praxion_link, remove_stale_new_project_symlink, plugin_is_installed,
# marketplace_is_registered, legacy_chub_cleanup_claude). The parsers of `--yes` and `--purge`
# set UNINSTALL_ASSUME_YES and UNINSTALL_PURGE to true: the first answers the one question about
# what Praxion installed and owns (see confirm_owned_removals) and never one about a shared tool,
# the second makes the uninstall delete the declared user data instead of keeping it. Every
# function runs only after the whole script is parsed, so the sourcing line sits with the
# constants, ahead of those definitions.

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

# The whole uninstall, in the one order it must run. It shows what it would remove, read from
# the home now, and asks once before anything goes. The registered projects go first, while
# the plugin their commit gate needs is still installed; the plugin goes last, so it is never
# removed over a home that is half removed. A part fails when it could not remove what Praxion
# installed, or a shared tool the person agreed to remove; it stops the run there, named, and every
# part is safe to run again after the cause is fixed. A question the person declined, and a tool
# that is already gone, are not failures.
uninstall_claude_code() {
    require_usable_home
    header "Uninstalling Claude Code config"

    print_uninstall_inventory
    confirm_owned_removals || { step "Nothing was removed"; return 0; }

    run_uninstall_parts \
        "registered projects" release_registered_projects \
        "config links in ~/.claude" release_config_links \
        "the rendered CLAUDE.md" remove_rendered_config \
        "rule links in ~/.claude/rules" release_rule_links \
        "script links in ~/.local/bin" release_script_links \
        "the old new-project link" remove_stale_new_project_symlink \
        "Praxion's entries in settings.json" remove_praxion_settings_entries \
        "Phoenix and the dashboard" uninstall_phoenix_and_dashboard \
        "leftover context-hub state" offer_legacy_chub_removal \
        "the Obsidian plugin and the marketplace" offer_shared_tool_removals \
        "scc" uninstall_scc_cli \
        "the Python tooling" uninstall_python_tooling \
        "the declared user data" release_user_data \
        || return 1

    uninstall_plugin

    printf "\n"
    info "Uninstall complete"
}

# What `--uninstall --dry-run` runs: the inventory the real run starts with, and nothing else.
preview_uninstall_claude_code() {
    require_usable_home
    header "Uninstall preview: nothing is removed"
    print_uninstall_inventory
}

# The one question about everything Praxion installed and owns, answered by `--yes`. A closed
# stdin is a no, as for every question here; a shared tool or a link that is not Praxion's is
# never covered by it.
confirm_owned_removals() {
    [ "${UNINSTALL_ASSUME_YES:-false}" = true ] && return 0
    confirm_removal "everything listed above" \
        "Shared tools are asked separately afterwards, and a link that is not Praxion's stays."
}

# =============================================================================
# The inventory: what is there to remove, read from the home each time it runs
# =============================================================================

print_uninstall_inventory() {
    local settings_file="${HOME}/.claude/settings.json" roots
    step "Removed, as found in ${HOME} now:"
    print_count_line "$(config_link_candidates | count_praxion_links)" "config links in ~/.claude"
    print_count_line "$(rule_link_candidates | count_praxion_links)" "rule links in ~/.claude/rules"
    print_count_line "$(script_link_candidates | count_praxion_links)" "script links in ~/.local/bin"
    print_if_present "$CLAUDE_MD_RENDERED" "the rendered CLAUDE.md"
    print_if_present "$PERSONAL_INFO_ENV" "the saved personal identifiers"
    print_if_present "$settings_file" "Praxion's entries in ~/.claude/settings.json, if it holds any"
    print_if_present "${HOME}/Library/LaunchAgents/com.praxion.phoenix.plist" "the Phoenix launch agent"
    print_if_present "${HOME}/.praxion-dashboard" "the dashboard"
    print_if_present "${SCRIPT_DIR}/.venv" "Praxion's Python environment"
    if roots="$(registered_project_roots 2>/dev/null)"; then
        print_count_line "$(printf '%s' "$roots" | grep -c .)" "registered projects, each losing only this machine's machinery"
    else
        step "- registered projects: the registry is not readable, so the run touches none"
    fi
    step "- the plugin, after everything else"
    print_user_data_inventory
}

print_count_line() {
    [ "$1" -gt 0 ] || return 0
    step "- $1 $2"
}

print_if_present() {
    [ -e "$1" ] || [ -L "$1" ] || return 0
    step "- $2"
}

# Reads candidate paths on stdin and prints how many are Praxion's own links.
count_praxion_links() {
    local count=0 link
    while IFS= read -r link; do
        if is_praxion_link "$link"; then count=$((count + 1)); fi
    done
    printf '%s\n' "$count"
}

# The declared user data, which only `--purge` deletes: said for each that exists, with what
# happens to it. Data outside the home is named and never touched.
print_user_data_inventory() {
    local place path label fate="kept; --purge deletes it" listed=false
    [ "${UNINSTALL_PURGE:-false}" = true ] && fate="deleted for good"
    while IFS=$'\t' read -r place path label; do
        $listed || step "User data:"
        listed=true
        if [ "$place" = outside ]; then
            step "- ${label}: ${path}, outside ${HOME}, never touched"
        else
            step "- ${label}: ${path}, ${fate}"
        fi
    done < <(existing_user_data)
    if [ -n "${PRAXION_SIDECAR_ROOT:-}" ]; then
        step "- sidecars under PRAXION_SIDECAR_ROOT (${PRAXION_SIDECAR_ROOT}) are never touched"
    fi
}

# Prints "<inside|outside><tab><path><tab><label>" for each declared user data that exists,
# nothing else. The launcher recipes are looked for under XDG_CONFIG_HOME, which the code that
# writes them honors, and under the home's own ~/.config. Each is judged by where it really is
# (see place_of): one that leaves the home is `outside`, and no purge deletes it.
# Checklist: change this list together with where the data is written (_project_registry.py,
# _sidecar_cli.py, phoenix-ctl, praxion-parallel-ui).
existing_user_data() {
    local home path label
    home="$(resolved_home)" || return 1
    {
        printf '%s\t%s\n' "${HOME}/.praxion" "the sidecar repositories and the project registry"
        printf '%s\t%s\n' "${HOME}/.phoenix" "the Phoenix data"
        printf '%s\t%s\n' "${HOME}/.config/praxion-parallel" "the launcher recipes"
        [ -z "${XDG_CONFIG_HOME:-}" ] \
            || printf '%s\t%s\n' "${XDG_CONFIG_HOME}/praxion-parallel" "the launcher recipes"
    } | awk -F'\t' '!seen[$1]++' | while IFS=$'\t' read -r path label; do
        if [ -e "$path" ] || [ -L "$path" ]; then
            printf '%s\t%s\t%s\n' "$(place_of "$path" "$home")" "$path" "$label"
        fi
    done
}

# An uninstall deletes under HOME, so it refuses at its start unless HOME is a real folder. The
# declared user data travels as tab-separated lines, so a tab or a newline in HOME or
# XDG_CONFIG_HOME would split a path and could pick another folder in the home: refused too.
require_usable_home() {
    resolved_home >/dev/null \
        || fail "HOME ('${HOME:-}') is empty, relative or the root of the machine, so nothing is uninstalled."
    case "${HOME}${XDG_CONFIG_HOME:-}" in
        *$'\t'* | *$'\n'*)
            fail "HOME or XDG_CONFIG_HOME holds a tab or a newline, so nothing is uninstalled." ;;
    esac
}

# Prints HOME as the filesystem has it, symlinks resolved; fails for a home that is empty,
# relative, missing, or the root in any spelling (/, //, ///).
resolved_home() {
    local home
    case "${HOME:-}" in /*) ;; *) return 1 ;; esac
    home="$(cd -P -- "$HOME" 2>/dev/null && pwd -P)" || return 1
    [ -n "${home//\//}" ] || return 1
    printf '%s\n' "$home"
}

# Prints the absolute path $1 with its symlinks and `..` resolved. The part that does not exist
# yet is kept as written, on the nearest existing ancestor; it fails when that part holds a `..`,
# which no ancestor can resolve, or when $1 is relative.
resolved_path() {
    local path="$1" rest="" physical
    case "$path" in /*) ;; *) return 1 ;; esac
    until physical="$(cd -P -- "$path" 2>/dev/null && pwd -P)"; do
        rest="/$(basename "$path")${rest}"
        path="$(dirname "$path")"
    done
    case "$rest" in */..|*/../*) return 1 ;; esac
    printf '%s%s\n' "${physical%/}" "$rest"
}

# Prints `inside` when the folder holding $1 is, once resolved, the resolved home $2 or below it,
# and `outside` otherwise, also when that cannot be told. $1 itself may be a link: a deletion
# removes the link and never follows it.
place_of() {
    local parent
    if parent="$(resolved_path "$(dirname "$1")")" && { [ "$parent" = "$2" ] || [[ "$parent" == "$2"/* ]]; }; then
        echo inside
    else
        echo outside
    fi
}

# Deletes the declared user data inside the home when `--purge` was given and says what stays
# otherwise.
release_user_data() {
    local place path label
    while IFS=$'\t' read -r place path label; do
        if [ "$place" = outside ]; then
            step "Kept ${label}: ${path} is outside ${HOME}"
        elif [ "${UNINSTALL_PURGE:-false}" = true ]; then
            rm -rf "$path" || { warn "Could not delete ${label}: ${path}"; return 1; }
            info "Deleted ${label}: ${path}"
        else
            step "Kept ${label}: ${path} (--purge deletes it)"
        fi
    done < <(existing_user_data)
}

# Runs each part, given as label and function pairs, in a subshell under `set -e` so a part
# that fails midway stops there instead of carrying on. The first failure ends the run, names the
# part and returns 1; the parts after it do not run.
run_uninstall_parts() {
    local label part status
    while [ $# -gt 0 ]; do
        label="$1" part="$2"
        shift 2
        set +e
        ( set -e; "$part" )
        status=$?
        set -e
        if [ "$status" -ne 0 ]; then
            warn "The uninstall stopped at: ${label}"
            step "Nothing after it ran and the plugin is still installed. Fix the cause and run the uninstall again."
            return 1
        fi
    done
}

# =============================================================================
# Registered projects: this machine's machinery goes, the project's own files stay
# =============================================================================

# Lists every project in the registry and what happens to it, then runs
# `praxion-project remove --local-only --yes` in each. A path is acted on only when it can be
# confirmed (confirm_project_removal); one that cannot is listed, skipped and left exactly as it
# is. A removal that fails is named and does not stop the others, but it fails the part, so the
# uninstall stops before the plugin.
release_registered_projects() {
    local tool="${SCRIPT_DIR}/scripts/praxion-project" roots root reason confirmed="" failed=0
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
            || { warn "Could not remove Praxion's local machinery from ${root}"; failed=1; }
    done <<< "$confirmed"
    return "$failed"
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

# The places the install links into, one candidate path per line. The releases below and the
# inventory both read these, so what is listed is what is removed.
config_link_candidates() {
    local list_file="${CLAUDE_CONFIG_DIR}/config_items.txt" item
    [ -f "$list_file" ] || return 0
    while IFS= read -r item || [ -n "$item" ]; do
        [ -z "$item" ] || printf '%s\n' "${HOME}/.claude/${item}"
    done < "$list_file"
}

rule_link_candidates() {
    local rules_dir="${HOME}/.claude/rules" link
    [ -d "$rules_dir" ] || return 0
    while IFS= read -r link; do
        # A backup of a link is itself a link: it comes back by its original's restore.
        case "$link" in *"$PRAXION_BACKUP_SUFFIX") continue ;; esac
        printf '%s\n' "$link"
    done < <(find "$rules_dir" -type l)
}

# Every link into scripts/, whatever the filter says today: a link an earlier installer made
# under an older filter is still ours.
script_link_candidates() {
    local script
    for script in "${SCRIPT_DIR}/scripts"/*; do
        printf '%s\n' "${HOME}/.local/bin/$(basename "$script")"
    done
}

release_config_links() {
    local link
    while IFS= read -r link; do
        release_praxion_link "$link" "${link#"${HOME}"/.claude/}"
    done < <(config_link_candidates)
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

release_rule_links() {
    local rules_dir="${HOME}/.claude/rules" link
    [ -d "$rules_dir" ] || return 0
    while IFS= read -r link; do
        release_praxion_link "$link" "rules/${link#"${rules_dir}"/}"
    done < <(rule_link_candidates)
    remove_empty_folders "$rules_dir" || { warn "Could not remove the empty folders under rules/"; return 1; }
}

# Removes every empty folder under $1, itself included when it ends up empty. Succeeds only when
# none is left: `find -delete` reports a folder it could not remove differently on BSD and GNU.
remove_empty_folders() {
    find "$1" -type d -empty -delete 2>/dev/null || true
    [ -z "$(find "$1" -type d -empty 2>/dev/null)" ]
}

release_script_links() {
    local link
    while IFS= read -r link; do
        release_praxion_link "$link" "$(basename "$link") in ~/.local/bin/"
    done < <(script_link_candidates)
}

# The last part of the uninstall (see uninstall_claude_code). It asks `claude` whether or not the
# install left a record of the plugin, because the plugin may have been installed by hand; a
# refusal then means it was not there, which is not a failure.
uninstall_plugin() {
    command -v claude &>/dev/null || { step "claude is not installed, so there is no plugin to remove"; return 0; }
    step "Uninstalling plugin..."
    if claude plugin uninstall "$PLUGIN_NAME" 2>/dev/null; then
        info "Plugin removed"
    elif plugin_is_installed; then
        warn "Plugin removal failed"
        return 1
    else
        step "The plugin was not installed"
    fi
}

# =============================================================================
# ~/.claude/settings.json: only the entries Praxion added
# =============================================================================

# Removes the hooks earlier Praxion versions registered and the plugin-directory grant; the
# user's own and other tools' entries stay, and containers left empty are dropped. Unreadable
# JSON is left untouched.
remove_praxion_settings_entries() {
    local settings_file="${HOME}/.claude/settings.json" result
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
        "${SCRIPT_DIR}/scripts/phoenix-ctl" uninstall 2>/dev/null \
            || { warn "Phoenix removal failed"; return 1; }
    fi
    if [ -d "${HOME}/.praxion-dashboard" ]; then
        "${SCRIPT_DIR}/scripts/praxion-dashboard" uninstall --yes 2>/dev/null \
            || { warn "Dashboard removal failed"; return 1; }
    fi
}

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

uninstall_python_tooling() {
    if [ -d "${SCRIPT_DIR}/.venv" ]; then
        step "Removing Praxion .venv..."
        rm -rf "${SCRIPT_DIR}/.venv" \
            && info "Praxion .venv removed" \
            || { warn ".venv removal failed"; return 1; }
    fi
    if command -v uv &>/dev/null; then
        step "uv is a user-wide tool (not auto-removing). Remove manually if desired:"
        step "  rm -rf ~/.local/bin/uv ~/.local/share/uv ~/.cache/uv"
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
