---
id: dec-539
draft_id: dec-draft-c9d48a98
title: "Pipeline environment safety by construction: a hermetic test environment, one shared-state check at every check point, a scoped byte-exact restore"
status: accepted
category: architectural
date: 2026-11-29
summary: "Praxion's Python pockets run every test under a home, per-user locations and git configuration of its own, with outer-session variables scrubbed and five host tools refused, through one pytest plugin built on one scratch-environment leaf; one shared-state component (library plus shared_state.py) watches the git common dir's hooks and configuration by key, the Praxion home by store and three Claude files, and is called by the step-loop driver before the gate and before the commit, by the commit gate on a shell commit, by a PostToolUse hook on an out-of-loop agent's return and by the exit procedure; a first disturbance made only of Praxion's own common-dir writes is restored byte-exact under an intake authorisation; the Praxion home and the Claude files are detect-only."
tags: [environment-safety, hermetic-tests, step-loop, worktree, git-common-dir, commit-gate, process-agility, incident-prevention]
made_by: agent
agent_type: systems-architect
branch: worktree-environment-safety
pipeline_tier: standard
superseded_in_part_by: [dec-draft-419cc76c]
affected_files:
  - scripts/_scratch_environment.py
  - scripts/_shipped_render.py
  - scripts/check_gates_bite.py
  - tests/support/hermetic.py
  - tests/support/opt_out_census.py
  - conftest.py
  - eval/tests/conftest.py
  - task-chronograph-mcp/tests/conftest.py
  - scripts/shared_state.py
  - scripts/_shared_state.py
  - scripts/_shared_state_capture.py
  - scripts/_shared_state_store.py
  - scripts/_shared_state_restore.py
  - scripts/_step_loop_environment.py
  - scripts/_step_loop_record.py
  - scripts/_step_loop_action.py
  - scripts/step_loop.py
  - scripts/_hook_files.py
  - hooks/hooks.json
  - hooks/compare_shared_state_on_return.py
  - hooks/heal_hook_chain.py
  - skills/software-planning/references/agent-pipeline-details.md
  - skills/goal-disambiguation/SKILL.md
  - skills/step-loop/references/stop-recoveries.md
  - rules/swe/testing-conventions.md
  - skills/software-planning/references/decomposition-guide.md
affected_reqs: []
dissent: "A digest in the step-loop record path alone would have caught both of project-lifecycle's costliest incidents at a fraction of the scope."
---

## Context

In one pipeline, a live `praxion-project apply` inside the linked worktree rewrote the main checkout's shared `.git/hooks` and `.git/config` twice (29.3 h of gap waiting on two "restore?" questions). Test subprocesses wrote 23 state stores into the real `~/.praxion`; installer journeys reached the host's `brew`, `npm` and `launchctl`; a fixture commit ran the commit gate on a runner with no plugin registry and surfaced 57 h late on CI (it reproduces under an empty home with no `CLAUDE*`/`GIT_*` variables). No test fails when a test writes the real home, so each was found by the orchestrator's hand checks (at least 13 in one pipeline) or by CI after the merge. A linked worktree shares the git common dir by git's design.

The process-agility study proposed this decision (its proposal record, `dec-draft-cd5d9333`, stays beside the study and is not promoted); the user adopted it on 2026-11-28. This record takes that decision with the design, and with the spec's two narrowings: the Praxion home is detect-and-refuse only (its registry is timestamped and other projects write their state stores there, so an unattended restore could delete another project's state), and there is one home per test, not per session (a shared home is shared mutable state between tests).

