#!/usr/bin/env bash
# Install Cursor-facing artifacts from this repo.
# Repo remains source of truth; this script creates symlinks and generated files.
#
# Usage (from this repo root, or via install.sh):
#   ./install_cursor.sh [path]              # Install (user or path)
#   ./install_cursor.sh [path] --dry-run   # Show what would be installed
#   ./install_cursor.sh [path] --check     # Verify installation health
#   ./install_cursor.sh [path] --uninstall # Remove what the install linked and wrote
#   --dry-run and --status are equivalent (dry-run is canonical).
#
# MCP servers in mcp.json always point at this repo (task-chronograph, agents).

set -eo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$SCRIPT_DIR"
CURSOR_CONFIG_DIR="$REPO_ROOT/cursor/config"

# Shared linking helpers (rules linking used by both Claude and Cursor installers)
# shellcheck source=lib/install_shared.sh
source "${SCRIPT_DIR}/lib/install_shared.sh"
# The backups an install keeps and the uninstall that puts them back
# shellcheck source=lib/uninstall.sh
source "${SCRIPT_DIR}/lib/uninstall.sh"

# What lib/uninstall.sh reads. Checklist: PLUGIN_CACHE_DIR and PRAXION_BACKUP_SUFFIX are the
# values install_claude.sh sets; change each together with its twin.
PLUGIN_CACHE_DIR="${HOME}/.claude/plugins/cache/bit-agora/praxion"
PRAXION_BACKUP_SUFFIX=".pre-praxion"

# Terminal formatting
if [ -t 1 ]; then
    B=$'\033[1m' D=$'\033[2m' R=$'\033[0m'
else
    B='' D='' R=''
fi
info() { printf "  ✓ %s\n" "$*"; }
warn() { printf "  ⚠ %s\n" "$*"; }
fail() { printf "  ✗ %s\n" "$*" >&2; exit 1; }
header() { printf "\n${B}%s${R}\n" "$*"; }
step() { printf "  %s\n" "$*"; }

# LEGACY-CHUB-CLEANUP: true if $1 (an mcp.json path) exists and still carries
# a "chub" entry under mcpServers — shared by both the --check warning and
# the install-time drop notice below. Remove after >=1 minor release plus 90
# days.
mcp_json_has_chub() {
    [ -f "$1" ] && python3 -c "
import json, sys
j = json.load(open(sys.argv[1]))
sys.exit(0 if 'chub' in (j.get('mcpServers') or {}) else 1)
" "$1" 2>/dev/null
}

# LEGACY-COMMAND-EXPORT: remove once no supported release exported .cursor/commands
# Earlier releases copied every Praxion workflow into <cursor_dir>/commands/; the
# workflows now reach Cursor as the linked skills, so a stale copy lists twice.
# A file is Praxion's only when it is what those releases wrote: a workflow stem a
# release ever exported (the 44 of the last base plus eleven retired before it; a frozen
# set no release will add to) whose first line is the `**Description:**` header the
# exporter prepended, or the guidance page the exporter copied as CLAUDE.md (first line
# `# Commands`). A user's own command survives, even
# one written by hand under a workflow's name; never rm -rf the directory.
# Usage: sweep_legacy_command_exports <commands_dir> <dry_run:true|false>
LEGACY_WORKFLOW_EXPORTS=(
    add-rules
    check-experiment
    clean-auto-memory
    clean-work
    co
    consult
    cop
    create-simple-python-prj
    create-worktree
    dashboard
    decisions
    decontaminate-ids
    dispatch-reworks
    document-api
    eval-praxion
    explore-project
    full-security-scan
    handoff
    landscape-refresh
    manage-readme
    merge-worktree
    praxion-complete-install
    praxion-complete-uninstall
    project-coverage
    project-metrics
    refresh-skill
    release
    report-praxion-issue
    report-upstream
    resume-pipeline
    resume-rework
    review-interface
    review-pr
    roadmap
    run-experiment
    scores
    sdd-coverage
    skill-genesis
    skill-genesis-review
    star-repo
    test
    triage-debt
    upgrade-project
    # exported by releases before the last base and retired since (Feb to Sep 2026)
    cajalogic
    create_worktree
    eval
    memory
    merge_worktree
    new-cc-project
    new-project
    onboard-project
    onboard-project-obsidian
    refresh-topology
    save-changes
)

