---
id: dec-draft-cd93b14c
title: Shipped baselines are corrected at their source, and the framework path no longer gets a pre-commit Biome hook that refuses what Prettier formats
status: proposed
category: architectural
date: 2026-11-25
summary: "biome.json loses its \"//\" key and its top-level organizeImports (Biome 1.9.4, the pre-commit pin, and 2.6.9 both refused it); the fitness meta-citation test template takes ruff's import-block and format fixes (refused at 0.15.22, the pin, and 0.17.6); eslint.config.mjs takes Prettier's layout under the shipped Prettier baseline (refused at 3.0.0 and 3.10.1). Each correction was reproduced against its pinned and latest readers. Projects already onboarded keep their copies. Onboarding sub-step 8e.4 also changes (an onboarding-contract change): the pre-commit Biome hook is kept only when sub-step 8e.3 installed biome.json, because the pinned Biome refuses every file the framework path's Prettier formats; the shipped pre-commit config's header comment says the same."
tags: [shipped-templates, onboarding, onboarding-contract, biome, ruff, prettier, pre-commit, baselines]
made_by: agent
agent_type: systems-architect
branch: worktree-shipped-template-liveness
pipeline_tier: standard
affected_files:
  - skills/typescript-development/assets/biome.json
  - claude/aac-templates/fitness-test-meta-citation.py.tmpl
  - skills/typescript-development/assets/eslint.config.mjs
  - skills/onboard-project/references/phases-optional.md
  - claude/project-baseline/pre-commit-config.yaml
affected_reqs: [REQ-13]
---

## Context

At base `4c6d4fd5` three shipped files failed their readers on the pinned and the latest releases alike, so they were shipped defects, not upstream movement: every non-framework TypeScript project got a `biome.json` its own Biome refuses; every project with the fitness scaffold got a test file its own ruff reports; every framework project got an ESLint config its own Prettier reports. The user chose to fix them in this pipeline so the new check starts green and its first red is news. A shipped template change is a published-surface change.

A fourth defect surfaced while confirming that each corrected file stays accepted by every pinned reader of it: sub-step 8e.4 keeps the pre-commit `# --- JS/TS` block whenever `package.json` exists, so a framework project (the ESLint and Prettier path of 8e.3) gets the `biome-check` hook, pinned at Biome 1.9.4, whose entry is `biome check --write`, with no `biome.json` to configure it. Biome then formats with its defaults (tab indentation) and refuses every file Prettier formats (`@biomejs/biome@1.9.4 check` exits 1, "Formatter would have printed the following content", for all five files of a framework stand-in): the two formatters never converge, the failure the shipped config's own pin-coherence note warns of, for every framework project that runs `pre-commit install`. The user answered on 2026-11-27 to fix it minimally.

**Activation:** no — each correction is the tool's own output, reproduced against both readers; no trade-off is open.

## Decision

- **`skills/typescript-development/assets/biome.json`:** remove the `"//"` key and the top-level `organizeImports`; keep `$schema` at 1.9.4 (the pre-commit pin). Reproduced 2026-11-25 on a stand-in with the shipped `tsconfig.json`: `biome check .` exit 0 at 1.9.4 and at 2.6.9 (two infos: schema-version note, `recommended` deprecated in favour of `preset`). The removed note's content already lives in onboarding sub-step 8e.3 and the typescript-development skill.
- **`claude/aac-templates/fitness-test-meta-citation.py.tmpl`:** remove the second blank line after the import block (ruff I001) and join the `enumerate(...)` call onto one line (ruff format, line length 100). Reproduced: `ruff check .` and `ruff format --check .` exit 0 at 0.15.22 and 0.17.6 under the shipped ruff block; the fitness tests still pass.
- **`skills/typescript-development/assets/eslint.config.mjs`:** lay out the `export default tseslint.config(...)` call as Prettier 3.10.1 prints it under the shipped `.prettierrc.json` (the last object argument hugged). `eslint .` still exits 0 at 10.15.0.
- **`skills/onboard-project/references/phases-optional.md`, sub-step 8e.4 (onboarding contract):** the `# --- JS/TS` repo block of the pre-commit config is kept only when sub-step 8e.3 installed `biome.json` (the Biome path); on the framework path, and when `package.json` is absent, it is stripped like the other non-applicable blocks. The framework path then has no JS/TS hook from pre-commit; its ESLint and Prettier run through the project's own scripts and CI, which is the state the config's own pin-coherence rule argues for. One clause in the instruction, no new step.
- **`claude/project-baseline/pre-commit-config.yaml`:** the header comment and the `# --- JS/TS` block's comment say the same (keep iff `biome.json` was installed). The hook revisions stay as pinned.

## Considered Options

### Option 1: correct each file at its source (chosen)

- **Pro:** the defect stops reaching new projects; the check starts green.
- **Con:** already-onboarded projects keep their copies (migration out of scope by the user's assumption).

### Option 2: ship the check red and file each defect

- **Con:** a check red on arrival teaches its readers to ignore it.

### Option 3: mark the three pairs not run

- **Con:** hides three real defects behind the check meant to surface them.

### Option 4: strip the Biome hook on the framework path (chosen for the fourth defect)

- **Pro:** one clause and one comment; removes a hook that can never agree with the framework path's formatter.
- **Con:** the framework path has no commit-time JS/TS check from pre-commit.

### Option 5: add a `repo: local` Prettier hook on the framework path

- **Pro:** keeps a commit-time formatter there, mirroring the Rust block.
- **Con:** more scope and a new hook to keep; not chosen by the user.

### Option 6: leave the framework path's hook and file a ledger row

- **Con:** REQ-13's pinned-reader clause would have to exclude the hook; the defect keeps reaching new projects.

### Rejected variant: `biome.jsonc` with real comments

Keeps the note, but changes the destination name onboarding writes and every reader that looks for `biome.json`.

## Consequences

**Positive:** three onboarding paths stop shipping a config their own tool refuses.

**Negative:** Biome's `recommended` field is deprecated in 2.x and its replacement (`preset`) is refused by 1.9.4, so the next Biome major forces the pre-commit pin to move first; the check reports that deprecation every week until then. The framework path loses its commit-time JS/TS hook from pre-commit (its ESLint and Prettier run through the project's own scripts and CI); projects already onboarded keep the hook they have, since onboarding never overwrites an existing config and migration is out of scope. The onboarding contract for sub-step 8e.4 changes, so a verifier reads the instruction and the shipped config comment together.

## Disconfirmation

- **Falsifier:** any of the three corrected files refused by its pinned reader at the pin's release, or by its run reader at the release current when this lands; or a framework-path project onboarded after this change that still receives the Biome hook.
- **Steelmanned runner-up:** bump the shipped Biome pin to 2.x and migrate `biome.json` to 2.x syntax (`assist`, `preset`), so the config matches the release a project installs today. It loses because it moves a pin the user's assumptions put out of scope and changes the hook every Biome-path project runs at commit time, to fix a file that two key deletions already make valid for both.
- **Reversal trigger:** Biome removes `recommended`, or the pinned Biome is bumped for any reason; then migrate the file to the new major's syntax in the same change as the pin.
