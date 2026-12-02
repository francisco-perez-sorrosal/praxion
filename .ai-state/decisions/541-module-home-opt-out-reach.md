---
id: dec-541
draft_id: dec-draft-419cc76c
title: A module's home opt-out reaches the module's own scoped fixtures, and the real uv travels as UV
status: accepted
category: behavioral
date: 2026-12-01
summary: "A module whose pytestmark declares uses_real_home now runs its module-scoped fixtures under the developer's home, per-user locations and git configuration, lifted by the test-environment plugin for the module's scope and restored after it; a function or class declaration still lifts per test. The census unit (declaration sites, at most five) is unchanged. Alongside, the plugin pins the run's real uv as UV in the floor, so a nested run resolves the same uv whichever runner started the outer one. Every other clause of dec-539 stands."
tags: [environment-safety, hermetic-tests, opt-out, pytest-plugin, uv]
made_by: agent
agent_type: systems-architect
branch: worktree-rework-hermetic-uv-and-module-opt-out
pipeline_tier: lightweight
supersedes_in_part: [dec-539]
affected_files:
  - tests/support/hermetic.py
  - tests/test_hermetic_opt_outs.py
  - tests/test_hermetic_environment.py
  - tests/acceptance/drivers/hermetic_environment.py
  - tests/acceptance/test_writer_kits_run_confined.py
  - tests/acceptance/test_confined_kits_stay_inside_their_sandbox.py
affected_reqs: []
---

## Context

dec-539 made Praxion's test environment hermetic by default. Its per-process floor home is set in `pytest_configure` "so module- and session-scoped fixtures and import-time code never see the real home". The `uses_real_home` marker then lifts the redirect inside the per-test fixture only. A module that opts out as a whole (`pytestmark`) therefore ran its module-scoped fixtures under the floor home. The two sandbox-kit acceptance modules worked around this by reading the account's home from the password database and patching `HOME` by hand. That source is wrong under a scratch shell, and the lift is partial: `XDG_*` and the git redirect stay in place (ledger row td-721).

Separately, the plugin's real `uv` came from `UV` when `uv run` started the run and otherwise from the first `uv` on the search path. Under a bare root-interpreter run, a nested run started from a scenario's shell, whose search path begins with a recording `uv`, took that stand-in for the real one. The host-tool scenario therefore passed under `uv run` and failed bare (td-726).

## Decision

1. **The reach of `uses_real_home` follows its declaration site.** On a module's own `pytestmark` it reaches the module's module-scoped fixtures and each of its tests. On a class or a function it reaches each covered test only. A module-scoped autouse fixture in the plugin enforces the module reach. It validates the reason through the same `declared_opt_outs` the per-test fixture uses (no lift without a real reason), applies the same `lift_home_redirect` from the run's recorded real locations, and restores the environment exactly when the module scope ends. The marker stays the only channel to the real home. The census still counts declaration sites, and a module's `pytestmark` is one site.
2. **The real `uv` is resolved once and carried down.** At the outermost run the real `uv` is `UV` when it names an executable, otherwise the first `uv` on the starting search path, otherwise none. The floor pins it as `UV` (or removes `UV` when there is none), so every test, child and nested run uses the same one. A bare outermost run from a shell whose first `uv` is a stand-in takes the stand-in; that is a declared limit with the remedy "set `UV`".

## Considered Options

### Option 1: lift the floor for an opted-out module (chosen)

Pros: one channel to the real home, which the census sees completely; the full lift, consistent with the module's tests; the source is the run's home, not the account's. Cons: a session or package fixture created lazily inside an opted-out module would cache real-home values (declared limit).

### Option 2: a public `real_home` fixture

Rejected. A fixture request is a second channel the census cannot count unless the fixture checks for the marker at runtime, which duplicates the marker. Every consumer would also re-implement the lift.

### Option 3: lift the floor process-wide when any module opts out

Rejected: it breaks isolation for every other module.

### Option 4 (for the uv source): the scenario's driver sets or strips `UV`

Rejected. Setting it turns one scenario green but leaves every test's environment dependent on the launcher. Stripping it leaves a bare run with no source but the search path, because the root `.venv` holds no `uv` binary.

## Consequences

- Positive: the opt-out's reach is a stated, enforced contract of the plugin. The two sandbox-kit modules lose their `pwd` workaround. The host-tool scenario gives one verdict under both runners. Every test sees the same `UV` whatever the launcher.
- Negative: an opted-out module's fixtures now also see the real `XDG_*` and the machine's git configuration. A class-scoped fixture under a class-level opt-out still runs under the floor (declared limit; the reversal is a class-scope twin with no census change). Every test environment carries one more variable, which only the plugin reads.

## Prior Decision

Narrows one clause of dec-539: "module- and session-scoped fixtures and import-time code never see the real home". It now reads that session-scoped fixtures, import-time code and the module-scoped fixtures of any module that does not declare `uses_real_home` in its own `pytestmark` never see the real home. Every other clause of dec-539 stands unchanged: the per-test home, the scrub, the keep-list, the refusing stand-ins, the two markers with a reason, the canaries, the census bound of five and its reversal trigger, the shared-state check and the restore.
