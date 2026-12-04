# Scripts

One entry for each listed script under `scripts/` (two of them live under `hooks/`); not every module here has one. Each entry is a single list line that points to the file specifying the script, in the order the directory guide once held them. The guide, `scripts/CLAUDE.md`, keeps a one-line index of these entries for agents.

Each script's docstring is its specification; a shell script's docstring is its header comment. A statement the docstring does not hold yet stays on the entry's line after the pointer, because carrying it in the docstring would put the file over the 800-line ceiling; it moves into the docstring when the module is split by cohesion. What spans several scripts is in the last section.

Reach one entry with a search rather than reading the whole file: ``grep -n '^- `step_loop.py`' scripts/README.md``.

The coverage record `.ai-state/scripts_catalogue_coverage.json` says where each statement of the former entries now lives. It is kept for audit, not for reading.

- `praxion-hackathon` — specification: `scripts/praxion-hackathon` docstring
- `praxion-claude-dev` — specification: `scripts/praxion-claude-dev` docstring
- `praxion-parallel` — specification: `scripts/praxion-parallel` docstring; not yet in the docstring: in Warp (default) or iTerm2, each visually distinguished by per-tab color and title, … Supports `--worktrees new|existing|none`, per-session `--names`, `--tasks`, and `--append-system-prompts` (pipe-separated, for recipe-style role assignment); `-y/--yolo` for `--dangerously-skip-permissions`. Warp backend writes an ephemeral Launch Configuration under `~/.warp/launch_configurations/` and invokes `open warp://launch/<name>`; iTerm2 backend drives `osascript` and sends OSC-6 escape sequences for per-tab color. `--dry-run` prints the spawn plan. `--ui [PROJECT]` hands off to `praxion-parallel-ui` (the ephemeral web launcher).
- `praxion-parallel-ui` — specification: `scripts/praxion-parallel-ui` docstring
- `chronograph-ctl` — specification: `scripts/chronograph-ctl` docstring
- `phoenix-ctl` — specification: `scripts/phoenix-ctl` docstring
- `reconcile_ai_state.py` — specification: `scripts/reconcile_ai_state.py` docstring
- `reconcile_pipeline_state.py` — specification: `scripts/reconcile_pipeline_state.py` docstring
- `_loop_fields.py` — specification: `scripts/_loop_fields.py` docstring
- `_step_verdict.py` — specification: `scripts/_step_verdict.py` docstring
- `iteration_ledger.py` — specification: `scripts/iteration_ledger.py` docstring
- `spawn_count.py` — specification: `scripts/spawn_count.py` docstring
- `step_loop.py` — specification: `scripts/step_loop.py` docstring
- `shared_state.py` — specification: `scripts/shared_state.py` docstring
- `remind_turn_budget.py` — specification: `hooks/remind_turn_budget.py` docstring
- `_commit_command.py` — specification: `hooks/_commit_command.py` docstring
- `merge_worktree_log.py` — specification: `scripts/merge_worktree_log.py` docstring
- `check_observation_log_health.py` — specification: `scripts/check_observation_log_health.py` docstring; not yet in the docstring: worktree logs unmerged past 14 days. Read-only; reads segments through `hooks/_observation_log/reader.py`. Tests in `scripts/test_check_observation_log_health.py`
- `regenerate_adr_index.py` — specification: `scripts/regenerate_adr_index.py` docstring
- `finalize_adrs.py` — specification: `scripts/finalize_adrs.py` docstring; not yet in the docstring: **The net is defined once, in `rules/swe/adr-conventions.md` § Finalize Protocol — not restated here.** A copy here is exactly how the scope drifted before (a prior enumeration in this file omitted `.ai-state/idea_ledgers/` and the `CONSULT_*` trio); the rule is the single source of truth for what the walk covers. The rewriter and its post-condition detector (`detect_unrewritten_ids()`) share that one definition (`finalize_adrs_crossrefs.citation_net`), so a survivor after the rewrite can only mean the rewrite of that one file failed — the run logs a WARNING naming it for a human to inspect — never that the net is missing a location; the enumerated allowlist it replaced failed silently by construction, which is why it was replaced. Non-blocking; matching concrete ids rather than the `dec-draft-<hash>` shape keeps teaching placeholders out of the findings. Resolves the repo root from `--repo-root` (passed by the chain) or `git rev-parse --show-toplevel`, never from `__file__`, and refuses to run against a plugin-cache path. Invoked by the finalize hook chain (post-merge / post-commit / post-checkout) and `/merge-worktree`
- `check_adr_frontmatter_promotion.py` — specification: `scripts/check_adr_frontmatter_promotion.py` docstring
- `finalize_tech_debt_ledger.py` — specification: `scripts/finalize_tech_debt_ledger.py` docstring
- `adr_health.py` — specification: `scripts/adr_health.py` docstring; not yet in the docstring: Reuses `validate_adr_references.parse_affected_files` rather than re-implementing it; builds deletion and rename indexes with **two** git calls total … Counts terminal decisions too, since categorisation is an authoring question and retiring a record must not flatter the ratio. … **Installed on `PATH` by `install_claude.sh`** so the shipped [`/decisions`](../skills/decisions/SKILL.md) command can call it in user projects — the executable bit is what the installer filters on, so removing it silently un-ships the command's only data source. Sibling imports resolve through the symlink to the real `scripts/` directory, so `_repo_root.py` and `validate_adr_references.py` need no link of their own.
- `ledger_snapshot.py` — specification: `scripts/ledger_snapshot.py` docstring
- `ledger_delta.py` — specification: `scripts/ledger_delta.py` docstring
- `ledger_delta_signals.py` — specification: `scripts/ledger_delta_signals.py` docstring
- `ledger_health.py` — specification: `scripts/ledger_health.py` docstring
- `check_architecture_projection.py` — specification: `scripts/check_architecture_projection.py` docstring
- `measure_token_budget.py` — specification: `scripts/measure_token_budget.py` docstring; not yet in the docstring: Counts real tokens via the Anthropic `count_tokens` endpoint when `ANTHROPIC_API_KEY` is set; … because reporting an estimate as a measurement is how a folk divisor became load-bearing in the first place. … `--json`, `--repo-root`; … Consumed by sentinel **T02**, which is forbidden from restating a divisor. Tests + an over-budget canary in `scripts/test_measure_token_budget.py`
- `measure_startup_payload.py` — specification: `scripts/measure_startup_payload.py` docstring; not yet in the docstring: (5–10 s and one startup per target). … (`--all-agents` reads `agents/*.md`); `--cwd` / `--empty-dir` pick the session kind … with a `--tolerance` (default 2%) … naming the refusal and the subagent, … executable, so the installer puts it on `PATH`. Tests: `scripts/test_measure_startup_payload.py`
- `likec4_mcp_gate.py` — specification: `scripts/likec4_mcp_gate.py` docstring
- `check_agent_routing.py` — specification: `scripts/check_agent_routing.py` docstring
- `check_memory_index.py` — specification: `scripts/check_memory_index.py` docstring
- `check_gate_liveness.py` — specification: `scripts/check_gate_liveness.py` docstring
- `check_gates_bite.py` — specification: `scripts/check_gates_bite.py` docstring
- `check_shallow_collection.py` — specification: `scripts/check_shallow_collection.py` docstring
- `gate_probes/` — specification: `scripts/gate_probes/__init__.py` docstring, and the docstring of each module beside it
- `liveness_scenario_record.py` — specification: `scripts/liveness_scenario_record.py` docstring
- `check_shipped_templates.py` — specification: `scripts/check_shipped_templates.py` docstring
- `shipped_inventory.toml` — specification: `scripts/shipped_inventory.toml` docstring
- `check_metrics_freshness.py` — specification: `scripts/check_metrics_freshness.py` docstring
- `check_spec_drift.py` — specification: `scripts/check_spec_drift.py` docstring
- `spec_drift.py` — specification: `scripts/spec_drift.py` docstring
- `check_squash_safety.py` — specification: `scripts/check_squash_safety.py` docstring
- `finalize_chain.sh` — specification: `scripts/finalize_chain.sh` docstring
- `git-finalize-hook.sh` — specification: `scripts/git-finalize-hook.sh` docstring
- `check_id_citation_discipline.py` — specification: `scripts/check_id_citation_discipline.py` docstring
- `check_decision_records.py` — specification: `scripts/check_decision_records.py` docstring
- `_commit_scope.py` — specification: `scripts/_commit_scope.py` docstring
- `_resident_of.py` — specification: `scripts/_resident_of.py` docstring
- `check_shipped_artifact_isolation.py` — specification: `scripts/check_shipped_artifact_isolation.py` docstring
- `check_html_authorship.py` — specification: `scripts/check_html_authorship.py` docstring
- `check_aac_golden_rule.py` — specification: `scripts/check_aac_golden_rule.py` docstring
- `check_template_mirrors.py` — specification: `scripts/check_template_mirrors.py` docstring
- `check_state_ledgers.py` — specification: `scripts/check_state_ledgers.py` docstring
- `check_frontmatter_parses.py` — specification: `scripts/check_frontmatter_parses.py` docstring
- `check_agent_shared_blocks.py` — specification: `scripts/check_agent_shared_blocks.py` docstring
- `check_model_routing_parity.py` — specification: `scripts/check_model_routing_parity.py` docstring
- `check_spawn_models.py` — specification: `scripts/check_spawn_models.py` docstring
- `generate_kernels.py` — specification: `scripts/generate_kernels.py` docstring
- `check_kernel_manifest.py` — specification: `scripts/check_kernel_manifest.py` docstring
- `kernel_sources.py` — specification: `scripts/kernel_sources.py` docstring
- `kernel_spawn_split.py` — specification: `scripts/kernel_spawn_split.py` docstring
- `count_spawn_shed.py` — specification: `scripts/count_spawn_shed.py` docstring
- `kernel_model.py` — specification: `scripts/kernel_model.py` docstring
- `kernel_eligibility.py` — specification: `scripts/kernel_eligibility.py` docstring
- `kernel_ledger.py` — specification: `scripts/kernel_ledger.py` docstring
- `kernel_ledger_history.py` — specification: `scripts/kernel_ledger_history.py` docstring
- `kernel_run_index.py` — specification: `scripts/kernel_run_index.py` docstring
- `kernel_run_standing.py` — specification: `scripts/kernel_run_standing.py` docstring
- `kernel_run_evidence.py` — specification: `scripts/kernel_run_evidence.py` docstring
- `resolve_test_scope.py` — specification: `scripts/resolve_test_scope.py` docstring; not yet in the docstring: **layout** (co-located/mirrored basename match, including `conftest.py`), **import** (a stdlib `ast` scan of every pocket module's import statements, siblings/`sys.path` roots/flat-stem resolution, transitive through non-test modules), **path-literal** (an `ast.Constant` string naming the path or matching it as a glob, in any pocket module, unless its line carries `test-scope:not-a-path`, the marker for a string that names a path in another tree), **declared** (`tests/declared-deps.toml`, for non-code dependencies the other sources cannot see), and **pocket-drive** (a change inside a pocket selects every test that starts that pocket through `uv run --project` in a child process, itself or through a module it imports) — … A bare file name, a single-segment import stem and a layout pairing connect only within one pocket (a stem exactly one file in the repository bears still crosses); slash literals, globs, dotted imports and declared dependencies still cross pockets. … and names the path under `widen[].paths` — … of the same class as a gate whose computed scope is narrower than its documented one. A non-Python pocket is handed to its own ecosystem's native tool (vitest `related`, cargo/`go list` plus dependents, Maven/Gradle/nx/turbo/pants) via `_native_selection.py`, widening that pocket with `tool-unavailable`/`no-adapter` when none exists. A Python selection at or below the serial threshold (`SERIAL_BELOW_TESTS = 20`, an estimated `def test_` count) carries `-n 0` in its argv, skipping xdist worker start-up for tiny runs. … (or, executable, directly on `PATH`) from agent prose and CI, … from one process that reads the pockets, the declared list and the workflows once and builds the import graph once; the selection audit's oracle query), … Private siblings: `_test_inventory.py` (pocket discovery, glob engine, the `-m large` marker/collection-scope inventory GL07 also reads), `_python_selection.py` (the import-graph derivation), `_declared_deps.py` (`tests/declared-deps.toml`'s smart-constructor parser), `_native_selection.py` (the per-ecosystem adapters). … `scripts/test__python_selection.py`, `scripts/test__python_selection_pockets.py`, `scripts/test__declared_deps.py`, `scripts/test__test_inventory.py`, `scripts/test__native_selection.py`.
- `audit_tests.py` — specification: `scripts/audit_tests.py` docstring
- `measure_selection_size.py` — specification: `scripts/measure_selection_size.py` docstring
- `extract_spec.py` — specification: `scripts/extract_spec.py` docstring
- `refactoring_move.py` — specification: `scripts/refactoring_move.py` docstring
- `check_footprint_criteria.py` — specification: `scripts/check_footprint_criteria.py` docstring
- `mutation_sensor.py` — specification: `scripts/mutation_sensor.py` docstring; not yet in the docstring: the class of miss where a green suite asserts a world-read's *fallback* shape while the read itself is dead, which a verifier caught by hand twice before this existed. Given `--targets` (production modules) and `--tests` (their test files) … runs mutmut 3.8.1 through `uv run --project <the target's git toplevel> --with mutmut==3.8.1` (no dependency added, `uv.lock` untouched), … capped at 240 bytes so it can never push a green `TEST_RESULTS.md` section over the shape checker's ceiling … and `agents/verifier.md` Phase 10 reads. … a closed reason code (`not-flat-layout`, `path-missing`, `pyproject-present`, `mutants-dir-present`, `toolchain-missing`, `run-timeout`, `run-failed`) … Stdlib-only. Invoked only on plan steps tagged `mutation: on` (`skills/software-planning/references/decomposition-guide.md § Step Risk Tagging`), where a missing line or any refusal other than `not-flat-layout` blocks the step (`reconcile_pipeline_state.py`'s `blocked` verdict); measured cost 26–70 s per module-sized target. On `PATH` via the installer predicate.
- `_mutation_grammar.py` — specification: `scripts/_mutation_grammar.py` docstring
- `build_contract_history.py` — specification: `scripts/build_contract_history.py` docstring
- `migrate_worktree_home.sh` — specification: `scripts/migrate_worktree_home.sh` docstring
- `check_paths_syntax.py` — specification: `scripts/check_paths_syntax.py` docstring
- `check_release_staleness.py` — specification: `scripts/check_release_staleness.py` docstring
- `self_healing_metrics.py` — specification: `scripts/self_healing_metrics.py` docstring
- `artifact_registry.py` — specification: `scripts/artifact_registry.py` docstring
- `test_artifact_registry.py` — specification: `scripts/test_artifact_registry.py` docstring
- `clean_work_safety.py` — specification: `scripts/clean_work_safety.py` docstring
- `praxion-project` — specification: `scripts/praxion-project` docstring
- `reconcile_aac_surfaces.py` — specification: `scripts/reconcile_aac_surfaces.py` docstring
- `praxion-sidecar` — specification: `scripts/praxion-sidecar` docstring
- `_git_runner.py` — specification: `scripts/_git_runner.py` docstring
- `_yaml_key_block.py` — specification: `scripts/_yaml_key_block.py` docstring
- `install_git_hooks.py` — specification: `scripts/install_git_hooks.py` docstring
- `workflow_run_cost.py` — specification: `scripts/workflow_run_cost.py` docstring
- `check_lens_isolation.py` — specification: `scripts/check_lens_isolation.py` docstring
- `context_baseline.py` — specification: `scripts/context_baseline.py` docstring

## Cross-script notes

A statement that belongs to several scripts and to no one docstring is written here as prose, never as a list item that opens with a code span, because such an item would read as an entry. The reduction of the former entries found none: each statement was carried into the docstring of a script its entry named, replaced by a statement of what now holds, or kept on that script's line above.
