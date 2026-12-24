# Historical data completion before further model experiments

Decision recorded 10 December 2026 after the first Option-1 experiment. Companion: [model options](weekly-event-model-options.md).

Execution update: [historical collection and comparison attempt](historical-window-completion-report.md). The source acquisition and review packets have been expanded, but no window yet meets the plan's completeness and independent-review requirements. The new gated multi-window comparison produces no scores; Option 2 remains deferred.

## What the present result establishes

The implementation runs, its predictive distributions and chronological feature construction pass tests, and the particular regression did not improve next-week count scores on the incomplete 2017 annotation series. There were 12 forecast weeks per stream within one campaign. Those weeks are dependent and do not provide evidence equivalent to multiple campaigns.

This does not establish that historical events are memoryless, that the baseline is generally superior, or that a pretrained model would help. Annotation selection can create or obscure temporal dependence. Parameter uncertainty conditional on an incomplete log does not account for missing events or changing discovery practices. Keep the baseline as a provisional operational default, with no new model-selection claim.

**Defer Option 2. First complete the observation panels and compare the baseline, calendar-only model and Option 1 across campaigns.**

## Current inventory

Figures below refer to the fixed 20-week presidential windows, not the broader canonical bundle. Candidate summaries are discovery queues, not verified occurrences or incidence counts.

| Window | Canonical annotations in window | Existing discovery queue | Main outstanding work |
| --- | ---: | --- | --- |
| 2007 election | 0 | 31 WCEP summaries; 24 provisional new-occurrence candidates | Source-frame coverage, campaign actions, article verification and canonical coding |
| 2012 election | 0 | 51 summaries; 43 provisional new-occurrence candidates | Same, with opening/closing milestones adjudicated under the shared policy |
| 2017 election | 49 supported | 47 summaries, partly linked to canonical annotations | Complete discovery/coverage, independent review, date intervals and availability times |
| 2022 election | 15, of which 13 supported and 2 ontology gaps | 87 summaries; 68 provisional new-occurrence candidates and 13 related updates | Recover missing context and campaign events, deduplicate threads, resolve interview mappings |
| 2018 non-election | No fit-eligible panel | 64 summaries; 48 provisional new arrivals and 11 follow-ups | Verify sources, adjudicate occurrences and document continuous coverage |
| 2023 non-election | No fit-eligible panel | 30 summaries; 22 provisional new arrivals and 2 follow-ups | Same |

No window currently has a complete independently validated count panel. The existing readiness artifact reports pending independent occurrence review, incomplete continuous coverage, unresolved ontology/date issues, and unverified first-known times. The 2007/2012 absence of canonical records is missing collection, not a zero-event outcome.

Inventory sources: [election reconciliation](../../data/trajectories/historical/events/benchmark/france-presidential-wcep-reconciliation.json), [non-election triage](../../data/trajectories/historical/events/benchmark/france-non-election-wcep-provisional-ontology-triage.json), and [readiness](../../data/trajectories/historical/events/benchmark/readiness.json).

## Completion criteria

Completion means coverage under an explicitly declared, comparable observation policy; it cannot mean proof that every historical event has been recovered.

1. Freeze the inclusion policy, event identities, treatment of ongoing stories, legal follow-ups, planned fixtures and external events. Use the same semantic criteria across years. Calendar fixtures and legal follow-ups must not also be counted as independent spontaneous arrivals.
2. Audit a declared source frame throughout every day of each window, including quiet dates and boundaries. Use campaign-specific sources as well as broad news summaries. France-keyword filtering alone misses relevant global context. Adding only easy-to-find or dramatic events would leave selection bias unresolved.
3. Verify article evidence, occurrence/onset dates, first-known availability dates, types, actors/targets and links to existing threads. Preserve exclusions, ambiguous intervals, inaccessible sources and unresolved mappings. Distinguish event date from publication/listing date.
4. Require the existing independent review and adjudication contract. A first-pass agent classification must not be relabeled as independent acceptance. Store evidence receipts and actual reviewer identities/statuses.
5. Build daily coverage panels and aggregate to weekly counts. Record reviewed zeros only when the declared source frame has actually been checked. Leave uncovered days unknown. If a target week is incomplete, exclude its count target and any affected history features, or explicitly model missingness; never replace it with a complete zero week.
6. Pass the count-readiness gate for the selected window and resolve the additional availability requirements before calling an evaluation an as-of forecast. Keep incomplete windows in diagnostic reports rather than silently promoting them into fitting data.

Start with 2017 and 2022 to obtain a comparable reviewed development/evaluation pair, then complete 2007 and 2012 for cross-campaign training and sensitivity. The two non-election windows contribute external-event evidence; they do not supply campaign-action exposure. Evaluate them separately or with an explicit regime distinction rather than concatenating all six windows into one stationary sequence.

## Locked rerun protocol

- Keep the existing baseline, calendar-only ablation and Option-1 feature definitions/primary prior fixed during collection. If data quality requires an ontology or target change, document the change and regenerate every affected model's targets consistently.
- Fit on complete earlier campaigns and evaluate on an entire later campaign. Supplement with within-campaign expanding-window forecasts, clearly distinguishing models with prior-campaign training from models updated using the test campaign's preceding weeks.
- Select any hyperparameters using training/development campaigns only. The 2017 series is already development data. Other windows have been inspected for coverage and ontology; describe subsequent tests as retrospective campaign holdouts, not pristine untouched prospective validation.
- Score identical eligible target weeks and use identical information cutoffs and exposure for the competing models. Retain the operational all-prefix baseline comparison, and the matched-target comparison that isolates the regression's conditioning-week cost.
- Report count CRPS, negative log score, zero/positive-count calibration and useful type-level scores. Show results by campaign and event family; do not let an aggregate average hide failures in one year or regime.
- Evaluate longer generated paths and final constrained emissions separately from next-week raw count forecasts. Participant rules, legal threads, scheduling and validity thinning can change the emitted distribution. Report failed paths and discarded request slots explicitly.
- Treat uncertainty at the campaign/window level where possible. Four election campaigns would still be a small dataset; overlapping weekly forecasts and simulation replicates do not create independent historical campaigns.

## When to revisit Option 2

Revisit the frozen pretrained challenger after the reviewed multi-window benchmark is available and the baseline/Option-1 comparison has been rerun. A large gain by Option 1 is not a prerequisite: persistent errors in both small models could also justify a pretrained challenger. Use the same frozen targets, training cutoffs and holdouts, and reserve another untouched evaluation opportunity if earlier holdout results are used to choose or tune Option 2.

This plan does not certify the discovery queues or complete any independent reviews. No canonical events, fitted rates, generated comparison scores or simulator defaults were changed by this planning update.
