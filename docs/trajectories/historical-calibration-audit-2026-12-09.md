# Historical event calibration: implementation and evidence audit

> **Pre-fix audit record.** Implementation repairs and current checks are documented in the [remediation report](historical-calibration-remediation-2026-12-09.md). Remaining independent-review and held-out-validation requirements remain open.


Audit date: **9 December 2026**. Audited the current local working tree, including the user-supplied historical-fitting handoff. Commit at audit time: `0ea3c7b60f1f1432077efffc85e3227cdef04d41`. Much of this prototype is untracked, so the commit does **not** identify the audited implementation; file hashes are in the [machine evidence](audit-2026-12-09/evidence.json).

## Verdict

**The central conclusion of the supplied handoff is correct: this is a provisional fit to selected 2017 annotations, not a historically validated general event generator.** The stored numbers are reproducible and the rate/type mathematics are a reasonable baseline. However, the implementation has concrete defects beyond the acknowledged data limitations: an invalid option can crash campaign simulation, the actor audit uses different options from the demo, excluded annotations still enter calibration, and the calibration runner can consume a stale imported profile.

Retain the ontology, thread structure, two-stream decomposition, canonical/source separation, and explicit coverage warnings. Repair the executable and evidence contracts before expanding statistical sophistication. There is no basis yet for selecting general-purpose rates, claiming historical trail generation, or inferring between-election variation.

This audit changed **only audit documentation and its reproduction/evidence files**. It did not repair the pipeline, change annotations, refit production artifacts in place, or mark any independent review complete. All original benchmark files and annotations were hash-checked as unchanged.

## Audit coverage and limits

- Reviewed event generation, state/identity rules, legal scheduling, historical replay, parameter fitting, count scoring, actor eligibility, daily/weekly counting, window expansion, WCEP reconciliation, readiness gates, tests, CI and relevant handoffs.
- Ran the entire trajectory suite and the benchmark integrity check. Rebuilt 13 relevant artifacts in a temporary directory, including rate/type profiles, counts, replay, eligibility, likelihood diagnostics and election-summary reconciliation.
- Independently recomputed total-count CRPS from Poisson and Gamma–Poisson predictive CDFs. Ran targeted temporary-data probes and a seeded campaign-sampler stress check.
- Reopened the four newly added campaign-source pages and checked their visible support. This was a targeted source check, **not** independent blind coding of the 140 days, a fresh verification of every article, or a completeness audit of all original GDELT archives.
- Did not audit election-outcome forecasting or estimate causal opinion impacts. Event arrival calibration cannot validate either of those downstream tasks. Frontend/build checks were outside this historical-pipeline audit.
- The referenced `RTK.md` was absent from the repository and inspected ancestor directories; no instructions from that file could be applied.

## Check 1 — Canonical data and provenance

The recomputed, supported annotation counts agree with the current artifacts:

| Fixed 140-day window | All annotation rows | Supported rows | Campaign arrivals | Planned arrivals | Legal follow-ups |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2006-12-03–2007-04-21 | 0 | 0 | — | — | — |
| 2011-12-04–2012-04-21 | 0 | 0 | — | — | — |
| 2016-12-04–2017-04-22 | 49 | 49 | 20 | 27 | 2 |
| 2021-11-21–2022-04-09 | 15 | 13 | 12 | 1 | 0 |

The broader benchmark has **78** annotations: 59 for 2017 and 19 for 2022, including dates outside these bounded windows. Of those, 76 have supported mappings and 74 compile to exact-date replay inputs. The remaining two supported rows are interval-dated. These denominators must not be mixed with the 49-row calibration window.

All 78 annotations await independent acceptance; all 78 lack verified first-known timestamps. The benchmark reports 485 incomplete target days and 33 unverified risk rows. In the 2017 calibration window, 37 days have accepted annotations and 103 do not. None of the latter is a verified zero.

