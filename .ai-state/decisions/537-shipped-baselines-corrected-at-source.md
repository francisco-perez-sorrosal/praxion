---
id: dec-537
draft_id: dec-draft-cd93b14c
title: Three shipped templates are corrected at their source so each reader a managed project installs accepts them, and the contract version moves with them
status: accepted
category: architectural
date: 2026-11-28
summary: "Three shipped templates are corrected. biome.json loses its \"//\" key and its top-level organizeImports, which latest Biome refuses as configuration, and its linter rules key, whose recommended latest Biome deprecates and which is the default in every Biome release. The fitness meta-citation test template orders its imports as ruff's default isort does, which ruff's defaults otherwise refuse (I001). eslint.config.mjs takes Prettier's layout under the shipped .prettierrc.json. Each file is written into projects by praxion-project (quality, and the aac seed), and each correction is the tool's own output. A template byte is in the contract digest, and v0.70.0 is released, so CONTRACT_VERSION moves to the next unreleased release, the three rows' changed_in move to it, and the version-bump test is re-pinned. Projects already onboarded keep their copies. The earlier draft's onboarding-contract clause (keep the pre-commit Biome hook only on the Biome path) is retired: onboarding writes no pre-commit config."
tags: [shipped-templates, onboarding, project-contract, biome, ruff, prettier, baselines]
made_by: agent
agent_type: systems-architect
branch: worktree-shipped-template-liveness
pipeline_tier: standard
affected_files:
  - skills/typescript-development/assets/biome.json
  - claude/aac-templates/fitness-test-meta-citation.py.tmpl
  - skills/typescript-development/assets/eslint.config.mjs
  - scripts/_contract_version.py
  - scripts/_contract_quality.py
  - scripts/_contract_aac.py
  - tests/test_contract_version_bump.py
affected_reqs: [REQ-13]
---

## Context

Three shipped files fail a reader that a managed project installs, on the branch head before this change:

- the `biome.json` that the `quality` capability writes for a plain JS/TS project, which Biome 2.6.9 refuses as configuration (unknown keys `//` and `organizeImports`);
- the `fitness/tests/test_meta_citation.py` that the `aac` capability seeds into every project, which ruff 0.17.6 refuses under its own defaults (I001);
- the `eslint.config.mjs` that `quality` writes for a framework project, which Prettier 3.10.1 refuses under the shipped `.prettierrc.json`.

These are shipped defects, not upstream movement. The user chose to fix them here (Spec Question 1), so the new check starts green and its first red is news.

The first draft of this decision also changed onboarding sub-step 8e.4, to keep the pinned pre-commit Biome hook only on the Biome path. Since v0.70.0, onboarding is `praxion-project`. No contract row writes `.pre-commit-config.yaml`, so the hook reaches no project through onboarding, and that requirement was retired. The keep-or-drop rule in the shipped config's own opening text falls under td-713.

**Activation:** no. Each correction is the tool's own output, reproduced at $0, and no trade-off is open. The contract version rule is mechanical (`tests/test_contract_version_bump.py`).

## Decision

- `skills/typescript-development/assets/biome.json`: remove the `"//"` key, the top-level `organizeImports` block and the linter's `"rules": { "recommended": true }`. `$schema` and the other keys stay. With the first two removed, Biome 2.6.9 reports no configuration error, but it reports `recommended` as deprecated in favour of `preset`. Biome 1.9.4 refuses `preset` as an unknown key, so the `rules` key goes as well: the recommended rules are the default in both releases, and both flag a `debugger` statement under the corrected file. Biome 2.6.9 then reports no deprecation. No pinned Biome reads this file in any project, because the only pin is in the unwritten pre-commit config, and that pin accepts the corrected file.
- `claude/aac-templates/fitness-test-meta-citation.py.tmpl`: order the import block as ruff's default isort does. `ruff format --isolated --check` already passes, and the fitness tests still pass.
- `skills/typescript-development/assets/eslint.config.mjs`: the `export default tseslint.config(...)` call exactly as Prettier 3.10.1 prints it under the shipped `.prettierrc.json`. `eslint .` stays green.
- The contract: `CONTRACT_VERSION` moves to the next unreleased release, the `changed_in` of rows `quality-biome`, `aac-fitness-meta-citation` and `quality-eslint` moves to it (`since` stays), and the version-bump test's pinned pair is re-pinned. No shipped file gains a decision or spec id.

## Considered Options

### Correct each file at its source (chosen)

One edit per file. Projects onboarded from then on get files their own tools accept.

### Ship the check red and file each defect

A check that is red on arrival teaches its readers to ignore it (rejected by the user, Spec Question 1).

### Mark the failing readers not run

Hides three real defects behind the check that exists to surface them (rejected, Spec Question 1).

### A `biome.jsonc` with real comments in place of the `"//"` key

It keeps the note, but changes the file name the contract row writes, and it is a row change for no reader's benefit. The note's content is already in the typescript-development skill.

## Consequences

- Positive: every project onboarded after this change gets a Biome config, a meta-citation test and an ESLint config that its own tools accept on the day it is onboarded.
- Negative: projects onboarded before keep their copies. A `CreateIfAbsent` file that differs reads `foreign` and is never overwritten. An untouched v0.70.0 seed still reads current, because the contract history in `claude/project-contract/history.json` stops at v0.69.0. Migration stays out of scope, and the history gap goes to the ledger.
- Negative: a contract version step for three layout-and-config edits, which `upgrade` reports as a newer contract.

## Disconfirmation

- **Falsifier:** the decision is wrong if a corrected file is refused by its reader, at the latest release or at a release a managed project still meets, where the uncorrected file was accepted. For example, a Biome 1.x project that relied on `organizeImports` being on, through a pin onboarding does not write.
- **Steelmanned runner-up:** leave the templates as they are and file them. Projects already onboarded carry the same bytes anyway, and only the next onboarding benefits. A no-op change avoids a contract version step and the upgrade notice it brings.
- **Reversal trigger:** a supported route by which onboarding again writes a pinned Biome 1.x reader of `biome.json`, such as a contract row for the pre-commit config. Then the `biome.json` correction is re-checked against that pin, and organize-imports is restored in a form both releases accept.

## Prior Decision

This revises the first draft of this record (2026-11-25, same id, never finalized). The three corrections stand. The onboarding-contract clause (sub-step 8e.4 keeps the Biome hook only when `biome.json` was installed) is retired with its requirement: the sub-step no longer exists, and `praxion-project` writes no pre-commit config. The contract-version clause is new: since v0.70.0, a template byte is part of a versioned contract.
