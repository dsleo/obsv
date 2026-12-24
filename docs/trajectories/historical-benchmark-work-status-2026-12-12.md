# Historical benchmark: work completed and remaining

For a current assessment of review work, input dependencies, and prospective polling requirements, see [Scientific validation readiness](scientific-validation-readiness-2026-12-15.md). The GDELT reconstruction documented there does not change benchmark readiness.

**Historical benchmark status refreshed on 13 December 2026 (document originally created 12 December):** the historical benchmark software builds, validates and enforces its evidence gates. It does **not** yet have the independently accepted historical observations needed to score real-world event incidence. “Blocked” is an intentional readiness result, not a failing test, stalled process or newly discovered runtime defect. The separately defined WCEP listing comparison runs, but it predicts archived summary listings rather than all historical events.

**Scope:** this historical benchmark evaluates the **event-generation side**. It does not evaluate the branch's impact assumptions, vote-transfer matrices or resulting opinion shares. The [opinion-engine plan](opinion-engine-implementation-plan.md) defines a conditional scenario simulator, not a forecast product; its software release is not gated on completing this historical incidence benchmark.

This status summarizes the current work in the [historical window completion report](historical-window-completion-report.md), which contains the broader source inventory, review examples, protocol notes, and experimental results.

## What “blocked” means

| Check or task | Current result | Meaning |
| --- | --- | --- |
| Benchmark integrity, completion manifest and calibration freshness checks | Pass | Saved code, input and output hashes reconcile. This does not certify historical truth. |
| `--require-incidence-ready` | Exit code 2, by design | The backend refuses to fit or report a real-world incidence score from incomplete evidence. |
| [Multiwindow incidence comparison](../../data/trajectories/historical/events/completion/option1-multiwindow-comparison.json) | `blocked_no_coverage_qualified_campaign_comparison`; no scores | None of the six inspected windows has a complete, independently reviewed count target. |
| [WCEP-only comparison](../../data/trajectories/historical/events/completion/wcep-only-option1-comparison.json) | Completed | A separate, narrower target: weekly counts of WCEP France-candidate summary records. |

The earlier implementation gap in the canonical builder is fixed: it now reads separately reviewed daily counts and verified actor/type exposure, validates them, includes them in the generated ledgers and hashes the optional inputs. A synthetic [positive-path test](../../tests/trajectories/test_historical_benchmark.py) proves complete inputs can open `countReady` and `incidenceReady`. The test is software verification, **not** accepted historical evidence. Neither reviewed input file exists in the live data bundle. See the [review input contract](historical-reviewed-inputs.md).

## Work completed

- Built and reconciled a daily observation panel for both target campaigns: **485 days** total (249 in 2017 and 236 in 2022). Unknown counts remain `null`; missing evidence has not been converted to zero. The [reconciled panel](../../data/trajectories/historical/events/completion/daily-observation-panel-reconciled.jsonl) joins days to available acquisition and discovery references.
- Prepared independent coding sheets for the **280 days** in the 20-week pre-first-round evaluation subset. These are review templates, not accepted observations.
- Prepared **78 canonical occurrence annotations** (59 from 2017, 19 from 2022), all with supported ontology mappings and exact-date replay input shapes. On 12 December 2026, the project owner accepted these prepared annotations as the working historical dataset; the source file records that owner acceptance. This is not independent review: all 78 still lack an independent reviewer decision. The two former 2022 mapping gaps and two date intervals are resolved.
- Reconciled the available source-access evidence against the panel. Cached publisher articles are associated with 21 distinct 2017 target days and 34 distinct 2022 target days. There is still no day with complete proof for the frozen source frame. WCEP archive containers and GDELT archives are recorded with their narrower scopes; neither establishes complete coverage or a zero count.
- Completed source-only blind-review packet coverage and cross-pass reconciliation for 2017 and 2022. The 2017 passes share 130 source IDs: 32 broad labels agree and 98 differ. The 2022 primary passes share 26 source IDs: 19 broad labels agree and 7 differ. No shared item is yet accepted as a fully reconciled occurrence. Additional packet rows are covered by separate proposal ledgers, not treated as independent agreement.
- Added deterministic reconciliation tooling for daily panel evidence and blind-review passes. These tools preserve source provenance and do not promote proposals, fill unknown counts, or alter canonical annotations.
- Kept a separate WCEP-only comparison runnable with a source-defined target and explicit scope. Its result is not evidence that the event-incidence benchmark is complete or that the event model predicts all real-world events.
- Ran the available verification: **210 Python trajectory tests passed**; benchmark integrity, completion-manifest, calibration freshness and Python compilation checks passed. The JavaScript suite passed (24 Node tests and 49 Vitest tests), and the production build succeeded. These checks validate implementation and joins, not source-frame completeness or historical truth.

