# Historical calibration: remediation report and current handoff

Subsequent simulation update: the demo now defaults to Gamma/Dirichlet draws held fixed per full path. The point comparisons and audit evidence below remain available. See [posterior-predictive simulation](posterior-predictive-simulation.md).


Updated **9 December 2026**. This report follows the [original audit](historical-calibration-audit-2026-12-09.md). The [generated calibration status](../../data/trajectories/historical/events/benchmark/calibration-status.md) and [run manifest](../../data/trajectories/historical/events/benchmark/france-2017-calibration-run.json) identify the current implementation and numerical results. The original audit/evidence remain a labeled pre-fix record.

## Result

The software defects and conflicting reporting identified in the audit have been repaired. The initial remediation passed all **144 trajectory tests**, including 11 new contract regressions; the later posterior-sampling update passes 151 tests, documented in the linked sampling note. The pipeline rebuilds its 2017 calibration graph without a pre-existing generated profile, uses a common accepted-occurrence selection and state-valid option builder, and checks inputs, code and derived output hashes.

The repairs do **not** make this a historically validated general model. Independent occurrence/source review, a complete count observation frame, legal cohort exposures and held-out campaigns remain missing. Those evidence requirements now have explicit contracts and failure gates rather than being implied by successful replay or annotation-count scores.

## Findings and disposition

| Finding | Implemented repair | Remaining evidence requirement |
| --- | --- | --- |
| F01: invalid/asymmetric options and divergent eligibility audit | Shared `campaign_options` builder; ordered withdrawal pairs; forbidden facts, identity and fixture/state validity filtered; original failing seed regressions | Historical actor roles/opportunities remain retrospective and incomplete |
| F02: requests scored as if they were emitted events | Request/emission partition instrumentation; annotation-baseline scores explicitly scoped; separate actual-sampler diagnostic for old point, fitted point and posterior-predictive paths | A population request intensity cannot be fitted from unknown detection/opportunity exposure |
| F03: excluded rows entering calibration | Shared selection rejects excluded/unreviewed rows, duplicate IDs, unknown actors/types and inconsistent mappings; validated count mode requires independent coding and complete daily panel | Independent labeling is still pending |
| F04: stale/import-time profile dependency | No generated output read at import; profile injection/call-time loading; ordered staged rebuild; counts, replay and consumers share selected IDs | None for the identified software defect |
| F05: unidentified observation and campaign transfer | Separate count, actor and as-of requirements; explicit daily count-panel gate; observation/selection protocol; validation flag remains false | Complete independent observation and campaign-level holdouts cannot be supplied by code changes |
| F06: legal exposure/timing fragility | Same-week/unrecognized stage changes fail explicitly; left truncation, censoring and prior-only hazards exposed; legal path factors derived from actual exposure counts; interval assignments recorded | One legal thread cannot establish population hazards; onset/date adjudication remains pending |
| F07: inconsistent scope/crosswalk | Shared v2 policy; stable source-ID decisions; named science/foreign-link exclusions corrected; phase boundaries classified as excluded rather than missing arrival types | All new triage remains provisional; two interview occurrences still require an ontology decision |
| F08: stale demo test | Replaced exact old seed-story assumptions with deterministic behavior and accounting checks; added controlled mechanics and negative-path regressions | None for the identified test defect |
| F09: stale/conflicting reports | Current generated status and updated evaluation/handoff/README; earlier snapshots clearly marked superseded | Rebuild current status after future inputs/code changes |
| F10: incomplete calibration provenance/CI | Run manifest binds input, policy, fixture, code, settings and all 15 outputs; read-only freshness check; staged publication; CI syntax, tests and freshness checks | Original publisher-response archives and independent evidence remain external requirements |

An additional pre-existing indentation error in `reconcile_france_2017_window.build_gdelt_clusters` was fixed. Rebuilding the cluster file in isolation produced identical bytes to the stored file, confirming the intended grouping behavior without changing canonical event counts.

