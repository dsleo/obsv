# Trajectory review: decisions and limits

> **Historical decision log (7 December 2026).** For the current weekly event-only generator contracts, read [Ontology](event-ontology.html), [Validity](logic-constraints-review.html), and [Sampling & fitting](probabilistic-sampling-review.html). Since this log was recorded, the caller-supplied same-signature ambiguity hook was removed from `event_threads.py`, `slot_policy="redistribute"` was removed so sampling uses Poisson thinning only, and single-fixture uniqueness was scoped campaign-wide on `(event_type, subject_id[, round_id])`. Historical measurements and opinion-pilot results below remain separate experiments.

Reviewed and implemented on **7 December 2026**. Scope: the event ontology, logical constraints, probabilistic sampling, their Python implementation, and the bundled mechanics artifacts. This record explains the decisions so future changes can be assessed against evidence rather than apparent sophistication.

## Governing principle

Use the smallest model that answers the question and survives basic checks. A valid state is not a true description of the world. A posterior conditional on a selected news feed is not uncertainty about all political events. A model-generated response is not a causal voter effect. More simulated paths reduce Monte Carlo error, not those evidence gaps.

Prefer deterministic replay, explicit inputs and simple baselines before adding fitted distributions, classifiers or frameworks. The implementation uses the Python standard library. Sequence review has a caller-supplied ambiguity hook, but no external model is called by the simulation.

## Decision record

