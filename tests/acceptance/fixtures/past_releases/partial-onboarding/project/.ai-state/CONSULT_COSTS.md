# Consultation Cost Series

Append-only. One row per consult spawn, written at disposition time alongside that consult's `CONSULT_LEDGER.md` rows. **Single writer: the convener.** Kept separate from the ledger because the ledger's grain is one row per challenge, and cost is a property of the consult.

**Append new rows as the last row of the data table below — never after the `## Column Definitions` section.** No row is ever edited or deleted. A consult re-spawned on a loop-back appends a *second* row for the same triple rather than mutating the first; aggregation sums rows per triple.

| timestamp | task-slug | discipline | stage | tokens | model | difficulty | notes |
|---|---|---|---|---|---|---|---|

## Column Definitions

- **timestamp** — ISO 8601 UTC; matches this consult's `CONSULT_LEDGER.md` rows.
- **task-slug** / **discipline** / **stage** — the join key to `CONSULT_LEDGER.md`; the triple is the consult's identity.
- **tokens** — the aggregate subagent token count the harness surfaces to the convener at that consult's completion. Digits only, no separators. A **raw observation**, never a derived or price-weighted figure.
- **model** — the tier that actually ran the consult. Load-bearing: tokens without a tier cannot be re-priced, and an all-`opus` numerator over a mixed-tier denominator is a biased comparison. Must equal the `model` on this consult's ledger rows.
- **difficulty** — `routine` | `standard` | `high-stakes`. Must equal the `difficulty` on this consult's ledger rows.
- **notes** — free text: provenance, loop-back increments, anything a later reader needs. Escape any literal `|` as `\|`.

**No `cost_usd` column.** A dollar figure decays with every price change and would inject a derivation into a file of raw observations. `tokens` + `model` is durable and re-priceable in a single pass.

**Not recorded here.** A spawn that never became a consult (blocked at discipline resolution) produces no cost row — folding a resolution failure into the cost distribution would contaminate it.
