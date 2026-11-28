---
id: dec-draft-cd93b14c
title: Three shipped baselines are corrected at their source so their pinned and current readers both accept them
status: proposed
category: architectural
date: 2026-11-25
summary: "biome.json loses its \"//\" key and its top-level organizeImports (Biome 1.9.4, the pre-commit pin, and 2.6.9 both refused it); the fitness meta-citation test template takes ruff's import-block and format fixes (refused at 0.15.22, the pin, and 0.17.6); eslint.config.mjs takes Prettier's layout under the shipped Prettier baseline (refused at 3.0.0 and 3.10.1). Each correction was reproduced against its pinned and latest readers. Projects already onboarded keep their copies."
tags: [shipped-templates, onboarding, biome, ruff, prettier, baselines]
made_by: agent
agent_type: systems-architect
branch: worktree-shipped-template-liveness
pipeline_tier: standard
affected_files:
  - skills/typescript-development/assets/biome.json
  - claude/aac-templates/fitness-test-meta-citation.py.tmpl
  - skills/typescript-development/assets/eslint.config.mjs
affected_reqs: [REQ-13]
---

## Context

At base `4c6d4fd5` three shipped files failed their readers on the pinned and the latest releases alike, so they were shipped defects, not upstream movement: every non-framework TypeScript project got a `biome.json` its own Biome refuses; every project with the fitness scaffold got a test file its own ruff reports; every framework project got an ESLint config its own Prettier reports. The user chose to fix them in this pipeline so the new check starts green and its first red is news. A shipped template change is a published-surface change.

**Activation:** no — each correction is the tool's own output, reproduced against both readers; no trade-off is open.

## Decision

- **`skills/typescript-development/assets/biome.json`:** remove the `"//"` key and the top-level `organizeImports`; keep `$schema` at 1.9.4 (the pre-commit pin). Reproduced 2026-11-25 on a stand-in with the shipped `tsconfig.json`: `biome check .` exit 0 at 1.9.4 and at 2.6.9 (two infos: schema-version note, `recommended` deprecated in favour of `preset`). The removed note's content already lives in onboarding sub-step 8e.3 and the typescript-development skill.
- **`claude/aac-templates/fitness-test-meta-citation.py.tmpl`:** remove the second blank line after the import block (ruff I001) and join the `enumerate(...)` call onto one line (ruff format, line length 100). Reproduced: `ruff check .` and `ruff format --check .` exit 0 at 0.15.22 and 0.17.6 under the shipped ruff block; the fitness tests still pass.
- **`skills/typescript-development/assets/eslint.config.mjs`:** lay out the `export default tseslint.config(...)` call as Prettier 3.10.1 prints it under the shipped `.prettierrc.json` (the last object argument hugged). `eslint .` still exits 0 at 10.15.0.

## Considered Options

### Option 1: correct each file at its source (chosen)

- **Pro:** the defect stops reaching new projects; the check starts green.
- **Con:** already-onboarded projects keep their copies (migration out of scope by the user's assumption).

### Option 2: ship the check red and file each defect

- **Con:** a check red on arrival teaches its readers to ignore it.

### Option 3: mark the three pairs not run

- **Con:** hides three real defects behind the check meant to surface them.

### Rejected variant: `biome.jsonc` with real comments

Keeps the note, but changes the destination name onboarding writes and every reader that looks for `biome.json`.

## Consequences

**Positive:** three onboarding paths stop shipping a config their own tool refuses.

**Negative:** Biome's `recommended` field is deprecated in 2.x and its replacement (`preset`) is refused by 1.9.4, so the next Biome major forces the pre-commit pin to move first; the check reports that deprecation every week until then. The framework path's pinned Biome hook still refuses `eslint.config.mjs` (and every file Prettier formats); that is a separate defect raised for the user's decision, not corrected here.

## Disconfirmation

- **Falsifier:** any of the three corrected files refused by its pinned reader at the pin's release, or by its run reader at the release current when this lands.
- **Steelmanned runner-up:** bump the shipped Biome pin to 2.x and migrate `biome.json` to 2.x syntax (`assist`, `preset`), so the config matches the release a project installs today. It loses because it moves a pin the user's assumptions put out of scope and changes the hook every Biome-path project runs at commit time, to fix a file that two key deletions already make valid for both.
- **Reversal trigger:** Biome removes `recommended`, or the pinned Biome is bumped for any reason; then migrate the file to the new major's syntax in the same change as the pin.
