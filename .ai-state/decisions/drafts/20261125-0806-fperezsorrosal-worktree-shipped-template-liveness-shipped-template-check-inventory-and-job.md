---
id: dec-draft-3e72dafd
title: A declarative inventory of shipped files drives a weekly check that renders them and runs their unpinned readers at their latest releases
status: proposed
category: architectural
date: 2026-11-25
summary: "scripts/shipped_inventory.toml lists every file under the five shipped template and baseline directories, its onboarding placement and each reader with one standing (pinned, run, not run). scripts/check_shipped_templates.py (stdlib) renders every entry with a run reader into four stand-in projects outside the checkout by copy or append only, installs each run reader with uv, npm or rustup at the release a no-version install resolves, runs each in its checking mode, runs a derived canary (the starter contract with broken_contract_guidance renamed description) and prints a human report plus one JSON line. Fidelity to agent-followed onboarding prose is held by root-suite tests binding each placement and fill to the sub-step text. A sixth independent Gate liveness job runs it weekly with setup-node at lts/* and the image's rustup."
tags: [gate-liveness, onboarding, shipped-templates, upstream-drift, canary, workflow, inventory]
made_by: agent
agent_type: systems-architect
branch: worktree-shipped-template-liveness
pipeline_tier: standard
affected_files:
  - scripts/shipped_inventory.toml
  - scripts/check_shipped_templates.py
  - scripts/_shipped_inventory.py
  - scripts/_shipped_render.py
  - scripts/_shipped_run.py
  - scripts/test_shipped_inventory.py
  - scripts/test__shipped_inventory.py
  - scripts/test__shipped_render.py
  - scripts/test__shipped_run.py
  - scripts/test_check_shipped_templates.py
  - tests/declared-deps.toml
  - .github/workflows/gate-liveness.yml
affected_reqs: [REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19]
---

## Context

For 18 days every newly onboarded project got a starter import-linter contract that import-linter 2.16 and later reject (dec-526). Praxion's CI stayed green because it reads its own lock, while a managed project installs whatever is current. The files onboarding writes are prose-driven: sub-step 8b.2 and Phase 8e tell an agent to read a template and write the destination, so there is no renderer to call. The Gate liveness workflow (dec-520) already hosts weekly proofs that gates bite, but two of its invariant tests refuse any job-level pytest line outside the liveness scenario trees and any pytest line naming the fitness tree.

**Activation:** fired (a new gate, a published-surface reader, and an onboarding-fidelity claim with uncertainty 5/10). The lens sweep was folded into the plan's representation pass and risk table rather than run as a separate fan-out: the uncertainties are measurable and were measured at $0 in scratch directories.

## Decision

- **Inventory as data.** `scripts/shipped_inventory.toml` (outside the five shipped directories and outside onboarding's instructions, so neither ships it nor can satisfy the agreement test by naming everything) holds one entry per shipped file with its placement and readers, the stand-in projects, one invocation per run reader (installer, packages by name only, checking commands, the shipped file that states the command) and the canary. A stdlib parser turns it into a typed model whose reader is a sum type (pinned, run, not run) and refuses a broken invariant naming the entry.
- **Rendering by two verbs.** The check copies or appends shipped bytes from the tree it runs in into stand-in projects (`python`, `typescript-biome`, `typescript-framework`, `rust`) under a temp directory it removes, fills only placeholders the file or its sub-step says to replace, and turns any leftover `{{...}}` not preceded by `$` red. It does not strip template-doc comments; every stripped line is a comment no run reader interprets.
- **Fidelity checked by tests over the text.** Root-suite tests hold each placement's file name and destination to the phase section holding its sub-step, each fill key to a "replace" instruction, each command to its stated source, and every command to a checking mode.
- **Readers at latest.** One invocation per reader: `uv add --dev`, `npm install --save-dev`, `rustup toolchain install` (reading the shipped `rust-toolchain.toml`, in a dedicated `RUSTUP_HOME`). Versions come from what was installed. An install that fails is `not run`, red.
- **Canary derived, not frozen.** The rendered starter contract with each `broken_contract_guidance` option renamed `description`, judged by the same import-linter in the same run; accepted is red.
- **Host.** A sixth job, `shipped-templates`, in `.github/workflows/gate-liveness.yml`: read-only, no secret, no session, no `needs:`, actions pinned by commit (checkout, setup-uv, setup-node at `lts/*`), a `# sized:` limit from a cold-cache local reading. Its only run line is `python3 scripts/check_shipped_templates.py`; it runs no `uv sync`.

## Considered Options

### Option 1: inventory-driven renderer with text-agreement tests (chosen)

- **Pro:** works today without changing onboarding; the inventory REQ-01 needs anyway drives the engine; every fidelity claim fails loudly, naming the entry.
- **Con:** fidelity is to the instructions' names, not their semantics; a new transformation verb would pass unseen.

### Option 2: script onboarding's placements so onboarding and the check share one renderer

- **Pro:** fidelity by construction, the pattern dec-441 used for sub-steps 8b.4 and 8b.5.
- **Con:** rewrites 8b.2 and much of 8e (stack and framework detection, workspace manifests, filled contributing guide) inside a pipeline whose subject is detection, not onboarding; an onboarding-contract change of a size the task did not ask for.

### Option 3: a golden snapshot of an agent-onboarded project

- **Con:** needs an assistant session to refresh, which the job may not start; the snapshot is a copy kept elsewhere, the exact thing REQ-06 forbids.

### Hosting options

A `liveness`-marked e2e scenario would put pytest on a job run line and share a limit with unrelated scenarios; `test-scheduled.yml` would tie the health workflow's green to upstream releases. Both rejected.

## Consequences

**Positive:** an upstream release that breaks a shipped file under managed projects turns a Praxion run red within a week, naming tool, version and file; the canary proves every run still bites; the job never installs Praxion's lock.

**Negative:** a sixth runner setup each week; red runs for upstream regressions Praxion did not cause (that is the news); outcomes are per invocation, so a red lists every file one tool read; the inventory is one more file to keep, held complete by a test.

## Disconfirmation

- **Falsifier:** within the first eight weekly runs, a managed project breaks on a shipped file whose run reader the check reported passed at the same version, or a red traces to the renderer differing from what onboarding writes rather than to the shipped file.
- **Steelmanned runner-up:** Option 2. Its argument is strong: a renderer the check owns is a second implementation of onboarding, and the agreement test reads names, so the two can drift in exactly the way the check exists to catch; dec-441 already proved scripted placement works. It loses now on scope and timing, not on merit: it rewrites the most judgment-heavy phase of onboarding to serve a detector, and the detector's renderer is two verbs whose drift surface is small and stated.
- **Reversal trigger:** the first red, or the first missed defect, that traces to renderer drift; or any pipeline that scripts 8b.2 or 8e placement for its own reasons. Either moves the check to call that script, and the agreement tests become redundant.
