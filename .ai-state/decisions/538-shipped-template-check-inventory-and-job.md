---
id: dec-538
draft_id: dec-draft-3e72dafd
title: A weekly check renders shipped files through praxion-project into one scratch project per stack and runs their unpinned readers at their latest releases, driven by an inventory held to the contract
status: accepted
category: architectural
date: 2026-11-28
summary: "scripts/check_shipped_templates.py (stdlib) renders what onboarding writes by running the checked tree's own praxion-project apply --profile all in a fresh scratch project per Stack the contract distinguishes. It does this under a temporary HOME it owns, so nothing reaches the machine's project registry. It fills only placeholders a file says to replace, installs each reader the inventory marks run with uv, npm or rustup at the release a no-version install resolves, and runs it in checking mode. It also runs a derived canary and prints a human report plus one JSON line. scripts/shipped_inventory.toml lists every file under the six shipped directories, with its placement (capability, stacks, destination, or none) and every reader with one standing; a root test holds each placement to praxion-project plan --json per stack, joined to the contract rows, plus the dry run of the installer a row names. A sixth independent Gate liveness job runs it weekly with setup-node at lts/* and the image's rustup."
tags: [gate-liveness, onboarding, shipped-templates, upstream-drift, canary, workflow, inventory, project-contract]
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
  - scripts/test_check_shipped_templates.py
  - .github/workflows/gate-liveness.yml
affected_reqs: [REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19]
---

## Context

For 18 days every newly onboarded project got a starter import-linter contract that import-linter 2.16 and later reject (dec-526). Praxion's CI stayed green because it reads its own lock, while a managed project installs whatever is current.

Since v0.70.0, onboarding is `praxion-project`, a deterministic writer of contract rows over templates (`scripts/_contract_*.py`). It strips each template's maintainer header and selects rows by capability and by the stacks a project's manifests show. The first draft of this decision rendered by copying shipped bytes the way agent-followed phase prose said to. That prose is gone, and the contract now does the writing. The Gate liveness workflow (dec-520) hosts weekly proofs that gates bite. Two of its invariant tests refuse a job-level pytest line outside the liveness scenario trees, and any pytest line that names the fitness tree.

**Activation:** fired: a new gate, a reader of a published surface, and an onboarding-fidelity claim. The uncertainties were measured at $0 in scratch projects under a sandboxed home:

- `praxion-project apply --profile all` takes 0.2 to 0.5 s per stand-in project.
- Its plan JSON reports the plugin root as the checkout the command runs from.
- Its registry follows `HOME`.

## Decision

- **Onboarding renders.** For each `Stack` member (`python`, `js-ts`, `js-ts-framework`, `rust`, `go`), the check makes a scratch project outside the checkout: `git init`, the stack's stand-in files, then `<tree>/scripts/praxion-project apply -C <project> --profile all --allow-dirty --json`. That last command runs with `HOME` and the four `XDG_*` variables in a temporary home the check removes. The check adds only declared placeholder fills and the stand-in files. A placeholder left over, two braces not directly after a dollar sign as onboarding's own rule reads them, is red.
- **The inventory is data, held to the contract.** `scripts/shipped_inventory.toml` holds one entry per shipped file under the six directories, with its placement and its readers (a sum type: pinned, run, not run). A file onboarding writes to several places (the finalize hook, in four git hook slots) names one of them as its `destination`, the copy its readers run on; the root test requires that destination to be one of the places onboarding writes the file, so the other copies stay named in the contract alone. An unplaced entry holds only not-run readers. The same file holds one invocation per run tool (stack, installer, packages by name only, commands, configuration files, checked files, the shipped file that states the command), the stand-ins and the canary. Root tests check each entry against two sources. The first is `praxion-project plan --profile all --json` in a scratch project per stack, joined by surface id to the contract rows' templates. The second is the `--dry-run` of the in-project installer a row names (the diagram kit). On a disagreement the tests name the entry, a stack and the destination. A placed entry with no reader fails the same way. When the contract starts writing a file again, the suite stays red until its entry names its readers. From then on the check runs them, with no change to its code.
- **Readers at latest, in checking mode.** One invocation per tool, in one stack: `uv add --dev`, `npm install --save-dev`, or `rustup toolchain install` reading the rendered `rust-toolchain.toml` in a dedicated `RUSTUP_HOME`. Versions are read from what was installed. An install that fails is `not run`, and red. A fixing mode never turns a failure into a pass. Deprecations are reported, never failed.
- **The canary.** The rendered, filled starter contract with `broken_contract_guidance` renamed `description` must be rejected by import-linter at the version the run used. If it is accepted, the run is red and says the canary no longer bites.
- **The job.** `shipped-templates` is a sixth Gate liveness job. It is read-only, holds no secret, waits on no other job, uses actions pinned by commit, and carries a `# sized:` limit from a measured run. Its only `run:` line is the check's command, which names neither pytest nor the fitness tree. It sets up Node with `actions/setup-node` at `lts/*`, uses the image's `rustup`, and runs no `uv sync`.

## Considered Options

### Run `praxion-project` as a subprocess (chosen)

The bytes the readers see are the bytes a fresh project receives, by construction. The command is the published surface, with documented exit codes, so the coupling stays at contract level. Cost: about 2.5 s per run.

### Import the contract modules and call the writer in-process

This gives the same bytes without a subprocess. It couples the check to private modules that change without notice, and it skips the command's own stack detection and answers handling.

### A renderer of the check's own, driven by the inventory (the first draft)

It is fast and self-contained. It is a second renderer whose fidelity needs tests of its own, and the contract has made it obsolete: it strips headers and selects by stack in ways a copy-or-append renderer cannot follow.

### Derive placements at read time instead of storing them

There would be nothing to keep in sync. But there would be no record for an auditor to read, no stored claim for REQ-03's mutations to break, and no place where a reader of a newly written file must be given a standing.

## Consequences

- Positive: the check reads exactly what onboarding writes, from the tree being checked. The inventory cannot fall behind the contract. Adding a reader is an inventory edit. The machine's project registry is never touched.
- Positive: a `praxion-project` regression shows up as a named `not run` in the weekly job, and as a red inventory test in the root suite.
- Negative: two subprocess layers (onboarding, then each tool). A new installer kind (beyond uv, npm and rustup) is still a code change.
- Negative: under Spec Question 6 option 1, each formatter runs over the files the inventory names, not the whole project. Its refusal of Praxion's own record and instruction files is reported as not-run readers with a ledger row, until an ignore scope ships.

## Disconfirmation

- **Falsifier:** the decision is wrong if a weekly red, or a defect that reached a managed project unseen, traces to a difference between what the check rendered and what `praxion-project` writes into a fresh project of that stack, for example a stand-in file shadowing a written one.
- **Steelmanned runner-up:** the in-process call. It is just as faithful byte-for-byte, needs no `HOME` sandbox for the writer, and is a few hundred milliseconds faster. If the CLI's JSON grew unstable, it would also be the more robust route.
- **Reversal trigger:** `praxion-project apply` refuses a fresh stand-in project in a way the check cannot avoid by changing its input. Or the command's JSON changes shape twice in a release cycle. Then call the writer in-process through one adapter module.