| Decision | Change and reason | Verification / remaining boundary |
|---|---|---|
| Stable generation identity | Sampled occurrences now require `occurrence_id` and `generation_key`. `generation_key_for_slot(path_id="…", week_index=…, slot=…)` makes retrying one planned output idempotent; samplers filter keys already accepted. | Tests reoffer the same occurrence and verify it is applied once, while distinct recurrence slots can still be sampled. Callers must reuse the same path, week, and slot on retry. |
| Review planned sequences before commit | Added `review_threaded_sequence` for duplicate keys, invalid state transitions and same-signature overlaps; `apply_threaded_sequence` applies only a clean sequence atomically and returns a review receipt. | Tests cover accepted legal evolution, duplicate generation slots, stale transitions and ambiguous same-week nodes. Similar type/participant signatures are flagged, not automatically merged. |
| Keep ambiguity resolution explicit | A caller may inject a resolver for same-signature overlaps; no LLM is wired into the engine and the resolver cannot override hard rules. | Receipt records whether the overlap was judged duplicate or distinct. Event types still need richer payload fields where current structured data cannot support a reliable judgment. |
| One legal transition registry | Removed overlapping transition tables. `decision_issued` can follow opened or investigation. | Regression test replays opened → investigation → decision → appeal; direct decisions remain permitted. This is a deliberately small scenario vocabulary, not a complete court procedure. |
| Broad labels cannot establish legal stages | Broad legal events only start `unclassified` threads. Other families use `reported` roots and have no registered follow-ups. | Tests reject broad `judicial` advancing to decision and appeals before decisions. |
| Apply the fixed plan before weekly draws | Added `simulate_week_with_planned_events`: it validates and applies this week's planned thread occurrences before campaign-dependent options are built. | A test verifies the weekly option callback receives the updated campaign facts. Sequence timing still comes from evidence or an explicit plan. |
| Scope event-rate parameters by generation process | Rate models and sampled parameter objects carry a scope. The weekly campaign sampler rejects mixed-feed parameters; fitting a campaign-dependent rate requires source-coded occurrences and a declared campaign-dependent type set. | Tests verify planned-sequence rows are excluded, unclassified rows block the fit, and mixed-feed parameters cannot enter weekly campaign sampling. The current 268-row pilot remains descriptive. |
| Explicit instance selection | Weekly campaign sampling requires a callback to select a concrete occurrence from valid instances of the drawn type. | Tests reject a selector injecting an unoffered event. The instance distribution is not fitted. |
| Preserve the roster | Every transition must retain all predeclared candidate IDs; statuses change instead. | Tests reject deleting or silently adding a roster member. Potential entrants must start as standby. Changing the universe requires separate initialization/migration. |
| Remove unjustified eligibility restrictions | A known withdrawn politician can endorse a distinct active target and can face an inquiry. Self-endorsement is rejected in helpers and state validation. | Tests include withdrawn/unknown participants and self-endorsement. The legacy inquiry flag only means “has an open inquiry”; separate cases use threads. |
| Replacement is a scenario input | Standby activation during disqualification requires a nonempty `scenario_basis`, retained on the event. | Tests reject substitution without a basis. This is a documented assumption, not a legal authorization or source-verification mechanism. Phase, authority and effective date still need upstream evidence. |
| Shared conservative occurrence identity | Rate and impact adapters use `occurrence_records.py`. Explicit `occurrenceId` coding can merge reports or split a story into occurrences. Uncoded rows in repeated stories are quarantined. Singleton rows remain explicitly unaudited proxies. | Tests cover merging, splitting, conflicting coding, duplicate source-row IDs and shared exclusions. Exclusions may be selective; singleton identity and event time still need audit. |
| Declare exposure before exclusions | Added `feed-observation-policy.json` with an inclusive September 1–November 30 pilot window. Do not infer it from retained-event extrema. Reject rows outside the window. | Tests retain quiet boundaries and handle partial weeks. The chosen window does not prove collection completeness. |
| Separate occurrence opportunities from editorial slots | Rule-only sampling defaults to `slot_policy="thin"`: unavailable types leave opportunities unused. `"redistribute"` explicitly conditions on available types. | Regression test distinguishes accepted counts. Neither policy is secretly estimated. |
| Check the pooled count baseline | Added seeded posterior predictive dispersion checks with full-week exposure. Partial weeks are displayed and omitted from that equal-exposure statistic. | Results show overdispersion in retained feed proxies. This is a model check, not a hypothesis-test p-value or a fitted replacement model. |
| Diagnose opinion failure openly | Added a no-effect baseline, expected pre-clipping drift, per-scenario bound-correction counts, and `forecastReady: false`. | Tests verify baseline, drift arithmetic and corrections without changing transition results. Effects are not recentered and decay/bounds are not tuned to conceal failure. |
| Reject stale joins | Require snapshot source hashes, occurrence-grouping hashes and current observation-policy hash to agree. Store input content hashes and the selected baseline analysis hash. | Integration tests reject stale source, grouping and policy combinations. Hash consistency does not establish source accuracy. Input records and seeds are still needed to reproduce a run. |
| Bound the numerical prototype | The standard-library Poisson sampler explicitly supports means from 0 to 100/week. Larger/nonfinite inputs fail instead of silently underflowing. | Numerical-range tests. This is an implementation limit, not a political upper bound. A broader range needs an appropriate sampler. |
| Run regression tests routinely | Added thread coverage, `npm run test:trajectories`, and a separate read-only CI test workflow. | Python 3.12+; no third-party packages required. The workflow does not regenerate feeds, call a model or deploy. |

## Current artifact results

The December 2 snapshot contains 300 rows and 284 story groups. The revised policy quarantines 32 uncoded rows from repeated stories, leaving **268 singleton source-row proxies** over the explicitly declared 13 weeks. None has been promoted to an audited occurrence merely because it passed this policy. The revised impact grid contains **247 usable occurrence-proxy impact records**; `occurrencesWithoutImpact` makes the coverage gap visible.

The pooled rate posterior is Gamma(shape 268.5, rate 13), mean **20.65/week**. Full-week counts have a variance-to-mean ratio of **2.06**. In 10,000 posterior predictive datasets, **1.63%** were at least that dispersed (seed 778). Check collection and coding before attributing the difference to campaign dynamics.

The regenerated 500 × 20 mechanics run uses seed 20261206 and averages **412.316 category/vector draws per path**. Every category-average effect increases abstention. Expected additive drift is **5.77 percentage points/week before clipping**. Mean abstention is **27.9% initially**, **27.9% with no effect**, **33.8% with week-only effects**, and **96.2% with permanent effects** at week 20. The permanent case records 156,719 base corrections across the 500 paths. These are failed-realism stress results, not estimates of electoral outcomes. The JSON artifacts are the source of exact values.

Before this review, the proxy collapsed each story to one earliest event, retained 283 groups, and the permanent run reached 97.8% mean abstention. Changing identity policy did not solve the opinion failure. Do not present the revised result as validated merely because it is less extreme.

