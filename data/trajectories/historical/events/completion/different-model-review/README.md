# Different-model blind review summary

All three reviews used source-only blind packets that omitted canonical labels, first-pass decisions, and model scores. The provenance files pin the exact input and counting-policy hashes. Reviewers did not edit canonical event records.

| Windows | Model | WCEP rows decided | Proposed events | Unresolved WCEP rows / limits |
|---|---|---:|---|---|
| 2007, 2012 | `gpt-6.1-sol` | 82 | 71 accepted, 2 uncertain; plus 9 selected secondary leads in the decision ledger | Finite WCEP queue decided; not a census of all news |
| 2017, 2022 | `gpt-6.1-terra` | 135 | 39 accepted, 1 uncertain | 66 WCEP rows unresolved; secondary-source inspection partial |
| 2018, 2023 | `gpt-6.2-sol` | 94 | 113 accepted (96 arrivals and 17 legal follow-ups), 5 uncertain | Finite WCEP queue decided; scope/date issues remain |

Across the six windows, all **311 WCEP discovery rows** have independent-model dispositions. The event packets contain **223 accepted proposals and 8 uncertain proposals**. These are source-checked lower-bound candidates and follow-up records; their event proposals may include supplemental discoveries without a common source denominator. They are not daily totals, verified zeros, exhaustive event censuses, or rate-fit targets.

## Important disagreements and limits

- The 5 January 2007 Alps coach crash has conflicting contemporary reports at the threshold: the BBC says three people were injured, while the Guardian says one seriously and three other Britons less seriously hurt. The independent 2007 reviewer excluded it on the BBC account; the separate source ledger preserves the conflict. It remains unresolved.
- France 24's own timeline distinguishes a 5 December web preview from a 6 December broadcast launch; the Assemblée nationale report describes online diffusion on 6 December and cable/satellite on 7 December. The WCEP wording does not specify which milestone it means.
- Several context decisions need policy adjudication, including protest/mass-mobilization scope, territorial elections, disaster-versus-casualty thresholds, cross-border French state actions, and legal-stage versus follow-up types. Do not mix these choices silently across years.
- All reviewers explicitly say the 12-outlet daily source frame is incomplete. Selected article receipts and alternate sources do not establish completeness for unlisted days.

## Files

- `gpt-6.1-sol-older-{events,decisions,report,provenance}` — 2007 and 2012
- `gpt-6.1-terra-recent-{events,decisions,report,provenance}` — 2017 and 2022
- `gpt-6.1-terra-date-reconciliation.jsonl` — root's date/title-only linkage to current canonical rows; not type adjudication or promotion
- `gpt-6.2-sol-context-{events,decisions,report,provenance}` — 2018 and 2023
- [Alternative-source review ledger](../alternative-source-reviews.jsonl) — source conflicts, replacement sources, and unresolved mapping notes

The original multi-window evaluator still refuses to score. Its primary gate is a source-complete, independently coded daily observation panel, which none of these blind review packets provides.