## Mechanism repairs

[`campaign_options.py`](../../scripts/trajectories/campaign_options.py) now constructs the demo and retrospective audit's options. Actor/target actions are directed. A previous endorsement suppresses a conflicting withdrawal-with-endorsement; supplied primary/debate fixtures are checked against state. Candidate, primary and agreement details remain scenario inputs, with historical opportunities explicitly labeled retrospective.

[`sequential_events.py`](../../scripts/trajectories/sequential_events.py) reports requested/emitted counts, unavailable types, exhausted slots and duplicate options suppressed. Every completed week obeys:

```text
requested = emitted + unavailable_type + exhausted_slots
```

Duplicate suppression is an option-level diagnostic, not another additive request category. Unavailable types are still thinned rather than renormalized into unrelated events. The repaired builder prevents the forbidden options that caused the audit's failures.

[`historical_selection.py`](../../scripts/trajectories/historical_selection.py) supplies one selected set for parameter fitting, counts, eligibility, replay and election-window summaries. A regression excludes Valls's primary-entry occurrence and verifies the campaign count changes from 20 to 19 and the mean from 1.025 to 0.975/week. A clean integration rebuild verifies downstream diagnostics consume that changed profile rather than retaining imported parameters.

## Scoring and parameter interpretation

The accepted development annotations and nominal posterior means remain unchanged: 20 campaign actions, 27 planned arrivals and two legal follow-ups in the bounded 2017 window; nominal means 1.025 and 1.375/week. The planned figure includes one legal-case opening. Neither rate corrects unknown detection; the campaign rate is explicitly an annotation-derived request proxy until opportunity/thinning exposure can be justified.

Total-count CRPS now uses deterministic predictive CDF sums. The prior Poisson reference is compared separately with a point refit and Gamma–Poisson posterior prediction in each held-out week. Campaign posterior CRPSS is approximately **0.2495**; planned posterior CRPSS approximately **0.1989**. This removes Monte Carlo noise from the marginal total-count result. Typed-count and coverage simulation diagnostics remain labeled with their sampling settings. These are within-2017 annotation scores, not held-out campaign scores.

[`historical_emission_diagnostic.py`](../../scripts/trajectories/historical_emission_diagnostic.py) separately exercises the executable campaign sampler. It uses the retrospective 20-actor fixture and supplied primary/debate opportunities, without forcing the historical campaign actions. Each posterior-predictive path draws one rate/type profile and holds it for that path. Context/legal streams are outside this campaign diagnostic.

The 64-path-per-model diagnostic completed with zero failures. Fitted point settings averaged approximately **17.8 emitted campaign events** over 20 weeks, versus the nominal request mean of 20.5. That difference is now visible instead of being hidden by the unconstrained count scorer. The output also records Monte Carlo uncertainty for mean emissions. Its scores against incomplete annotations are explicitly in sample and cannot choose a general-election model.

The separate repaired 200-seed, 20-week fictional campaign stress probe repeats the audit fixture and now completes with **0/200 failed paths**, compared with 23/200 before the repair. Request accounting reconciles exactly. See [post-repair evidence](audit-2026-12-09/remediation-evidence.json) for its result and exact input/code hashes. Its reliability result is a diagnostic of these fixtures, not a population failure probability.

## Observation, scope and legal contracts

The [v2 observation protocol](../../data/trajectories/historical/events/benchmark/observation-protocol-v2.json) specifies daily source receipts, policy identity, two distinct coders, independent acceptance, count agreement and explicit reviewed zeros. Missing/inaccessible days remain unknown. It predeclares campaign-level generalization and a primary proper score; model selection remains disabled until appropriate targets and frozen held-out results exist.

`validated_counts` mode refuses the present unreviewed dataset. Aggregate count evaluation has a distinct readiness assessment, without imposing actor hazard exposure as a prerequisite. Actor/state hazards and as-of claims retain additional requirements. Nothing automatically upgrades same-agent reinspection into independent acceptance.

