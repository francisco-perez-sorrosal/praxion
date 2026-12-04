# Scripts

Catalogue entries for the listed scripts under `scripts/` (two of them live under `hooks/`); not every module here has one. One entry per script or script family, each a single list line, in the order the directory guide once held them. The guide, `scripts/CLAUDE.md`, keeps a one-line index of these entries for agents.

Each script's docstring is its specification; a shell script's docstring is its header comment. An entry states what the docstring does not hold yet, or points to the docstring.

Reach one entry with a search rather than reading the whole file: ``grep -n '^- `step_loop.py`' scripts/README.md``.

The coverage record `.ai-state/scripts_catalogue_coverage.json`, written as statements leave the entries, says where each one now lives. It is kept for audit, not for reading.

- `praxion-hackathon` — specification: `scripts/praxion-hackathon` docstring
- `praxion-claude-dev` — specification: `scripts/praxion-claude-dev` docstring
- `praxion-parallel` — specification: `scripts/praxion-parallel` docstring; not yet in the docstring: in Warp (default) or iTerm2, each visually distinguished by per-tab color and title, … Supports `--worktrees new|existing|none`, per-session `--names`, `--tasks`, and `--append-system-prompts` (pipe-separated, for recipe-style role assignment); `-y/--yolo` for `--dangerously-skip-permissions`. Warp backend writes an ephemeral Launch Configuration under `~/.warp/launch_configurations/` and invokes `open warp://launch/<name>`; iTerm2 backend drives `osascript` and sends OSC-6 escape sequences for per-tab color. `--dry-run` prints the spawn plan. `--ui [PROJECT]` hands off to `praxion-parallel-ui` (the ephemeral web launcher).
- `praxion-parallel-ui` — specification: `scripts/praxion-parallel-ui` docstring
- `chronograph-ctl` — Development helper for the Task Chronograph MCP server (start/stop/restart/status/logs from source)
- `phoenix-ctl` — Manage the Phoenix observability daemon (install/start/stop/restart/status/uninstall via launchd)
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
- `likec4_mcp_gate.py` — The plugin's `likec4` MCP server entry (`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/likec4_mcp_gate.py`): runs `npx -y @likec4/mcp`, the command the plugin ran before, only when the server's workspace (`LIKEC4_WORKSPACE`, `docs/diagrams/`, under `CLAUDE_PROJECT_DIR` or the working directory) holds a `.c4` source; otherwise it answers MCP itself as a connected server with no instructions and no tools, so a project with no model stops paying about 1,330 tokens of server instructions and 460 of tool names per session. A first model gets the real server from the next session. Stdlib-only, Python 3.7 syntax; not executable, so the installer never links it. Tests: `scripts/test_likec4_mcp_gate.py`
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
- `resolve_test_scope.py` — Derives the tests a change needs, replacing the hand-kept `.ai-state/TEST_TOPOLOGY.md` it used to read (a static document drifts; derivation runs fresh per call). A changed path's test files are the union of five sources — **layout** (co-located/mirrored basename match, including `conftest.py`), **import** (a stdlib `ast` scan of every pocket module's import statements, siblings/`sys.path` roots/flat-stem resolution, transitive through non-test modules), **path-literal** (an `ast.Constant` string naming the path or matching it as a glob, in any pocket module, unless its line carries `test-scope:not-a-path`, the marker for a string that names a path in another tree), **declared** (`tests/declared-deps.toml`, for non-code dependencies the other sources cannot see), and **pocket-drive** (a change inside a pocket selects every test that starts that pocket through `uv run --project` in a child process, itself or through a module it imports) — with the checked-in-order-above deciding only the `via` attribution, never which tests run. A bare file name, a single-segment import stem and a layout pairing connect only within one pocket (a stem exactly one file in the repository bears still crosses); slash literals, globs, dotted imports and declared dependencies still cross pockets. **Its load-bearing property is that an unmatched path WIDENS the radius**: a changed file that reaches no test, or a change to the resolver's own sources / `tests/declared-deps.toml` / a pocket's runner config or lockfile, escalates to the full suite (or, for a pocket-scoped cause, just that pocket) and names the path under `widen[].paths` — returning "no tests" there would be a false all-clear of the same class as a gate whose computed scope is narrower than its documented one. A non-Python pocket is handed to its own ecosystem's native tool (vitest `related`, cargo/`go list` plus dependents, Maven/Gradle/nx/turbo/pants) via `_native_selection.py`, widening that pocket with `tool-unavailable`/`no-adapter` when none exists. A Python selection at or below the serial threshold (`SERIAL_BELOW_TESTS = 20`, an estimated `def test_` count) carries `-n 0` in its argv, skipping xdist worker start-up for tiny runs. **Stdlib-only for a specific reason** — it is invoked as a bare `python3` (or, executable, directly on `PATH`) from agent prose and CI, so a third-party import would make it a finding of `check_gate_liveness.py`'s own `ambient-import` check. `--changed PATH…`, `--changed-from REF`, `--full`, `--json`, `--per-path` (with `--changed` and `--json`: one single-line schema-2 object per distinct path, each equal to that path's own `--changed <path> --json` answer, from one process that reads the pockets, the declared list and the workflows once and builds the import graph once; the selection audit's oracle query), `--repo-root`; no arguments reads the working-tree diff plus untracked files. Plain mode (no `--json`) emits shell-runnable, runner-prefixed commands on stdout with context on stderr — pipe-safe (`resolve_test_scope.py \| sh -e`). A JavaScript pocket with no `node_modules` (a fresh worktree) carries a `notes` entry, printed as `# NOTE`, saying its package manager's runner installs before the tests run. Exit 0 always resolves (including widened); exit 2 (usage/internal error) means "run the full suite". Private siblings: `_test_inventory.py` (pocket discovery, glob engine, the `-m large` marker/collection-scope inventory GL07 also reads), `_python_selection.py` (the import-graph derivation), `_declared_deps.py` (`tests/declared-deps.toml`'s smart-constructor parser), `_native_selection.py` (the per-ecosystem adapters). Canaries in `scripts/test_resolve_test_scope.py`, `scripts/test__python_selection.py`, `scripts/test__python_selection_pockets.py`, `scripts/test__declared_deps.py`, `scripts/test__test_inventory.py`, `scripts/test__native_selection.py`. See `skills/testing-strategy/references/test-selection.md`
- `audit_tests.py` — Closes the loop `resolve_test_scope.py` opens: given a junit run (and optionally a rerun of just its failures), classifies each failure `real`/`flaky`/`unclassified` (`flaky` iff it failed in `--junit` and passed in `--rerun`), then — for `real`/`unclassified` failures with a change set — checks whether the resolver would have caught it: `selected` (the narrow run would have), `widened` (the resolver would have run that pocket's full suite anyway), `missed` (a resolver gap), or `unattributable` (no change set, or the failing test's own file is untracked). A `missed` failure's `suggested_edge` is a shortlist of at most five candidate paths (existing, non-test, data files before code, nearer directories first) drawn from the full changed set — selection is a union of sources, so if the full changed set didn't connect to the test, no single path in it did either; a human still picks the one the test actually reads. `--slow N` adds the top-N slowest cases from the junit `time` attributes. `test`/`file` are read from junit's own `classname`/`name`: pytest's junit carries no `file` attribute by default, so the file is rebuilt from the dotted `classname` (`scripts.test_x.TestFoo`) as the longest dotted prefix that names a real `.py` file, with the rest as enclosing classes — a `file` attribute, when a reporter does write one, wins. A non-root pocket's own `pyproject.toml` makes its rootdir that pocket, so its classname carries no pocket prefix; pass `--repo-root <pocket>` matched to that pocket's own working directory when auditing a non-root pocket's junit; vitest writes file paths as classnames, so a JavaScript pocket's junit is always `unattributable`. Persistence is deliberately not a new `.ai-state` file — the record lands in the integration checkpoint's `TEST_RESULTS.md` `Audit:` line or the scheduled workflow's job summary/artifact; the closing commit (the added edge) is the durable record. Exit codes: `0` no `missed`/`flaky`; `1` at least one; `2` usage or an unparseable junit file. Stdlib-only for the same ambient-`python3` reason as the resolver; imports the resolver's pure core rather than re-deriving selection. `--junit FILE`, `--rerun FILE`, `--changed PATH…`/`--changed-from REF`, `--slow N`, `--json`, `--repo-root`. Tests in `scripts/test_audit_tests.py`. Wired into `.github/workflows/test-scheduled.yml`; see `skills/testing-strategy/references/test-selection.md`
- `measure_selection_size.py` — The selection-size measurement as code: the change sets of the last N non-merge commits before `--ref`, each handed to `resolve_test_scope.py --json --changed`, summarized for one `--pocket` as widened count, narrow and all-runs median/p90 (test files and share of the pocket's test-file corpus) and `via` attribution. Every run is over the current working tree. `--compare-ref REF` also runs the resolver exported from REF of this script's own checkout (the resolver ships with the script, not with the measured project) over the same tree and change sets, for a before/after of a resolver change. p90 uses Python's default quantile method, matching the published baseline. Pure `summarize` core; stdlib-only (bare `python3`); `--json`, `--repo-root`; exit 2 on an input it cannot trust (no commits, unknown pocket, resolver failure, plugin-cache root). Tests in `scripts/test_measure_selection_size.py`. See `skills/testing-strategy/references/test-selection.md § Selection-Size Baseline`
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
