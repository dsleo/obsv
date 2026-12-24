# Historical benchmark reviewed input contract

The canonical benchmark builder accepts two optional, human-authored JSONL inputs under `data/trajectories/historical/events/completion/`. Neither file is generated from WCEP, GDELT, source hits or model review proposals. If absent, the corresponding readiness gate stays closed. Both files and the counting policy are hashed in `benchmark/readiness.json`; `--check` detects an added, changed or removed file.

## Reviewed daily counts

`reviewed-daily-panel.jsonl` may contain completed days from multiple review windows. The canonical builder ingests rows for the 2017 and 2022 target campaigns. Each target row must have:

- `campaignId`, an ISO `date` inside that campaign, and the current `policyId` from `benchmark/counting-policy-presidential-20-week-v2.json`;
- `completeObservedTotal` as a nonnegative integer, `reviewedZero` equal to whether the total is zero, `panelComplete: true`, and `independentStatus: "accepted"`;
- distinct, nonempty `coderId` and `secondCoderId`, plus nonempty, unique `sourceReceipts` IDs;
- `sourceFrameVerified: true`, `searchStoppingRuleSatisfied: true`, `sourcesChecked` containing every frozen domain in `source-panel.json` exactly once, and `unverifiedSourceDomains: []`.

The total must equal the number of independently accepted canonical occurrences on that date. Duplicate target days and inconsistent rows fail the build. Accepted rows enter `benchmark/observations.jsonl.gz` as a separate `reviewed_declared_source_frame` channel; discovery channels remain incomplete. The full 2017/2022 campaign day set must be covered before canonical `countReady` can pass. The separate 20-week multiwindow comparison has its own narrower window gate.

## Verified actor/type exposure

`verified-risk-exposure.jsonl` may contain one row for each generated target `campaignId`/`actorId` risk key. Each supplied row must have the current evaluation `policyId`, `statusHistoryComplete: true`, distinct `reviewerId` and `independentReviewerId`, and nonempty, unique `sourceReceipts` IDs. `statusHistory` is a chronological list of contiguous, inclusive `{startDate, endDate, status}` intervals covering the full campaign. Status is `standby`, `active` or `withdrawn`.

`verifiedAtRiskExposure` maps **every current campaign-dependent ontology event type** to a nonnegative integer eligible-day count within the campaign duration. These counts are independently reviewed evidence inputs, not inferred from occurrence counts or a final ballot roster. An invalid, duplicate or unknown risk key fails the build; missing keys remain unverified. All generated risk keys must have valid evidence before `incidenceReady` can pass.

The validator checks structure, dates, review identities, source-frame attestations and reconciliation to accepted occurrences. It cannot itself establish the historical truth of a receipt or a reviewer's independence. Preserve the underlying searches, retrievals, adjudications and status-history evidence for audit. First-known-time evidence is a separate requirement for `asOfReady`.