_is_legacy_workflow_export() {
    local path="$1" stem first="" name
    stem="$(basename "$path" .md)"
    IFS= read -r first < "$path" || true
    if [ "$stem" = "CLAUDE" ]; then
        [ "$first" = "# Commands" ]
        return
    fi
    case "$first" in
        "**Description:**"*) ;;
        *) return 1 ;;
    esac
    for name in "${LEGACY_WORKFLOW_EXPORTS[@]}"; do
        [ "$name" = "$stem" ] && return 0
    done
    return 1
}

sweep_legacy_command_exports() {
    local commands_dir="$1" dry_run="$2"
    local stale=() file
    [ -d "$commands_dir" ] || return 0
    for file in "$commands_dir"/*.md; do
        if [ -f "$file" ] && _is_legacy_workflow_export "$file"; then
            stale+=("$file")
        fi
    done
    [ "${#stale[@]}" -gt 0 ] || return 0
    if [ "$dry_run" = true ]; then
        step "Would remove ${#stale[@]} stale Praxion command exports"
        return 0
    fi
    rm -f "${stale[@]}"
    if [ -z "$(ls -A "$commands_dir")" ]; then
        rmdir "$commands_dir"
    fi
    info "Removed ${#stale[@]} stale Praxion command exports"
}

# True when mcp.json $1 is what this installer writes: the template rendered for some checkout.
# The checkout is read from the file's own task-chronograph path, so a file written from another
# checkout or by an earlier release still reads as Praxion's, while one the person edited, or
# wrote themselves, does not.
mcp_json_is_praxions() {
    [ -f "$1" ] || return 1
    python3 - "$1" "$CURSOR_CONFIG_DIR/mcp.json.template" <<'PY' 2>/dev/null
import json, sys
current_path, template_path = sys.argv[1:3]
SUFFIX = "/task-chronograph-mcp"
try:
    args = json.load(open(current_path))["mcpServers"]["task-chronograph"]["args"]
    root = next(a[: -len(SUFFIX)] for a in args if a.endswith(SUFFIX))
    rendered = open(template_path).read()
    rendered = rendered.replace("{{MCP_ROOT}}", root).replace("{{AGENTS_DIR_ABS}}", root + "/agents")
    sys.exit(0 if json.load(open(current_path)) == json.loads(rendered) else 1)
except Exception:
    sys.exit(1)
PY
}

# Takes out the mcp.json this installer wrote and puts back the one it kept; a file that is not
# the installer's is the person's and stays.
release_mcp_json() {
    local file="$CURSOR_DIR/mcp.json" backup="$CURSOR_DIR/mcp.json${PRAXION_BACKUP_SUFFIX}"
    [ -e "$file" ] || [ -e "$backup" ] || return 0
    if [ -e "$file" ] && ! mcp_json_is_praxions "$file"; then
        step "Kept mcp.json: it is not the one Praxion wrote"
        return 0
    fi
    rm -f "$file"
    info "Removed mcp.json"
    if [ -e "$backup" ]; then
        mv "$backup" "$file" || { warn "Could not restore mcp.json from ${backup}"; return 1; }
        info "Restored mcp.json from ${backup}"
    fi
}

# What the install made under $CURSOR_DIR, taken out by ownership: only links into Praxion and the
# mcp.json it wrote, each followed by the original it replaced. The emptied folders go with them.
uninstall_cursor() {
    require_usable_home
    header "Uninstalling Cursor config from $CURSOR_DIR"
    [ -d "$CURSOR_DIR" ] || { step "Nothing to remove"; return 0; }
    release_links_under "$CURSOR_DIR/skills" skills
    release_links_under "$CURSOR_DIR/rules" rules
    release_mcp_json
    rmdir "$CURSOR_DIR" 2>/dev/null || true
    info "Cursor uninstall complete"
}

show_usage() {
    cat <<EOF
Usage: $(basename "$0") [path] [--check] [--dry-run] [--uninstall] [--help]

  path         Per-project install at path/.cursor/ (default: user profile ~/.cursor/)
  --check      Verify installation health
  --dry-run    Show what would be installed (no writes)
  --uninstall  Remove the links and the mcp.json the install made, and put back what it kept
  --help       Show this help
EOF
    exit 0
}

# Parse args: optional path, then optional flags
CURSOR_PATH=""
DO_CHECK=false
DO_DRY_RUN=false
DO_UNINSTALL=false
while [ $# -gt 0 ]; do
    case "$1" in
        --check)     DO_CHECK=true ;;
        --dry-run|--status) DO_DRY_RUN=true ;;
        --uninstall) DO_UNINSTALL=true ;;
        -h|--help)   show_usage ;;
        *)
            if [ -z "$CURSOR_PATH" ]; then
                if [ -d "$1" ]; then
                    CURSOR_PATH="$1"
                elif [[ "$1" == --* ]]; then
                    echo "Error: unknown option $1" >&2
                    exit 1
                else
                    echo "Error: not a directory: $1" >&2
                    exit 1
                fi
            fi
            ;;
    esac
    shift
done

# Resolve target directory
if [ -n "$CURSOR_PATH" ]; then
    TARGET_ROOT="$(cd "$CURSOR_PATH" && pwd)"
    CURSOR_DIR="$TARGET_ROOT/.cursor"
    INSTALL_MODE="project ($TARGET_ROOT)"
else
    TARGET_ROOT="${HOME}"
    CURSOR_DIR="${HOME}/.cursor"
    INSTALL_MODE="user profile (~/.cursor)"
fi
REPO_ROOT_FOR_MCP="${CURSOR_REPO_ROOT:-$REPO_ROOT}"

if $DO_UNINSTALL; then
    uninstall_cursor
    exit 0
fi

# --dry-run: show what would be installed
if $DO_DRY_RUN; then
    echo "Target: $CURSOR_DIR ($INSTALL_MODE)"
    n_skills=$(find "$REPO_ROOT/skills" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l | tr -d ' ')
    n_rules=$(find "$REPO_ROOT/rules" -name '*.md' -type f ! -path '*/references/*' ! -name 'README.md' ! -name 'CLAUDE.md' 2>/dev/null | wc -l | tr -d ' ')
    echo "Skills: $n_skills | Rules: $n_rules"
    echo "MCP: $CURSOR_DIR/mcp.json"
    sweep_legacy_command_exports "$CURSOR_DIR/commands" true
    exit 0
fi

# --check: verify installation health
if $DO_CHECK; then
    healthy=true
    header "Cursor — Health Check"
    printf "\n  ${B}Target:${R} %s\n\n" "$CURSOR_DIR"

    printf "  ${B}Skills:${R}\n"
    if [ -d "$CURSOR_DIR/skills" ]; then
        count=$(ls -1 "$CURSOR_DIR/skills" 2>/dev/null | wc -l | tr -d ' ')
        if [ "${count:-0}" -gt 0 ]; then
            info "${count} skills"
        else
            warn "No skills found"
            healthy=false
        fi
    else
        warn "skills/ not found"
        healthy=false
    fi

    printf "\n  ${B}Rules:${R}\n"
    if [ -d "$CURSOR_DIR/rules" ]; then
        count=$(find "$CURSOR_DIR/rules" -name '*.md' \( -type f -o -type l \) 2>/dev/null | wc -l | tr -d ' ')
        if [ "${count:-0}" -gt 0 ]; then
            info "${count} rules"
        else
            warn "No rules found"
            healthy=false
        fi
    else
        warn "rules/ not found"
        healthy=false
    fi

    printf "\n  ${B}MCP:${R}\n"
    if [ -f "$CURSOR_DIR/mcp.json" ]; then
        expected_servers="$CURSOR_CONFIG_DIR/expected-mcp-servers.txt"
        if [ -f "$expected_servers" ]; then
            missing=""
            while IFS= read -r srv || [ -n "$srv" ]; do
                [ -z "$srv" ] && continue
                if ! python3 -c "
import json, sys
j = json.load(open(sys.argv[1]))
servers = j.get('mcpServers') or {}
sys.exit(0 if sys.argv[2] in servers else 1)
" "$CURSOR_DIR/mcp.json" "$srv" 2>/dev/null; then
                    missing="$missing $srv"
                fi
            done < "$expected_servers"
            if [ -z "$missing" ]; then
                info "mcp.json present (task-chronograph, sub-agents)"
            else
                warn "mcp.json missing expected server(s):$missing"
                healthy=false
            fi
        else
            info "mcp.json present"
        fi

        # LEGACY-CHUB-CLEANUP: warn (does not fail health) when a pre-removal
        # mcp.json still carries the retired "chub" server entry — re-running
        # install rewrites mcp.json wholesale from the template and drops it.
        # Remove this block after >=1 minor release plus 90 days.
        if mcp_json_has_chub "$CURSOR_DIR/mcp.json"; then
            warn "mcp.json still has a legacy 'chub' MCP server entry — re-run install to regenerate mcp.json, or remove it manually"
        fi
    else
        warn "mcp.json not found"
        healthy=false
    fi

    printf "\n"
    if $healthy; then
        info "All checks passed"
    else
        warn "Issues found — re-run: ./install.sh cursor${CURSOR_PATH:+ $CURSOR_PATH}"
    fi
    $healthy && exit 0 || exit 1
fi

# Install (default)

cd "$REPO_ROOT"
step "Target: $INSTALL_MODE"

# 1. Skills: symlink each skills/<name> -> TARGET/skills/<name>
step "Linking skills..."
mkdir -p "$CURSOR_DIR/skills"

# Permanent sweep: remove any $CURSOR_DIR/skills/<name> symlink that points
# into this repo's skills/ but no longer resolves (e.g., a skill deleted from
# the repo since the last install). Never touches a non-symlink or a link
# pointing elsewhere — the Cursor-skills analogue of
# sweep_stale_rule_symlinks in lib/install_shared.sh. Not scoped to any one
# skill's removal; applies to every future skill deletion too.
while IFS= read -r link; do
    target="$(readlink "$link")"
    case "$target" in
        "$REPO_ROOT/skills/"*) ;;
        *) continue ;;
    esac
    [ -e "$link" ] && continue
    rm -f "$link"
    warn "Removed stale skill link: $(basename "$link")"
done < <(find "$CURSOR_DIR/skills" -maxdepth 1 -type l 2>/dev/null)

for d in skills/*/; do
    name="${d%/}"
    name="${name#skills/}"
    [ -z "$name" ] && continue
    src="$REPO_ROOT/skills/$name"
    target="$CURSOR_DIR/skills/$name"
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$src" ]; then
        :
    else
        back_up_before_replacing "$target" "skills/$name"
        ln -sf "$src" "$target"
    fi
done
info "Skills linked ($(ls -1 "$CURSOR_DIR/skills" 2>/dev/null | wc -l | tr -d ' ') skills)"

# 2. Rules (shared logic — see lib/install_shared.sh)
step "Linking rules..."
link_rules_keeping_originals "$REPO_ROOT/rules" "$CURSOR_DIR/rules"
info "Rules linked ($LINK_RULES_COUNT rules)"

# 3. Sweep the workflow copies earlier releases exported into TARGET/commands/
sweep_legacy_command_exports "$CURSOR_DIR/commands" false

# 4. MCP: write mcp.json from cursor/config template
step "Writing mcp.json..."
MCP_ROOT="$(cd "$REPO_ROOT_FOR_MCP" && pwd)"
AGENTS_DIR_ABS="$MCP_ROOT/agents"
template="$CURSOR_CONFIG_DIR/mcp.json.template"
if [ ! -f "$template" ]; then
    echo "Error: cursor config template not found: $template" >&2
    exit 1
fi
mkdir -p "$CURSOR_DIR"

# LEGACY-CHUB-CLEANUP: the template no longer ships a "chub" server entry;
# the rewrite below replaces mcp.json wholesale, so announce the drop when a
# prior install's mcp.json still has one — otherwise the removal is silent.
# Remove this block after >=1 minor release plus 90 days.
if mcp_json_has_chub "$CURSOR_DIR/mcp.json"; then
    warn "Dropping legacy 'chub' MCP server entry from mcp.json (context-hub is retired)"
fi

# A file Praxion did not write is the person's: kept beside the new one, put back by the uninstall.
if [ -e "$CURSOR_DIR/mcp.json" ] && ! mcp_json_is_praxions "$CURSOR_DIR/mcp.json"; then
    back_up_before_replacing "$CURSOR_DIR/mcp.json" "mcp.json"
fi

sed -e "s|{{MCP_ROOT}}|$MCP_ROOT|g" \
    -e "s|{{AGENTS_DIR_ABS}}|$AGENTS_DIR_ABS|g" \
    "$template" > "$CURSOR_DIR/mcp.json"
info "MCP config written to $CURSOR_DIR/mcp.json (servers use repo: $MCP_ROOT)"
info "sub-agents points at $AGENTS_DIR_ABS (requires Node/npx)"

printf "\n"
info "Cursor install complete."
step "Target: $CURSOR_DIR"
step "MCP: task-chronograph requires \`uv\`; sub-agents require Node/npx."
