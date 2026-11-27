# Architecture baseline: delegating the as-built documents

Read after a successful apply that added `arch` to a repository with code in it. Back to [SKILL.md](../SKILL.md).

This is model-written content, not a contract surface: the tool installs none of it and never reports it as current or missing. A failed or skipped baseline leaves the project fully set up.

## When to run it

Run it when all of these hold, and say which one is false when you skip:

- `answers.capabilities` of the applied plan holds `arch`.
- The repository has source code to read. An empty new project has nothing to baseline; the first feature pipeline writes the documents.
- Neither `.ai-state/DESIGN.md` nor `docs/architecture.md` exists. A re-run, or a project with its own documents, keeps what is there.

The confirmation before the apply already told the person a baseline would be drafted, so no second question is asked. It takes about five to fifteen minutes for a medium project, longer for a large one.

## The delegation

Start the `systems-architect` agent with `Task`, in a fresh context. The prompt carries all of these:

1. **Mode.** Baseline audit, with no feature in scope: read the existing code and describe the as-built state, not a future design target.
2. **Inputs.** The project root, and the stacks you detected, so the scan is scoped correctly.
3. **Outputs, required.**
   - `.ai-state/DESIGN.md`, from the `ARCHITECTURE_TEMPLATE.md` asset of the `software-planning` skill: overview, system context, components with a table, data flow, quality attributes and open questions. Claims the code does not verify carry the template's ownership tags.
   - `docs/architecture.md`, from the `ARCHITECTURE_GUIDE_TEMPLATE.md` asset of the `doc-management` skill: the built components only. Every name and path must resolve on disk; the architect verifies each with `ls` or a glob.
4. **Output, the agent's call.** One decision-record draft under `.ai-state/decisions/drafts/`, only when the reading finds a load-bearing invariant that the code does not make obvious: a one-way module dependency, a layer boundary, a data-flow constraint. No ceremonial "architecture baselined" record.
5. **Never.**
   - Write a feature plan or a pre-refactor plan; no feature is in scope.
   - Invent a component. Every table row and diagram element is verified against the code.
   - Go deeper than the component level in a diagram; deeper views belong to later feature work.
   - Touch source code, tests or any other documentation.

For diagrams, the architect follows the `likec4-diagramming` skill: author the model against the project's style kit, regenerate with that skill's command and clear its review checks. When the project has no style kit yet, that skill says how to install one first.

## What the architect reads

Tell the architect to read the code and the configuration that build it, not generated, vendored or dependency directories, and to size the scan to the project: a medium project fits one pass, a large one is read by its top-level components and says what it left unread. A claim it cannot verify is marked as such, never stated as fact.

## Afterwards

Read both documents once to confirm they exist and are shaped as asked, then report their paths. If the project exposes an API (REST, a library, an MCP server), add one line pointing the person to `/document-api`; never start it.

If the architect fails or times out, say so in one line: the documents were not produced, the setup is complete, and re-running this skill or the first feature pipeline retries it. Name any document the architect left incomplete, so the person does not mistake it for a baseline.