Existing partial isolation was reused, not duplicated: the scrub list three helpers carry (`kernel_sandbox.isolated_env`, the shipped-template check's owned home, the gate probes' scrub), the driver's `TreeDisturbed` guard and its file-derived `commit-disturbed-tree` stop, and the hook writer's knowledge of what it writes (`_hook_files.py`, the release history's commit-gate digests).

## Decision

1. **A hermetic test environment for Praxion's own Python pockets.** A new leaf `scripts/_scratch_environment.py` becomes the one definition of the scrub list and the XDG names; the shipped-template check and the gate probes import it. One pytest plugin, `tests/support/hermetic.py`, registered as `praxion_hermetic` by the root, `eval` and `task-chronograph-mcp` conftests, gives every test its own `HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME` and git configuration (through `os.environ`, so every child process inherits it), scrubs the outer session's variables, keeps caches and toolchain homes real by a declared list, and puts read-only stand-ins first on `PATH`: `brew`, `npm`, `launchctl` and `pipx` refuse, `uv` refuses `uv tool` only. Two markers lift one protection each with a reason (`uses_real_host_tools`, `uses_real_home`); each pocket carries a canary, and a census in the root default run fails on a missing or placeholder reason or more than five declarations. Nothing of this ships to managed projects. Under it, the per-process floor home is set in `pytest_configure` for the controller and every xdist worker, beneath each test's own home, and the read-only `developer_identity` session fixture is read once before the floor, so module- and session-scoped fixtures and import-time code never see the real home.
2. **One shared-state component behind every check point.** A library (`scripts/_shared_state*.py`, stdlib-only and 3.9-safe) and a command (`scripts/shared_state.py`) capture the watched state: every entry of the common dir's `hooks/` and of `praxion-hooks/` (bytes, link and target, executable bit), every configuration key except `branch.*` and `remote.*`, everything under the Praxion home except inside a state store that existed at the reference and the registry's lock, and the Claude directory's settings file, global instructions link and plugin registry. The pipeline's reference, content-addressed bytes of the common-dir surfaces and an append-only event log live under `.ai-work/<slug>/shared-state/`. The step-loop driver compares in-process after an agent's end and before its gate, and before every commit it makes; a disturbance leaves the request pending, writes no record and stops with `environment-disturbed`, a stop the pure action re-derives from the open disturbance. A fourth blocking commit-gate entry compares before a shell commit in a checkout with an active reference; a PostToolUse `Agent|Task` hook compares on a foreground out-of-loop agent's return, and a record-only `SubagentStop` comparison on the same adapter covers background agents (whose PostToolUse return is only the launch); the exit procedure compares once against the intake reference and closes it. Reports never print watched contents or any value but Praxion's two keys.
3. **A scoped, byte-exact restore.** Only under the authorisation the user gives in the intake batch, only for a pipeline's first disturbance, only when every changed entry is Praxion's own write to the common dir (bytes the installed release's hook writer would write there, an earlier release's commit gate the history records, a merge-driver value in one of the three shapes releases write, or `core.hooksPath` naming `<common dir>/praxion-hooks`), the reference's bytes are put back exactly, never recomposed, then compared again, logged in `LEARNINGS.md` and told in one line. The exit never restores. The Praxion home and the Claude files are never restored by the tool. A second disturbance stops for a root-cause step. A change the user accepts becomes the reference for its entries only.
4. **Legitimate writers stop a pipeline at most once.** Git's own bookkeeping is not watched; Praxion's session-start hook-chain heal defers while the checkout holds an active reference; a plugin update stops once and is accepted.
5. **Live writing verbs run only in throwaway clones**, stated in the planning guidance and the path-scoped testing conventions; one run in the pipeline's worktree anyway is caught at its step.

## Considered Options

### Procedure only (status quo)

Prompts forbid writing verbs and the orchestrator checks by hand. It failed twice in one pipeline and finds disturbances late.

### A digest in the step-loop `record` path only (steelmanned runner-up)

Far smaller, and it would have caught both costliest incidents, which were driven steps. It misses every out-of-loop commit and return, where the pipeline's late defects came from, and gives the exit nothing to compare against.

### Hermetic tests without a digest

Prevents the test-born incidents but not an agent's or the orchestrator's own live run of a writing verb.

### The harness's OS sandbox denying writes to the watched paths

Prevention instead of detection. Rejected now: git's own legitimate configuration writes and the orchestrator's restores would be refused, the sandbox does not cover the Write and Edit tools or processes outside Bash, and its availability differs by platform. It stays a candidate complement once detection's false-stop rate is known.

### Auto-accepting known writers' changes

Removes the plugin-update stop, but adds a third way for the reference to change and lets a writer accept its own write, the loophole the check exists to close.

### Whole-file digests of the configuration and the Praxion home

Simplest capture, but every new branch (an editor writes `branch.<name>.vscode-merge-base`), every remote and every state-store commit would stop a pipeline.

## Consequences

Positive:

- Detection moves from the orchestrator's manual look to a mechanical stop at the step that made the change; the 57-hour fixture class goes red at its own step on any machine.
- The restore question disappears for the narrow, known-good case, with every restore logged and counted.
- One definition of "a scratch environment" and one of "the watched state", shared by every caller.

Negative:

- Tests that silently relied on the real home go red once; the opt-out marker can grow into a loophole, bounded by the census.
- One more interpreter start on every commit command; two comparisons per driven step.
- The heal does not repair a hook chain during a pipeline; a plugin update costs one stop.
- Copies of hook bytes and of the configuration file sit in the pipeline's gitignored store (0600, digest-named, never printed).

## Disconfirmation

- **Falsifier:** a disturbance of the watched set reaches a commit without an `environment-disturbed` stop, or the exit comparison finds a difference the per-step checks missed.
- **Steelmanned runner-up:** a digest in `record` only — far simpler, and it would have caught both costliest incidents. It loses because the out-of-loop commits and returns carried the late defects and the exit needs the same compare to mean anything.
- **Reversal trigger:** a fixture-on/off replay of recorded step scopes shows gate time up by more than 10 percent; or more than one false `environment-disturbed` stop per pipeline (acceptances, read from the log) over two pipelines; or more than five opt-out declarations; or an exit mismatch the per-step checks missed.

**Activation:** yes — architectural, several honest alternatives with a steelmanned runner-up; Tier-B not invoked (no security, one-way-door or user-visible-breaking stakes: every part is reversible by a plugin release).
