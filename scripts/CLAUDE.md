# Scripts

Utility and operational scripts for the Praxion ecosystem.

The index below has one line per script; the catalogue itself is `scripts/README.md`. Before you run or change a listed script, read its README entry: the full statement, or a pointer to the docstring that holds it (a shell script's docstring is its header comment). An index line is a summary: it leaves out refusals, most exit codes and the files a script must stay in step with. Reach one README entry with a search, never by reading the whole file: ``grep -n '^- `step_loop.py`' scripts/README.md`` (each README entry is one line).

## Script Index

- `praxion-hackathon` — Launches Claude Code in hackathon mode, trimming launch-time context (no slash commands, low effort, the hackathon directive and settings).
- `praxion-claude-dev` — Launches Claude Code with a Praxion working tree as the plugin source (`claude --plugin-dir`) and names the chosen tree on stderr.
- `praxion-parallel` — Launches N parallel Claude Code sessions in Warp or iTerm2, each in its own git worktree with its own tab colour and title.
- `praxion-parallel-ui` — Localhost single-page launcher that composes a multi-session `praxion-parallel` run behind a URL token that stays valid for every request until the server exits.
- `chronograph-ctl` — Development helper for the Task Chronograph MCP server (start/stop/restart/status/logs from source)
- `phoenix-ctl` — Manage the Phoenix observability daemon (install/start/stop/restart/status/uninstall via launchd)
- `reconcile_ai_state.py` — Post-merge reconciliation of `.ai-state/` (observation dedup, ADR renumbering, index regeneration), called by `/merge-worktree`; run: `python3 scripts/reconcile_ai_state.py [--theirs PATH] [--target-mount PATH]`
- `reconcile_pipeline_state.py` — Read-only reconciler that classifies every `WIP.md` step against git and `TEST_RESULTS.md`, for truncation recovery; run: `python3 scripts/reconcile_pipeline_state.py <slug> --json`
- `_loop_fields.py` — The one parser each for the three step-loop fields a plan or `WIP.md` declares, `Check:`, `Iterations:` and `Attempts:`; never runs a check.
- `_step_verdict.py` — The reconciler's pure verdict core: `classify_step` decides a step's verdict from the evidence it is handed and reads nothing itself.
- `iteration_ledger.py` — Only reader and writer of the append-only iteration ledger, one row per implementer return; run: `python3 scripts/iteration_ledger.py append <slug> --step ID --attempt N --agent-id ID --stop-reason REASON --commit SHA`
- `spawn_count.py` — Tallies a pipeline's spawns and resumes against the Standard/Full spawn budget from every worktree's observation log; run: `python3 scripts/spawn_count.py --slug <slug> --budget N`
- `step_loop.py` — The step-loop driver: says which agent the orchestrator starts next, re-deriving state from the plan, `WIP.md` and git; run: `python3 scripts/step_loop.py next|record|status|goal|run <slug>` (exit 0 spawn, withdrawn or complete; 2 a human decides; 3 budget exhausted; 4 error).
- `shared_state.py` — Takes, checks, accepts and restores a pipeline's reference of the machine-wide state every checkout shares; run: `python3 scripts/shared_state.py check <slug> [--at recheck|agent-return|exit] [--json]`
- `remind_turn_budget.py` — Turn-budget reminder hook in `hooks/remind_turn_budget.py`: one `[turn-budget]` line at 60 and 80 percent of a subagent's `maxTurns`, counted through `hooks/_agent_transcript.py`, the one transcript reader the driver shares. Tests: `hooks/test_remind_turn_budget.py`
- `_commit_command.py` — The commit gate's command reader, behind `hooks/commit_gate.sh`: prints `commit`, `not-a-commit` or `uncertain` for a Bash command read as a shell splits it, stdlib only, started with `-I -S`. Tests: `hooks/test_commit_command.py`
- `merge_worktree_log.py` — Copies a worktree's observation-log rows the primary checkout's log lacks, through the log writer's lock; called by `/merge-worktree` and the finalize hooks.
- `check_observation_log_health.py` — Read-only observation-log substrate checks behind the sentinel's P-family rows (archives, rotation, segments, unmerged worktree logs); run: `python3 scripts/check_observation_log_health.py --json`
- `regenerate_adr_index.py` — Regenerate `.ai-state/decisions/DECISIONS_INDEX.md` from ADR file frontmatter; run: `python3 scripts/regenerate_adr_index.py --check --json`
- `finalize_adrs.py` — Promotes draft ADRs to numbered records, rewrites their draft ids across the citation net and regenerates the index; run: `python3 scripts/finalize_adrs.py --merged [--dry-run]`
- `check_adr_frontmatter_promotion.py` — Flags a finalized ADR whose frontmatter `id` disagrees with its file number or whose `status` is still `proposed`.
- `finalize_tech_debt_ledger.py` — Collapses duplicate rows of the tech-debt ledger by `dedup_key`, by a fixed status precedence.
- `adr_health.py` — Classifies why each unresolvable ADR `affected_files` entry no longer resolves (nine causes; only one means retire); its executable bit ships `/decisions`: removing it silently un-ships that command's only data source; run: `python3 scripts/adr_health.py --json`
- `ledger_snapshot.py` — Reads the project's current state once for the tech-debt ledger: the ledger rows, the ADR corpus and git history.
- `ledger_delta.py` — The typed rows, stamps, windows and signals the tech-debt ledger reader shares; holds neither the reading nor the computation.
- `ledger_delta_signals.py` — Computes, per ledger row, the signals that the project's state has moved on, from a snapshot alone and with no I/O.
- `ledger_health.py` — Tech-debt ledger triage probe: ranks the rows whose delta carries a signal; run: `python3 scripts/ledger_health.py --json`
- `check_architecture_projection.py` — Reconciles the LikeC4 model, the `.ai-state/DESIGN.md` component rows and the canonical-block rows; reports drift, never edits; run: `python3 scripts/check_architecture_projection.py --json`
- `measure_token_budget.py` — Measures the always-loaded token budget with real tokens when `ANTHROPIC_API_KEY` is set, else a labelled estimate; run: `python3 scripts/measure_token_budget.py --json`
- `measure_startup_payload.py` — Measures the real-token startup payload of a headless session's first request and of the first request of an agent it spawns.
- `likec4_mcp_gate.py` — The plugin's `likec4` MCP server entry: starts the server only when the project's diagram workspace holds a `.c4` source.
- `check_agent_routing.py` — Asks headless single-turn sessions which agent or skill a user-style request routes to, and compares with the expected route; run: `python3 scripts/check_agent_routing.py --compare`
- `check_memory_index.py` — Keeps Claude Code memory indexes (`MEMORY.md`) within the harness load limit as one-line pointers of at most 150 characters.
- `check_gate_liveness.py` — Mechanically decidable clauses of the gate-liveness rule: gates that can never fire or that nothing calls; run: `python3 scripts/check_gate_liveness.py --json`
- `check_gates_bite.py` — Fires each gate on known input the way a pipeline runs it, one probe per gate, to prove the gates bite; run: `python3 scripts/check_gates_bite.py --json`
- `check_shallow_collection.py` — Collects a commit's test suite in a depth-1 clone, the way CI checks it out, to catch tests that read git history at collection; run: `python3 scripts/check_shallow_collection.py --ref <branch>`
- `gate_probes/` — The probes `check_gates_bite.py` runs, one module per gate, each returning a `Verdict`.
- `liveness_scenario_record.py` — The per-scenario record of the gate-liveness scenario jobs, written a line at a time so a job cut by its time limit still leaves one.
- `check_shipped_templates.py` — Checks that the files onboarding ships still pass the tools a managed project installs at their latest releases, and that its canary is rejected.
- `shipped_inventory.toml` — The inventory the shipped-template check reads: one entry per file onboarding ships, with its placement and the tools that read it.
- `check_metrics_freshness.py` — Says whether the newest metrics report still describes the current `HEAD`; run: `python3 scripts/check_metrics_freshness.py --json`
- `check_spec_drift.py` — Sentinel wrapper that reports drift between archived specs and their artifacts; run: `python3 scripts/check_spec_drift.py --json`
- `spec_drift.py` — Pure detector of drift between a spec and its artifacts, for an in-flight task or an archived spec.
- `check_squash_safety.py` — Post-merge diagnostic that detects `.ai-state/` entries erased by a squash-merge and prints a recovery warning; never blocks.
- `finalize_chain.sh` — Sourceable bash library behind the finalize hook chain, including the self-repair backstop for a broken Block D gate.
- `git-finalize-hook.sh` — Dispatcher every finalize git hook runs through the `praxion-run` shim; git runs it, never run it by hand. The hook names are declared once in `install_git_hooks.py`.
- `check_id_citation_discipline.py` — Inbound check that committed code cites no ephemeral pipeline identifier; wired into the commit gate; run: `python3 scripts/check_id_citation_discipline.py --files FILE...`
- `check_decision_records.py` — The decision-record gate: judges whether a change leaves `.ai-state/decisions/` in a shape `finalize_adrs.py` cannot carry.
- `_commit_scope.py` — Resolves which files a `git commit` about to run would record, from a PreToolUse Bash payload.
- `_resident_of.py` — The kernel tooling's reader of a rule's `resident_of:` frontmatter key, which names the rule a one-line resident stands for.
- `check_shipped_artifact_isolation.py` — Outbound check that the shipped artifact surfaces reference no specific pipeline or state entry; run: `python3 scripts/check_shipped_artifact_isolation.py`
- `check_html_authorship.py` — Pre-commit check that every staged `.html` file is allowlisted or has a same-basename `.md` sibling marked `share_out: true`.
- `check_aac_golden_rule.py` — Detects edits to generated AaC artifacts staged without a source change; run: `python3 scripts/check_aac_golden_rule.py --mode=audit --json`
- `check_template_mirrors.py` — Byte-identity gate between a shipped template and the in-repo file it mirrors.
- `check_state_ledgers.py` — Parser and checker for the `.ai-state/` ledgers against their written specification; run: `python3 scripts/check_state_ledgers.py --check`
- `check_frontmatter_parses.py` — Parses the YAML frontmatter of every shipped artifact with a real parser.
- `check_agent_shared_blocks.py` — Holds the prose blocks replicated across agent definitions byte-identical to their single source; run: `python3 scripts/check_agent_shared_blocks.py --print-canonical <block>`
- `check_model_routing_parity.py` — Holds each agent definition's `model:` equal to its tier in the model-routing rule's table.
- `check_spawn_models.py` — Re-checks from recorded transcripts that each `praxion:` spawn ran on the model its definition routes it to; run: `python3 scripts/check_spawn_models.py <transcripts-dir> [--json]`
- `generate_kernels.py` — Generates the per-role kernels cut from the always-loaded guidance by the audience manifest `rules/_audience.yaml`.
- `check_kernel_manifest.py` — The commit gate behind the kernels and the adoption ledger, plus a liveness check over an observation log.
- `kernel_sources.py` — Source side of the kernel generator and checker: finds the always-loaded sources and splits them into classified sections.
- `kernel_spawn_split.py` — Cuts a managed core unit's orchestrator-only text for the spawn split and returns the digests of the result.
- `count_spawn_shed.py` — Counts, offline by default, the process text a split recipient is spared, per unit and in total.
- `kernel_model.py` — The kernel mechanism's wire shapes and the one reader of the audience manifest, the index and the adoption ledger's statuses.
- `kernel_eligibility.py` — The roles eligible to be switched, as the literal tuple `ELIGIBLE_ROLES` the commit gate owns.
- `kernel_ledger.py` — What the kernel adoption ledger means: typed `Trial`, `Held` and `Switched` records that cannot be built in an illegal state.
- `kernel_ledger_history.py` — The adoption ledger's git history, for the judgements that need a parent commit.
- `kernel_run_index.py` — Reads the adherence run index the commit gate judges, as plain JSON with no eval code.
- `kernel_run_standing.py` — What a lineage stands on for one role: the closed flip labels and the `Standing` value both flip-gate readers parse.
- `kernel_run_evidence.py` — The commit gate's own reading of a cited run's adherence results files, stdlib-only.
- `resolve_test_scope.py` — Derives the tests a change needs; widens to the full suite when it cannot account for a path; run: `python3 scripts/resolve_test_scope.py --changed PATH...`
- `audit_tests.py` — Classifies a junit run's failures as real or flaky and checks whether the derived scope would have selected them; run: `python3 scripts/audit_tests.py --junit FILE --changed-from REF`
- `measure_selection_size.py` — Measures how many tests `resolve_test_scope.py` selects over the change sets of recent commits.
- `extract_spec.py` — Derives a plan's design-free spec extract from the brief's key signals and the plan's criteria; run: `python3 scripts/extract_spec.py <slug> [--check]`
- `refactoring_move.py` — Moves the refactoring skill between being preloaded by the implementer and test-engineer and being delivered by the spawn hook.
- `check_footprint_criteria.py` — Footprint-criteria gate: does a change that moves a footprint carry a measured bound; run: `python3 scripts/check_footprint_criteria.py <slug> --stage spec|plan|verify`
- `mutation_sensor.py` — Per-step mutation sensor: names, by function, the tests that would still pass with the code under test broken; run: `python3 scripts/mutation_sensor.py --targets PATH... --tests PATH...`
- `_mutation_grammar.py` — Stdlib-only leaf holding the `Mutation:` line and the `mutation: on|off` tag grammar with the one block-reason policy; `_step_schema.py` re-exports it. Tests: `scripts/test_mutation_grammar_reexport.py`
- `build_contract_history.py` — Writes the project contract's history file: what each past release gave a managed project, row by row.
- `migrate_worktree_home.sh` — Print copy-paste-ready `git worktree move` commands to migrate legacy `.trees/<name>/` worktrees to `.claude/worktrees/<name>/`. Performs no automatic move
- `check_paths_syntax.py` — Static check of the `paths:` frontmatter forms in `rules/`, flagging the forms the harness may misread.
- `check_release_staleness.py` — Lists plugin artifacts present at a ref but absent from the last release tag; run: `python3 scripts/check_release_staleness.py [--json]`
- `self_healing_metrics.py` — Read-only metrics-baseline collector for the self-healing loop's GitHub Actions run history.
- `artifact_registry.py` — Canonical registry of the pipeline artifacts under `.ai-work/<slug>/`, with one projection per consumer.
- `test_artifact_registry.py` — Drift gate that holds the dashboard and precompact hook consumers of `artifact_registry.py` equal to its registry projection, parsed from source.
- `clean_work_safety.py` — Read-only deletion-safety classifier for `.ai-work/<slug>/` task directories (block, warn or safe); run: `python3 scripts/clean_work_safety.py --json [slug ...]`
- `praxion-project` — The project lifecycle tool that sets Praxion up in, keeps current and removes it from a managed project; run: `praxion-project init|status|plan|apply|upgrade|remove|list`
- `reconcile_aac_surfaces.py` — Reconciles a project's two AaC surfaces against the plugin's templates; keep in lock-step with the two `claude/aac-templates/` anchor lines.
- `praxion-sidecar` — Keeps a managed project's `.ai-state/` in a separate sidecar repository mounted into the checkout; run: `praxion-sidecar init|link|status|doctor|commit|merge-back|publish|absorb|remote`
- `_git_runner.py` — The one `git` subprocess primitive for `scripts/` and `hooks/`: reuse its `run_git()`, never write another git helper.
- `_yaml_key_block.py` — Reads and replaces one top-level key block of a YAML file by lines, without a YAML parser, leaving the rest as written.
- `install_git_hooks.py` — Installs, heals, reports and removes Praxion's git hooks, observing an existing hooks manager first; run: `python3 scripts/install_git_hooks.py --heal`
- `workflow_run_cost.py` — Per-run cost reader for a Claude Code `Workflow` fan-out, an instrument, never a gate.
- `check_lens_isolation.py` — Guards that the lenses of one `Workflow` run never saw each other's artifacts.
- `context_baseline.py` — Context-usage measurement over the session and subagent transcripts; sets no threshold and enforces nothing.

## Conventions

- Shell scripts (bash), `set -euo pipefail` (except `praxion-parallel` which uses `set -eo pipefail` because it intentionally tolerates unset optional vars)
- Python scripts: stdlib-only when possible. `praxion-parallel-ui` follows this — `http.server`, `secrets`, `subprocess`, `webbrowser`, no third-party deps.
- Each script is self-contained with usage documentation in header comments
- `chronograph-ctl` and `phoenix-ctl` are development/operations tools — in production, MCP servers run via plugin.json
- Shell code that launches or supervises a command: run the command in the foreground and put the timer in the background. A non-interactive POSIX shell starts a background list (`( cmd ) &`) with SIGINT and SIGQUIT ignored, and everything it runs inherits the ignore (dash makes it permanent, so `trap - INT` is no cure): an interrupt test then fails only under the launcher and passes alone, which reads as a flake. Signal a group as `kill -s TERM -- "-$pgid"`, because dash parses `kill -TERM -- "-$pgid"` as a pid and refuses it (`Illegal number: -`) while bash and macOS `/bin/sh` accept it, and Ubuntu CI's `sh` is dash. Test such code under `/bin/dash` when present (observed 2026-10-27)
- The mutation sensor refuses a test file that imports another test module or the observation log's package, `hooks/_observation_log` (`run-failed`, like the parent-counting case below): put the tests that read the world in a file of their own, so the file the sensor measures imports neither.
- A test under `scripts/` anchors a fixture by walking `Path(__file__).resolve().parents` to the first directory holding a marker (`tests/fixtures`), never by counting parents. `mutation_sensor.py` copies the target directory's top-level `*.py`, tests included, into mutmut's `mutants/`, so a test that counts parents fails its baseline there and the run is refused as `run-failed`, which looks like a tooling fault (observed 2026-10-10; read the sensor's `.err` before blaming mutmut)
- A new check script is invisible to the sentinel registration triangle (`tests/test_sentinel_check_triangle.py`) until it is registered, so a bad declaration passes its own tests and fails only at registration. Declare `CHECK_ID` / `CHECK_IDS` as a str or tuple literal (the triangle reads it with `ast.literal_eval`; a computed tuple fails), and tag every entry under `findings` with `check`, `severity`, `entity` and `message`. Before registering, run the triangle's `_declared_check_ids(source, name)` on the script from the test module, and simulate `run_check_families.aggregate_family` on a live payload to confirm no entry lands in a `None` bucket (observed 2026-09-13). A module split that moves `CHECK_ID` (or `CHECK_IDS`) out of the registered file fails `tests/test_sentinel_check_triangle.py`: keep the literal in the registered file, and run that test after any split of a `check_*` or probe script.

## Installer Filter

`install_claude.sh` links scripts under `~/.local/bin/` only when they are `-f && -x` AND do not match `merge_driver_*` or `*-hook.sh`. User-facing tools must be executable (`chmod +x`); merge drivers and hook scripts (`git-finalize-hook.sh`, the pre-commit `diagram-regen-hook.sh`) are run by git or pre-commit by path, not from PATH, so they are intentionally skipped. One predicate, `script_is_user_facing`, serves every installer site; the first-session hook's `offered_scripts` (`hooks/_install_update.py`) is its twin, held equal by `hooks/test_install_script_predicate.py`. Orphaned symlinks (from renamed/removed scripts) are cleaned on upgrade by `clean_stale_symlinks`. See dec-042.

Asset directories (`scripts/praxion_parallel_ui_assets/`) are not executable files and are not linked into `~/.local/bin/`. The `praxion-parallel-ui` script resolves its assets via `realpath(__file__)` so the symlinked launcher finds the original asset directory through the symlink chain — same pattern as `praxion-claude-dev` and `praxion-hackathon`.

## Wired into Managed Projects

- The lifecycle tool, `praxion-project`, writes the git hooks, merge driver and commit gates of a managed project from the project contract.
- `praxion-project status --json` lists every managed surface and its state.
- `tests/test_contract_literals_single_source.py` keeps the contract's literals out of other files; `tests/test_stable_entry_points.py` pins the script paths and arguments the v0.68.0 hooks call.