## Current readiness

| Gate | Current value | Evidence still needed |
| --- | --- | --- |
| `countReady` | `false` | The project owner has accepted the 78 prepared canonical occurrences as working annotations, but they still need independent adjudication for benchmark use; the daily source-frame count panel also remains incomplete. All 485 target days are currently incomplete. |
| `incidenceReady` | `false` | Count evidence above, plus verified actor/type exposure for 33 generated risk rows. |
| `asOfReady` | `false` | Incidence evidence above, plus supported first-known times for 78 occurrences. |

The current aggregate-count task does not need actor risk histories; the canonical incidence/actor-dependent training gate does. The full-campaign canonical target is 485 days, while the separate multiwindow comparison scores narrower 20-week windows. Neither target can presently be scored as real-world event incidence.

## What remains before predictive evaluation

1. **Independently adjudicate the canonical occurrences for benchmark use.** The owner accepted all **78** as working annotations on 12 December, but none has independent acceptance. Resolve the 2017/2022 blind-pass disagreements at occurrence level, including date, event identity, actor, type, and atomicity. Preserve reviewer identity and decision provenance.
2. **Complete the frozen source-frame search for every target day.** The current panel has **485 incomplete days** and **zero complete source-frame days**. Establish which outlets, archive/domain aliases, date ranges, search routes, and stopping rules apply; retain actual search and retrieval receipts. A source hit or an archived page container alone does not establish a complete search.
3. **Complete and independently code daily counts.** Populate reviewed counts only when the agreed source-frame and event rules support them. Keep unobserved, inaccessible, and verified-zero days distinct. Reconcile the accepted daily panel to accepted canonical occurrences.
4. **Resolve exposure and availability evidence.** There are **33 unverified actor/type risk rows** and **78 unverified first-known times**. The previously reported occurrence-date intervals and two 2022 ontology mappings are resolved in the current builder output. First-known-time evidence is required for as-of evaluation; it must not be inferred from publication dates without support.
5. **Rebuild readiness evidence and run the frozen evaluation.** After the evidence and reviews are accepted, regenerate readiness outputs and confirm the incidence (and, if intended, as-of) gates pass before computing predictive scores. Keep the WCEP listing experiment labeled separately.

The machine-readable 9 December audit snapshot is in [evidence.json](audit-2026-12-09/evidence.json). Its ontology/date blockers have since cleared. The [live readiness output](../../data/trajectories/historical/events/benchmark/readiness.json) remains false because independent review, observation coverage, exposure and first-known-time evidence are incomplete. The builder now accepts separately reviewed daily and risk inputs under the [review input contract](historical-reviewed-inputs.md); no such accepted files are present yet.

## Runnable experiments and branch-wide status

The WCEP-only experiment uses **216** election-window summary records. Mean CRPS over the 2012, 2017 and 2022 held-out listing windows is **1.4456** for the baseline, **1.4926** for Option 1 and **1.4948** for calendar-only (lower is better). Option 1 beats the baseline only in the 2017 development window. This supports a provisional WCEP-listing baseline choice, not a model-selection claim for real events. The [experiment conclusion](wcep-only-experiment-conclusion.md) has per-window results.