The [shared v2 counting policy](../../data/trajectories/historical/events/benchmark/counting-policy-presidential-20-week-v2.json) excludes ordinary science/space announcements and foreign cases linked only indirectly to France. It states the selected global Ukraine shock exception explicitly. Versioned [source-ID decisions](../../data/trajectories/historical/events/benchmark/wcep-summary-review-decisions-v2.json) replace brittle row-number maps for 2007/2012/2022 triage.

The 2022 queue now has **68 provisional new candidates**, 13 related updates and six exclusions out of 87 summaries. The five removed candidates were the James Webb launch, an archaeological discovery, two indirect foreign cases, and a COVID case-count record that did not establish wave onset. The earlier total of 73 remains historical audit evidence, not the current scope count. Neither 68 nor 73 is incidence. The 2012 campaign opening/closing milestones are policy exclusions, not evidence that an arrival type is missing.

The two 2022 interview fixtures remain explicit gaps representing one apparent event concept. Resolving their generative role requires adjudication; no false debate mapping or independent acceptance was invented. The 2017 canonical labels remain first-pass annotations under their original frozen v1 counting convention; broader v2 harmonization remains a review task, not a silent factual recode.

The legal fitter rejects unsupported and same-week transitions rather than silently dropping them. It exposes left-truncated threads and unverified censoring assumptions; no-exposure appeal remains a distinct 0.30 assumption. The legal path diagnostic derives transition/stay exponents from actual fitted exposures rather than hardcoded Fillon counts. Interval-date records retain their assigned start date and both possible week bins, including Tahiti's boundary crossing. This improves accounting; it cannot create a representative legal cohort or settle uncertain onset dates.

## Build and verification

Run from the repository root:

```sh
npm run test:trajectories
npm run data:historical-benchmark
npm run data:calibrate-france-2017
npm run data:check-historical-benchmark
npm run data:check-historical-calibration
python3 -m compileall -q scripts/trajectories
python3 docs/trajectories/audit-2026-12-09/reproduce.py --output /tmp/remediation-evidence.json
```

The calibration runner stages all derived files and publishes them after successful construction and cross-artifact checks, with the run manifest written last. It includes daily/weekly counts, profile, shared-builder eligibility, replay, count/transition diagnostics, actual emissions, source reconciliation/window reports and generated status. A failed stage leaves the previous published calibration intact. A missing or corrupt manifest/output makes the freshness check fail.

Tests cover the original crashing seeds, directed options, all offered options in the repeated-endorsement fixture, thinning accounting, missing-profile imports, call-time injection, excluded/unreviewed records, unknown types/IDs, same-week legal rejection, reviewed-zero gates, changed-input clean rebuilding and stale input/output detection. The [current test log](audit-2026-12-09/remediation-test-results.txt) records 144 passes. The previous 133-test failure log is retained separately as audit evidence.

The original inputs and existing unrelated working-tree changes were preserved. Canonical occurrence facts were not rewritten and no new canonical events were promoted. Development policy/protocol and source-summary dispositions changed explicitly; generated benchmark/calibration artifacts were rebuilt. No independent review or historical validation flag was asserted.

## Next evidence work

1. Independently code the 2017/2022 day panels under a frozen source/query frame, retaining receipts and disagreements. Complete v2 scope recoding before comparing campaign intensities.
2. Adjudicate interview fixtures, initial actor roles, date/onset intervals and announcement-versus-update identities. Acquire/archive publisher evidence with durable content receipts where feasible.
3. Build opportunity/risk histories and multiple legal case exposures. Fit request/emission and observation semantics only where those denominators are defensible.
4. Freeze model choices and evaluate campaign-level holdouts. Report calibration and proper scores with campaign-level uncertainty. A retrospective inspected campaign must not be relabeled a blind holdout.

These are data and evaluation milestones. The repaired code now supports and enforces them, but the available annotations cannot establish them on their own.