The 2022 discrepancy is a valid coverage warning: its one supported planned arrival cannot establish a context rate, while the WCEP queue has 73 provisional candidate summaries. The 73 are neither 73 verified atomic events nor a complete source frame. Their dates, eligibility, duplication and scope remain unresolved. No exact source-ID overlap with the France-filtered queue is not proof of no semantic overlap. The supplemental global Ukraine link confirms a retrieval blind spot, not a measured retrieval recall.

The four new campaign records have visible source support:

| Annotation | Audit result |
| --- | --- |
| De Rugy → Macron, 22 February 2017 | The article explicitly reports support announced that day. [Le Monde](https://www.lemonde.fr/election-presidentielle-2017/article/2017/02/22/francois-de-rugy-se-rallie-a-emmanuel-macron-au-nom-de-la-coherence_5083520_4854003.html) |
| Missika → Macron, 27 February 2017 | The dated article reports his support, referring to remarks in another publication. This corroborates support but warrants checking the original announcement date. [Le Parisien](https://www.leparisien.fr/paris-75/paris-75005/paris-jean-louis-missika-adjoint-d-anne-hidalgo-rejoint-emmanuel-macron-27-02-2017-6717246.php) |
| Hue → Macron, 10 March 2017 | The dated first-person endorsement supports the annotation. [Le Monde](https://www.lemonde.fr/idees/article/2017/03/10/robert-hue-pourquoi-je-soutiens-emmanuel-macron_5092418_3232.html) |
| Asselineau press conference, 10 March 2017 | The party page distinguishes event day from its 30 March publication. Independent contemporaneous reporting corroborates the conference and signature milestone. Neither alone establishes the appropriate pre-window simulator status. [UPR](https://upr.fr/medias/conference-de-presse-de-francois-asselineau-10-mars-2017/), [Public Sénat](https://www.publicsenat.fr/actualites/politique/francois-asselineau-le-candidat-du-frexit-n-est-pas-un-fanfaron-56916) |

The stored publisher-verification layer contains 36 records with excerpts/inspection claims and two recorded inaccessible-page attempts. It lacks frozen article-response hashes. It is an evidence trail, not independent factual certification or exact publisher-content reproducibility.

## Check 2 — Mechanisms and executable behavior

The separated mechanisms are useful: campaign actions change state, planned/context occurrences enter separately, legal stages follow existing threads, and identity checks distinguish repeated reports from separate occurrences. Sequential sampling deliberately drops requests whose type has no available option. That behavior is tested and should not be casually replaced by renormalizing over available types.

The rebuilt oracle replay accepts **49/49** supplied events. The separate retrospective actor audit accepts **20/20** supplied campaign events. Those results are correct for their fixtures. They establish representability under supplied states, dates and details; they do not establish that the actual option builder offers every historical instance or that a blind sampler generates a realistic trail.

### F01 — P1: Demo option generation can crash and has directional bias

Location: [`event_demo.py:125`](../../scripts/trajectories/event_demo.py#L125), [`ontology.py:345`](../../scripts/trajectories/ontology.py#L345), [`sequential_events.py:78`](../../scripts/trajectories/sequential_events.py#L78).

`_valid_events` offers `withdrawal_with_endorsement` even when the actor already endorsed that target. The ontology forbids that repeated endorsement. The sampler trusts its option callback and raises `InvalidEvent` when it selects the option. A minimal state with active Ada/Benoît and `endorsed:ada:benoit` reproduces the failure directly.

The same builder uses `combinations(active, 2)` for a directed action. It offers Ada withdrawing for Benoît but omits Benoît withdrawing for Ada. The historical actor audit instead enumerates both directions and filters existing endorsements. Thus its 20/20 result does not verify the demo's actual option support.

The saved stress probe ran 200 fixed seeds, 20 weeks each, with the three fictional demo actors and current campaign posterior means. **23 paths failed** on forbidden repeated endorsements. This is a reproducible diagnostic fixture, not an estimated historical failure probability. It excludes the exogenous stream and must not be presented as a full-system reliability estimate.

**Improvement:** share a production option builder between simulation and eligibility evaluation; enumerate directed pairs; exclude forbidden options; check every offered option against the ontology in meaningful contract tests. Keep dated retrospective opportunities explicitly separate from the fictional demo and any as-of opportunity input.

### F02 — P1: Count scores evaluate requests, not emitted campaign events

Location: [`historical_count_fit.py:115`](../../scripts/trajectories/historical_count_fit.py#L115), [`sequential_events.py:33`](../../scripts/trajectories/sequential_events.py#L33), [`historical_parameter_fit.py:187`](../../scripts/trajectories/historical_parameter_fit.py#L187).

The fitter treats observed occurrences as Poisson arrivals. The count evaluator draws a count and types without running state/options or applying events. The campaign generator can discard requests when a type is unavailable or its concrete occurrence has already occurred. Fitting the request rate directly to accepted occurrences therefore does not calibrate the emitted-event rate, even with complete historical annotation.

For fixed state and availability indicators `a_k`, the initial emitted intensity would be `lambda_request * sum_k(p_k * a_k)`. Real paths change availability after accepted events. The saved stress fixture emitted 2,510 events from 3,811 requests in successfully completed weeks; these totals exclude failed weeks and are illustrative only.

**Improvement:** explicitly choose the estimand. Keep request intensity and emitted intensity distinct. Instrument requests, unavailable types, duplicate suppression, emitted events and resulting state. Fit with verified opportunity exposure or evaluate the complete executable simulator against emitted-event targets. Do not inflate rates mechanically from this fictional rejection ratio.

### F03 — P1: Excluded annotations still enter the provisional fit

Location: [`historical_parameter_fit.py:189`](../../scripts/trajectories/historical_parameter_fit.py#L189), [`build_france_2017_daily_counts.py:39`](../../scripts/trajectories/build_france_2017_daily_counts.py#L39), [`expand_historical_windows.py:114`](../../scripts/trajectories/expand_historical_windows.py#L114).

These selectors check campaign/date and supported mapping, but do not exclude records with `review.status="excluded"`. A temporary-data probe changed Valls's primary-entry record to excluded while preserving its mapping: campaign count stayed **20**, rather than becoming **19**. This does not show contamination in the present 49 rows; it demonstrates that future adjudication decisions would not reliably propagate.

The provisional fit also bypasses the stricter `load_training_occurrences` readiness gate. That is defensible for an explicitly labeled annotation diagnostic, but the development and validated fitting paths need enforceable distinctions.

**Improvement:** centralize selection and validation. Development mode may accept `agent_checked`/`independently_accepted` rows with explicit incomplete-target semantics. Validated mode must require its target-specific review/coverage gates. Both must exclude excluded/unreviewed records and reject unknown types or inconsistent mappings. Recompute count tables from the same selected IDs.

### F04 — P1: Calibration runner has an import-time dependency on its own output

Location: [`calibrate_france_2017.py:6`](../../scripts/trajectories/calibrate_france_2017.py#L6), [`event_demo.py:24`](../../scripts/trajectories/event_demo.py#L24).

The runner imports actor/path modules before fitting. Those import `event_demo`, which reads the saved profile into module globals immediately. A missing profile prevents the runner from importing, before it can create that profile. If annotations change, newly written parameters can coexist with the old already-imported demo parameters and type-support constants.

The isolated sensitivity probe writes a newly fitted campaign rate of **1.075** after adding a synthetic temporary row, while the already-imported demo continues to use **1.025**. Current saved files do not exhibit this mismatch because their inputs already agree. The runner also does not rebuild the weekly count table or rule replay, so its completion status is not a full dependency rebuild.

**Improvement:** load profiles at call time or inject the returned profile into downstream functions. Build canonical selection → counts → profile → eligibility/replay → diagnostics in explicit order; verify identical input fingerprints. Test missing-output bootstrap and changed-input runs in fresh subprocesses.

## Check 3 — Statistical fitting and scores

The current 2017 posterior means are correctly calculated as `(n + 0.5)/20`: **1.025** campaign requests/week and **1.375** planned arrivals/week. The planned figure includes 26 generic context occurrences plus one legal-case opening; the two later legal stages are excluded. This stream is broader than a context-only count.

The campaign type prior is Dirichlet concentration **10 per type** across 12 types; the planned prior is **2 per type** across six types. For campaign types this is 120 prior pseudo-counts versus 20 observed labels. It is strong shrinkage toward uniform, appropriately described as provisional. The full-window categorical concentration and its reported label scores use the same sample. The weekly outer refits correctly reselect concentration using training weeks only; there is no corresponding held-out campaign evaluation.

All 13 regenerated files matched their saved bytes. Independent CDF summation supports the reported **direction** of count-score improvement:

| Stream | Saved Monte Carlo old CRPS | Saved refit CRPS | Saved CRPSS | Independent old CRPS | Independent refit CRPS | Independent CRPSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Campaign | 0.887870 | 0.672696 | 0.242348 | 0.896149 | 0.672588 | 0.249468 |
| Planned arrivals | 0.643231 | 0.510920 | 0.205698 | 0.638523 | 0.511550 | 0.198854 |

The independent calculation uses the same annotation target and model: fixed old Poisson versus a Gamma–Poisson one-week predictive distribution fitted to the other 19 weeks. The CDF sum extends to count 299, well beyond material tail mass here. The saved scores use finite Monte Carlo samples; small numerical differences do not reverse the result. Prefer deterministic marginal scores where available, and quantify simulation error for simulator-based scores.

### F05 — P1 scientific blocker: Observation and generalization are unidentified

The canonical series was purposefully selected for milestones and semantic edge cases. Empty cells are unknown. Annotating them as zero for scoring favors models that reproduce collection effort rather than necessarily reproducing history. Posterior intervals quantify conditional sampling uncertainty and omit missing-event/review uncertainty. Even “lower bound” assumes the current annotations are factual, qualifying and deduplicated; pending adjudication could remove some rows.

A simple observation illustration is `Y_week,type ~ Poisson(q_week,type * E_week,type * lambda_type)`, with detection `q` and opportunity exposure `E`. The current series does not separately identify historical intensity, eligibility, and discovery probability. Gamma/Dirichlet conjugacy does not fix that. Nor does recoding unannotated cells as censored establish an identified observation model without a credible observation mechanism or external coverage information.

Leave-one-week-out is a useful within-2017 diagnostic, but it uses both earlier and later weeks; it is not a rolling forecast and does not test transfer to another election. The 57.4%/56.3% count-tail figures are point-parameter raw-count diagnostics. A positive-minimum coverage statistic rewards arbitrarily excessive rates and is not sufficient as a model-selection score. The deployed fictional demo uses posterior means, whereas weekly refit scoring integrates parameter uncertainty; these are different predictive specifications.

**Improvement:** define a finite observable target/source protocol; independently code coverage and occurrences; freeze model choices; then hold out campaigns. Compare old point settings, fitted point settings and posterior-predictive simulation explicitly. Do not choose a larger rate from a one-sided coverage score.

### F06 — P2: Legal transition estimates and timing conventions remain fragile

Location: [`historical_parameter_fit.py:120`](../../scripts/trajectories/historical_parameter_fit.py#L120), [`scheduled_sequences.py`](../../scripts/trajectories/scheduled_sequences.py).

The one Fillon thread supplies the stated 4 opened-stage trials, 3 investigation-stage trials and 5 charged-stage stays. The exploratory arithmetic is internally consistent with the weekly scheduler. It is not a representative legal cohort. The fitter silently skips zero-week or unrecognized transitions, which could conceal new same-week or missing-stage records as the corpus grows. Appeal remains a 0.30 assumption with no exposure.

Two context records are interval-dated. Tahiti's 21–22 January interval crosses week bins 6 and 7. Start-day assignment is an explicit counting convention, not a recovered exact timing probability. The replay's fallback comment that interval records fit within one week is inaccurate for Tahiti, although the start-day policy still makes its replay assignment deterministic.

**Improvement:** report skipped/censored/left-truncated legal exposures explicitly; distinguish event duration from uncertain onset intervals; require a timing convention or sensitivity analysis; preserve legal assumptions separately from estimates; propagate posterior uncertainty where forecasting uses a posterior-predictive specification. Keep the one-thread profile exploratory.

## Check 4 — Ontology, scope and cross-election consistency

The two 2022 gap records are both France 2 multi-candidate interview fixtures. They are **two occurrences of one apparent missing event concept**, not evidence for two distinct new types. Retaining them as gaps is preferable to falsely labeling them debates. A reviewed interview/appearance type, or a broader broadcast-fixture abstraction, should be considered only after defining how it affects opportunity, state and evaluation.

### F07 — P2: Provisional crosswalks do not yet apply one consistent scope

Location: [`reconcile_election_wcep.py:27`](../../scripts/trajectories/reconcile_election_wcep.py#L27), [counting policy](../../data/trajectories/historical/events/benchmark/counting-policy-france-2017-20-week.json).

Examples in the saved queues:

- 2007 space launches are excluded as outside scope, but the 2021 James Webb launch is included provisionally as `context:social`.
- The 2022 queue includes an archaeological tooth discovery as `context:social`, although the 2017 inclusion policy does not cover ordinary science announcements.
- A Benin court decision is suggested as a French context occurrence because the summary mentions a judge fleeing to France. Its direct French state/campaign link needs adjudication under the stated foreign-event policy.
- The 2017 policy excludes phase boundaries, but 2012 formal opening/closing summaries are called possible ontology gaps. Exclusion by target definition and inability to encode an included target are different questions.
- The 2022 canonical Ukraine invasion is deliberately global context, while the written 2017 outside-France rule requires a direct French state/campaign link. Define a shared exception or target rule before comparing rates.

These examples do not invalidate a discovery queue: every new row remains fit-ineligible. They do mean that “one common crosswalk” is not yet a harmonized counting policy and that 3.65/week is not a corrected context estimate. The hardcoded row-index maps are guarded by a source hash, which is good; stable source-ID keyed, versioned decisions would be easier to maintain.

**Improvement:** adjudicate inclusion before ontology. Version a common policy for all four windows, specify science/health, international shocks, calendar milestones and repeated announcements, and recode queues without silently promoting them. Use external codebooks as a checklist/crosswalk, not as evidence that every category belongs in this simulator.

## Check 5 — Tests, reproducibility and reporting

### F08 — P2: The trajectory test suite currently fails

`npm run test:trajectories`: **133 tests, 132 pass, 1 failure**, on Python 3.14.2. The focused documentation/demo module independently reproduces exit code 1. See the [full log](audit-2026-12-09/test-results.txt).

[`test_event_guide_examples.py:51`](../../tests/trajectories/test_event_guide_examples.py#L51) expects Benoît withdrawn and a particular old four-week sequence. Current calibrated settings leave him active for that seed. This is a stale exact-demo expectation, distinct from F01's separately demonstrated runtime defect. The configured trajectory CI job runs this suite and would encounter the same expectation mismatch; its configured runtime is Python 3.12, which was not available/tested here.

**Improvement:** separate explicit deterministic mechanics fixtures from a calibrated stochastic demo. Preserve meaningful state, identity and legal-flow assertions using controlled events/parameters. Add regressions for F01/F03/F04 rather than merely replacing the expected seed trace with today's output.

### F09 — P2: Reports conflict about the current evidence and calibration

[`historical-pipeline-evaluation.md`](historical-pipeline-evaluation.md) still gives 74 total annotations, 45 in the bounded trail, no fitted model and effectless primary results. Current data have 78 total, 49 bounded, fitted development profiles, and primary-result outcome/nominee facts. [`historical-2017-20-week-evaluation.md`](historical-2017-20-week-evaluation.md), the [implementation overview](implementation-and-historical-learning.md) and [data README](../../data/trajectories/historical/events/README.md) also contain superseded numbers or fit descriptions.

The newer [parameter handoff](france-2017-parameter-calibration-handoff.md#evaluation-against-the-prior-settings) gives CRPSS 0.242/0.206 but interprets them as 24.5%/19.9%; its own saved Monte Carlo values imply 24.2%/20.6%. The independent deterministic values are a separate result and must be labeled as such.

**Improvement:** date and mark old reports superseded, link one current status page, and generate numerical tables from versioned artifacts. Keep broad-window and 20-week denominators explicit. Do not use a historical report filename as evidence that its contents are current.

### F10 — P2: Integrity protection does not cover the whole calibration dependency graph

`data:check-historical-benchmark` passes and correctly refuses incidence/as-of readiness. Its checks protect the benchmark bundle, not all newer calibration artifacts and code dependencies. The fitted profile and count diagnostic have schema versions but no complete input/code/policy fingerprints; the daily manifest hashes output CSVs without freezing all upstream inputs. CI does not independently rebuild/check the fitted profile, count fit, eligibility and replay together.

Raw source caches are local and ignored by Git. The events tree was about 4.9 GB, including about 4.3 GB of raw caches. Source metadata and extracted outputs permit this audit, but exact acquisition replay on a fresh machine needs the pinned raw responses or a durable content-addressed archive. Large local data directories are not themselves a portable historical benchmark.

**Improvement:** one versioned run manifest should bind canonical IDs/hash, review/policy version, source snapshot, actor/opportunity fixture, builder code, fitted profile, seeds/scoring version and derived outputs. Add a read-only freshness check for calibration artifacts and a small CI-safe fixture; archive raw evidence with receipts separately. Maintain separate count-readiness and actor/as-of readiness gates so aggregate count evaluation does not unnecessarily depend on a complete actor hazard registry.

## Prioritized path forward

| Order | Work | Evidence required to finish |
| --- | --- | --- |
| 1 | Fix invalid/directional options, excluded-row handling, profile import/build ordering and stale test | Regression tests reproduce failures before fixes and pass afterward; full suite green; clean bootstrap and changed-input run agree |
| 2 | Freeze target policy and observation frame; harmonize international/science/calendar rules | Versioned policy, source-ID dispositions, inclusion examples and daily source-access/search receipts |
| 3 | Independently reconstruct 2017 and 2022; then 2007/2012 | Blind coding, preserved disagreements, adjudicated identities/dates/types, coverage-qualified zeros or unknowns |
| 4 | Align estimation with emitted-event/opportunity semantics | Request/emission instrumentation, dated exposure, agreed observation likelihood, validated-profile gates |
| 5 | Select models on frozen held-out campaigns | Predeclared primary proper score; campaign-level comparison, intervals/calibration, chronology/as-of checks where claimed |

A sensible initial selection target is weekly emitted total-count CRPS on a defensible observable frame. Add type log/Brier scores, typed-vector energy scores and conditional actor/transition scores when their targets and exposures are available. Compare Poisson against overdispersed/phase-varying candidates only after coverage harmonization. Four election windows still provide limited evidence for a complex hierarchical model; report that uncertainty.

## Reproduction and deliverables

From the repository root:

```sh
npm run test:trajectories
npm run data:check-historical-benchmark
python3 docs/trajectories/audit-2026-12-09/reproduce.py --output /tmp/historical-audit-evidence.json
```

The reproduction script redirects generated artifacts to a temporary directory, performs targeted probes there, and verifies original benchmark/annotation hashes are unchanged. It does not repair defects or retrieve new historical sources. Expected audit-state results include the documented test failure and intentionally demonstrated negative probes; the evidence script itself exits successfully when those checks complete.

- [Complete continuation handoff](historical-calibration-audit-handoff.md)
- [Machine evidence, hashes and probe results](audit-2026-12-09/evidence.json)
- [Reproduction script](audit-2026-12-09/reproduce.py)
- [Trajectory test log](audit-2026-12-09/test-results.txt)

**Permitted current claim:** “The implementation reproduces selected 2017 annotations in oracle replay, and a provisional annotation-count model improves within-window count scores over earlier rough settings. The executable sampler and build/review contracts need repair; observation coverage and held-out campaigns are still insufficient for historical validation.”