Elsewhere on this branch, the typed campaign generator, conditional opinion reducer, supplied/generated path adapter and deterministic run replay are implemented. The [scenario plan](opinion-engine-implementation-plan.md) describes their scope. The 2017 calibration remains a **development annotation calibration**, not a historically validated incidence fit. The [impact library](../../data/trajectories/impact-library/README.md) contains **112 executable assumption-only matrix cases** across 28 ontology types, but is no longer the ordinary-event runtime impact source. The separate exploratory `obsv` grid has **247 global paired contrasts across 13 raw categories**; none is empirical voter evidence and it does not yet provide canonical event × intensity effects. A separate fictional `/scenarios` page exists; backend predictive readiness does not depend on it.

Backend update on 13 December: generated and supplied path events now carry an impact intensity (`zero`, `ordinary`, `high`, `extreme`) and a recorded basis. A scenario override or validated response overlay supplies the value; otherwise the adapter uses `ordinary` with basis `default_ordinary`. This is a declared lookup input, not an estimated probability distribution. Ordinary impact lookup now resolves exact ontology `eventType × intensity`, then a family × intensity cell only if that parent cell was explicitly precomputed. Lexical title/actor matching and category-only selection have been removed. Exact identity and reviewed overrides remain for legacy source-event replay. Candidate withdrawal continues to use its separate structural transfer mechanism. The paired precompute builder produces aggregate event-versus-control deltas and uncertainty without requiring a transfer matrix. It records missing design rows explicitly and gates runtime readiness on real response coverage. Run schema v4 stores path intensity, match scope, selected vector or missing reason, artifact provenance, baseline and structural inputs for deterministic replay. **The code path is implemented, but no paired response batch or `precomputed-impact-v2.json` exists yet:** the 112 ontology/intensity manifest rows are still illustrative assumptions, so ordinary generated events currently remain `impact_unavailable`. The legacy CLI baseline remains synthetic, not a poll.

The [opinion-impact evaluation report](../../data/trajectories/opinion-impact-evaluation-readiness.json) currently finds **zero eligible poll pairs**. The report checks the incoming panel as well as the 2017/2022 archives. As of 13 December, it finds 65 incoming polls, 24 exact 12-candidate lineup matches and 36 non-overlapping same-pollster pairs within 45 days. Some polls now occur after the catalog's 2 December cutoff, but no exact-roster same-pollster pair has both baseline and follow-up fieldwork after that cutoff. The poll shares are also valid-vote percentages with omitted vote mass, so they cannot establish the catalog's registered-voter denominator. The evaluation runner keeps the score blocked rather than inferring denominator mass or treating later-generated impact inputs as forecasts. The historical event-incidence readiness result remains separately false: 78 independent reviews are pending, 485 panel days are incomplete, 33 actor/type exposure rows are unverified, and 78 first-known times are unsupported.


### Backend opinion-impact update (13 December 2026)

| Part | Implemented now | Still outstanding |
| --- | --- | --- |
| Path event intensity | Every newly adapted event serializes `impactIntensity` and `impactIntensityBasis`; explicit override → validated overlay → documented `ordinary` default | A fitted or empirical distribution over intensities. None is claimed or invented. |
| Automatic impact lookup | Exact ontology type × intensity; explicit family × intensity fallback only if a parent cell was separately precomputed. No text-similarity/category guessing. | Compatible populated response cells in the v2 artifact. |
| Ordinary impact data shape | Paired event/control population aggregate deltas, complete fixed choice universe, bootstrap uncertainty and provenance. Missing cells are explicit. A prior-choice matrix is optional and not required for ordinary effects. | Generate and freeze paired outputs for required types/intensities using the configured response engine; review coverage and artifact provenance. |
| Candidate withdrawals | Separate structural transfer rows, kept independent of ordinary impact vectors. | Better withdrawal routing evidence is needed only if replacing the explicitly labeled scenario default. |
| Evaluation code | Poll-pair evaluator now accepts hierarchical precomputed impacts as well as compatible legacy exact cases. | Evaluation remains blocked: current polls lack an eligible exact-roster, same-pollster pair with cutoff-compatible registered-voter shares. |