## Deliberately deferred

- **Negative-binomial counts or phase-specific rates:** compare one simple alternative after auditing coverage and identities. The current short, selected feed does not justify a large hierarchy, self-exciting process, or actor-specific hazards.
- **Hierarchical type mix $\boldsymbol\pi$ (family → type → subtype/actor):** revisit once multi-campaign coded event logs exist so rare subtypes can borrow strength from parent types; keep flat $\boldsymbol\pi$ across the 10 campaign-dependent types until then.
- **Learned independent-sequence frequencies and timing:** need thread-coded historical occurrences. The current feed counts do not distinguish preplanned independent events from campaign-dependent events, so they cannot calibrate the campaign-dependent weekly rate after fixed sequences are added. No root-versus-follow-up probability is part of the current path model.
- **Causal impacts and fitted persistence:** need independently assessed event/control measurements, null checks and campaign-level holdouts. More resampled stories, personas or paths cannot substitute for that evidence.
- **Automatic legal interpretation:** keep authoritative eligibility facts and phase-specific scenarios upstream. [Article 7 of the Constitution](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006527466) includes postponement/restarting provisions for certain death/incapacity cases; it does not establish a universal standby-replacement rule. The code does not adjudicate election law.
- **Automatic LLM event adjudication:** use stable causal keys and deterministic transitions first. The review callback is a last-resort integration point for flagged overlaps, not an automatic model call. Add structured payload fields before asking a model to distinguish events that currently look identical to the ontology.

## Reproduce and inspect

From the repository root, using the existing local snapshot and analyses:

```sh
python3 -m scripts.trajectories.snapshot_event_log
python3 -m scripts.trajectories.obsv_adapter
python3 -m scripts.trajectories.simulate_pilot
npm run demo:events
npm run test:trajectories
```

Regenerate rate and impact reports before the pilot. Changing exposure dates, identity coding or source inputs invalidates cached reports. These commands do not call a model or fetch external data. The fixed pilot window is intentional; a different snapshot may require a reviewed observation policy rather than an automatic expansion.

The three explanation pages and [technical specification](technical-spec.md) describe the implemented contracts and proposed work. Version 2 artifacts use `occurrenceCount`, `sourceRowCount`, and `occurrenceImpactVectors`, replacing misleading story-level field names. Callers must also migrate to explicit exposure arguments, the thread instance selector and week arguments, and a substitution basis where relevant.

## Before any forecast claim

1. Audit occurrence identity, event dates, inclusion rules and exposure; quantify missing impact coverage.
2. Connect one coherent state-aware runner to lineup and opinion changes, with complete run provenance.
3. Check count and impact predictions on historical streams; compare with simpler alternatives and a no-impact/poll-persistence baseline.
4. Evaluate forecasts frozen before outcomes using whole-election holdouts. Disclose the small number of independent campaigns.
5. Demonstrate plausible trajectories without hiding drift through clipping, selected examples or post-hoc tuning. Separate scenario sensitivity from forecast probability.

Reference for the count check: [Stan User’s Guide, posterior predictive checks](https://mc-stan.org/docs/stan-users-guide/posterior-predictive-checks.html). Reference for fixed-state thinning: [Merging and splitting Poisson processes](https://www.probabilitycourse.com/chapter11/11_1_3_merging_and_splitting_poisson_processes.php). Neither reference validates this feed or its opinion impacts.

## Verification completed

- 77 trajectory regression tests passed, including idempotency filtering, duplicate-slot review, ambiguity resolution receipts, and valid/invalid planned legal sequences.
- `npm test` passed: 24 Node tests and 49 Vitest tests.
- The three reports were regenerated locally. Source/grouping/policy hashes, the 21 missing-impact occurrences, weekly count totals and the unchanged no-effect baseline were checked against current inputs.
- All six trajectory HTML documents passed structure and local-link checks. Python sources and trajectory JSON parsed successfully; edited/new source documents passed whitespace checks.

These are correctness and consistency checks. They do not establish causal validity, calibrated forecast uncertainty or complete news coverage. No model calls, feed collection, deployment or forecast publication were performed.