This means the hierarchy/intensity matching implementation is no longer waiting on manual source-title mappings. It still cannot apply a synthetic ordinary impact until paired response outputs exist. Do not treat the 112 illustrative inventory matrices as those outputs. The historical event-incidence benchmark above is a separate project and remains blocked for its own data/review reasons.

### Evaluation of the combined event and opinion pipeline

| Layer | What is checked now | What is not established |
| --- | --- | --- |
| Event generation | Ontology/state validity, ordering, deterministic replay, provisional calibration diagnostics; the real-world incidence gate remains closed | Predictive event-count accuracy on independently covered campaigns |
| Opinion transitions | Registered-voter baseline validation, explicitly matched occurrence-level `obsv` deltas, withdrawal-only transfer rows, same-path zero-impact comparison and schema-v4 replay | Whether exploratory model-generated occurrence cases match actual voter response or causal event effects |
| Ordinary impact lookup | Generated path events carry intensity; runtime resolves exact ontology type × intensity, with explicit family × intensity fallback; aggregate paired-delta builder and coverage gates implemented; 247-row legacy catalog retained for exact/reviewed replay | Populated paired response cells (none exist yet), empirical voter transitions, causal impact estimates, real intensity probabilities, or eligible poll-pair score |
| Combined generated path and opinion shares | Replayable conditional scenario with explicit per-event case matches; missing matches remain visible | A scored real poll-pair evaluation, election-outcome forecast or validated joint end-to-end prediction |

The **combined-pipeline scoring runner is implemented** in `scripts/trajectories/evaluate_opinion_impacts.py`. It requires a defensible baseline, held-out poll pair, known event dates between fieldwork windows, exact roster/denominator agreement, a replayable selected/zero-impact scenario, and impacts available by the baseline cutoff. It can validate and score a prepared case file; it does not yet automatically construct replayable scenarios from raw poll rows. Current archive and incoming data yield zero eligible pairs. A prospective score needs later opinion measurements with a declared basis and compatible universe, plus impact inputs frozen before baseline fieldwork. Prior-choice transfer evidence is needed only for structural withdrawals; ordinary events use aggregate event-impact deltas and do not require a transfer matrix. Scores compare selected impacts with zero-impact and persistence baselines; they are predictive errors, not causal event effects. Passing the event-count benchmark alone does not validate opinion effects.

The branch is `codex/opinion-engine-implementation` at commit `0ea3c7b`, the same commit as local `origin/main`. The trajectory implementation and its documentation remain uncommitted working-tree changes; no trajectory changes have been published from this branch. Existing frontend work is separate from this backend status.

## Key artifacts

- [Occurrence-level obsv impact catalog](../../data/trajectories/obsv-impact-catalog-v1.json), [matching guide](obsv-impact-matching.md), and [empty mapping template](../../data/trajectories/obsv-impact-matches-template.json)
- [Opinion-impact evaluation contract](opinion-impact-evaluation.md) and [current readiness report](../../data/trajectories/opinion-impact-evaluation-readiness.json)
- [Daily observation panel](../../data/trajectories/historical/events/completion/daily-observation-panel.jsonl)
- [Reconciled daily panel](../../data/trajectories/historical/events/completion/daily-observation-panel-reconciled.jsonl) and [reconciliation status](../../data/trajectories/historical/events/completion/daily-observation-panel-reconciliation.json)
- [Independent coding sheets](../../data/trajectories/historical/events/completion/independent-review)
- [Blind-review drafts and source-coverage audit](../../data/trajectories/historical/events/completion/agent-review-drafts)
- [Historical completion report](historical-window-completion-report.md)

No canonical event counts or annotations were accepted merely because a model proposed them, and no predictive incidence score should be reported until the remaining evidence gates are met.
