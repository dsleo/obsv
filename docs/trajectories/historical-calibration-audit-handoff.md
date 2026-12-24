# Historical event calibration: complete audit handoff

> **Pre-fix audit record.** Implementation repairs and current checks are documented in the [remediation report](historical-calibration-remediation-2026-12-09.md). Remaining independent-review and held-out-validation requirements remain open.


Updated **9 December 2026**. This document transfers the current state, confirmed defects and ordered improvement plan. Read the [audit findings](historical-calibration-audit-2026-12-09.md) for supporting explanations and the [machine evidence](audit-2026-12-09/evidence.json) for input hashes and reproducible probes.

## Objective and current decision

The project wants a generator that predicts dated, deduplicated political occurrences under a consistent observation/counting policy. Historical data should challenge arrival intensity, event-type probabilities, actor/state eligibility and legal-stage transitions. Encoding a supplied event or reaching a minimum count is insufficient evidence of realistic generation.

**Current decision: retain the modeling architecture and label all fitted parameters provisional. Repair implementation and observation contracts before selecting general-election parameters.** The audit found real executable defects, not evidence that the whole ontology must be replaced.

The audit task is complete. The remediation below remains unimplemented; no source annotation or original generated benchmark file was changed during the audit. Do not treat this handoff as a claim that the defects were fixed.

## Workspace and reproducibility

- Repository: `/Users/leodreyfusschmidt/Desktop/Repos/observatoire-presidentielle`.
- Audit-time HEAD: `0ea3c7b60f1f1432077efffc85e3227cdef04d41`.
- Existing work included modified `README.md`/`package.json` and untracked trajectory scripts, tests, data, docs and CI workflow. Preserve these files; HEAD alone does not reproduce this prototype. The audit evidence hashes the relevant implementation and inputs.
- User-supplied instructions reference `RTK.md`; the file was not found in the repository or inspected ancestor directories. No alternate instructions were invented.
- Python used for verification: **3.14.2**. The configured CI runtime is 3.12; it was not run locally.
- Raw caches are local/Git-ignored. Exact acquisition replay elsewhere requires their pinned bytes or an archive. Reproduction from structured inputs was verified locally.

Reproduce the audit without rewriting canonical artifacts:

```sh
npm run test:trajectories
npm run data:check-historical-benchmark
python3 docs/trajectories/audit-2026-12-09/reproduce.py --output /tmp/historical-audit-evidence.json
```

Current expected results: 133 trajectory tests with one failure; benchmark integrity passes while incidence/as-of readiness remains false; all 13 regenerated calibration/count/replay/reconciliation outputs match saved bytes. The evidence script also records intentional failing-condition probes; its success does not mean the pipeline defects disappeared.

## Authoritative data and parameters

Canonical annotations live in `data/trajectories/historical/events/annotations/occurrences.json`. Source inspections are in `annotations/publisher-verifications.json`; actor identities are in `annotations/actors.json`. Review status and supported mapping are separate fields.

| Window, inclusive | Rows | Supported | Campaign arrivals | Planned arrivals | Legal follow-ups |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2006-12-03–2007-04-21 | 0 | 0 | — | — | — |
| 2011-12-04–2012-04-21 | 0 | 0 | — | — | — |
| 2016-12-04–2017-04-22 | 49 | 49 | 20 | 27 | 2 |
| 2021-11-21–2022-04-09 | 15 | 13 | 12 | 1 | 0 |

All windows are exactly 140 days, ending the day before the first round. Empty annotation windows mean no canonical data, not zero historical events. The broader bundle has 78 annotations across longer 2017/2022 windows, 76 supported mappings and 74 exact-date prepared inputs. All 78 independent reviews and first-known timestamps remain unresolved. The bounded 2017 trail has annotations on 37 days and no accepted annotations on 103 days; there are no verified zero days.

Current 2017 profile:

- Gamma–Poisson annotation rate posterior: `Gamma(n + 0.5, rate=20 weeks)`; posterior means 1.025 campaign and 1.375 planned arrivals/week.
- Planned arrivals comprise 26 generic context events and one legal-case opening. Investigation and charging are separate follow-ups, excluded from the arrival fit.
- Campaign type concentration: symmetric Dirichlet 10 per type over 12 types. Planned concentration: 2 per type over six types. Full-window selection is a development fit; weekly outer folds reselect on their training weeks.
- Legal hazards come from one Fillon case: four opened-stage trials, three investigation trials, five charged-stage stays. Appeal probability 0.30 remains an assumption without exposure.
- Fictional demo uses posterior means. Count refit evaluation integrates posterior parameter uncertainty. Keep those predictive specifications distinct.

Saved weekly annotation CRPS: campaign 0.887870 → 0.672696, CRPSS 0.242348; planned 0.643231 → 0.510920, CRPSS 0.205698. Independent deterministic marginal calculations give CRPSS 0.249468/0.198854 with the same direction of improvement. These target selected annotation counts, use weeks from one campaign and do not test campaign generalization.

WCEP source queues contain 31/51/47/87 France-filtered summaries for 2007/2012/2017/2022. The 2007/2012/2022 provisional candidate totals are 24/43/73. All newly triaged rows remain fit-ineligible. In particular, 73/20 = 3.65 summaries/week is **not** a historical incidence estimate. The 2022 0.075/week posterior mean is equally unsuitable as a reliable context-rate fit.

## Confirmed defects to fix first

### A. Shared option construction and sampler reliability — F01/F02

Files: `scripts/trajectories/event_demo.py`, `historical_actor_state_eligibility.py`, `sequential_events.py`, `historical_count_fit.py`.

1. `_valid_events` offers withdrawal-with-endorsement after the same endorsement already exists. Selecting it raises `InvalidEvent`.
2. `combinations(active, 2)` omits the reverse direction of that action. The actor audit uses directed pairs and different filters, so its support result does not verify actual demo options.
3. Count fitting/scoring does not run state-dependent rejection; it scores raw Poisson requests. Accepted historical events are emitted-event observations.

Reproduction evidence: direct Ada→Benoît endorsement state fails when its offered composite option is applied. On 200 fixed campaign-only seeds over 20 weeks, 23 fictional paths fail. Seed 8 fails in week 13; seed 20 in week 7. These are diagnostic fixtures, not a population reliability estimate.

Implement a shared option-construction interface with scenario-specific roster, opportunities and details. Enumerate ordered actor/target pairs, filter every precondition/forbidden fact, and preserve idempotency. Evaluate the shared builder rather than duplicating an approximate `_option_pairs` implementation.

Instrument requested, unavailable, duplicate-suppressed and emitted events. Decide whether parameters represent requests or emissions before refitting. Do not renormalize away unavailable types or inflate rates by the fictional rejection fraction without changing and evaluating the model explicitly.

Acceptance: a deterministic regression proves both directions are available when legal; no offered option conflicts with current state; repeated endorsement state no longer crashes; the diagnostic seed set completes; emitted-event scoring and request-count diagnostics are clearly separated.

### B. Review selection must affect counts — F03

Files: `historical_parameter_fit.py`, `build_france_2017_daily_counts.py`, `expand_historical_windows.py`; review the corresponding replay/eligibility selectors too.

Current fit selects supported mapping and date, regardless of `review.status`. A temporary fixture marks `hist:fr-2017:valls-primary-entry` excluded; count incorrectly remains 20 rather than 19.

Create a common selected-occurrence function. Validate canonical contracts, reject unknown types and inconsistent IDs, and exclude `excluded`/`unreviewed` records. Expose explicit development versus validated-target modes. The former can use accepted first-pass annotations with incomplete-target warnings; the latter must derive review/observation gates rather than trusting authored flags. All derived files must use identical selected IDs.

Acceptance: exclusions alter counts/type mix/rates in one rebuild; unreviewed and invalid rows cannot enter silently; the validated path refuses this currently incomplete dataset. Avoid an actor-exposure prerequisite for a purely aggregate count target when it is not statistically required.

### C. Remove import-time profile loading and rebuild dependencies — F04/F10

Files: `event_demo.py`, `calibrate_france_2017.py`, the eligibility/path report modules and a shared run-manifest/check facility.

The runner imports the demo before building its profile. Missing profile causes import failure. Changed annotations can produce a new profile while the demo/eligibility constants retain the previous imported values. The saved probe writes 1.075 in a temporary new profile while the imported demo still reports 1.025. Weekly counts and replay are also omitted from the runner's rebuild sequence.

Inject the returned parameter object, or load a profile at function call time with explicit provenance. Use this dependency order:

```text
validated canonical selection + policy/source snapshot
  -> daily/weekly count tables
  -> rate/type/legal profile
  -> shared-builder eligibility + rule replay
  -> count/emission/transition diagnostics
  -> run manifest and read-only freshness check
```

Acceptance: fresh subprocess with no derived profile can rebuild from structured inputs; a temporary source change updates all consumers consistently; every output is tied to input, policy, fixture and code hashes; CI checks this graph on a small fixture and verifies shipped derived artifacts as appropriate.

### D. Restore meaningful tests and current reporting — F08/F09

`tests/trajectories/test_event_guide_examples.py` still expects the old demo's exact event trace and Benoît withdrawn. Separate deterministic mechanics coverage from a stochastic demonstration driven by a changing fitted profile. Do not merely bless a replacement seed trace.

Update or visibly supersede `historical-pipeline-evaluation.md`, `historical-2017-20-week-evaluation.md`, `implementation-and-historical-learning.md` and the historical events README. They mix 45/49 bounded events, 74/78 broader rows, old scores and old state behavior. Correct the parameter handoff's CRPSS percentage explanation to match the chosen scoring artifact.

Acceptance: full trajectory suite passes, targeted defect regressions remain, current documents agree with one versioned status source and explicitly distinguish model fit from historical validation.

## Observation and ontology work after the executable repairs

Freeze a common policy before new labeling. The current provisional queues mix science/space inclusion, indirect foreign links and global shocks inconsistently. Formal phase boundaries are excluded by the 2017 policy, so the two 2012 milestones require a scope decision before being treated as ontology gaps. The two 2022 interview gaps are two records of one apparent event concept; do not silently relabel them debates.

Define the observable population concretely: qualifying occurrences discoverable under a frozen source/query protocol. A reviewed zero is a zero under that protocol, not a claim of omniscient news coverage. Record per-day source access, channels searched, failures and stopping rules. Keep inaccessible/unsearched days unknown. The existing blind day sheet is a useful starting packet, but archive acquisition and WCEP container presence do not certify event coverage.

Recommended review sequence:

1. Freeze policy, source snapshots, query frame and pre-window/as-of roles.
2. Independently reconstruct 2017 and 2022 without using the current labels as the discovery checklist.
3. Preserve disagreements; adjudicate date, identity, atomicity, event type and arrival/follow-up role with cited evidence. Check announcement versus implementation, restatement versus new act, and duration versus uncertain onset.
4. Reconcile duplicates by semantic identity/source evidence, never by date alone. Source summaries may split into multiple occurrences or merge into one.
5. Apply the same protocol to 2007 and 2012. Preserve source-era limitations rather than claiming exchangeable observation from equal window lengths.

For actor/state evaluation, document opportunity and roles independently of observed events. A retrospective roster built from the target trail and supplied debate/primary dates leaks information. Endorsers, primary contestants, prospective candidates and official ballot candidates need clear modeled eligibility; roster membership does not establish a hazard denominator. Asselineau's March press conference is supported, but his initial eligibility cannot be justified solely by the first represented local event.

Legal exposure work needs multiple reviewed cases, stage-specific at-risk periods, left/right censoring, same-week transition handling and explicit reports of skipped/unsupported transitions. The current weekly fitter silently skips zero-week/unrecognized stage changes. Keep the one-case hazards and appeal assumption exploratory until then.

## Statistical selection protocol

Keep the two arrival streams as the baseline. Before adding phase effects, negative-binomial rates, actor hazards or partial pooling, resolve the observation/eligibility estimand. Unknown detection `q`, opportunity exposure `E` and true type intensity cannot be identified separately from selected counts alone. A censoring label or Bayesian posterior does not supply the missing observation information.

Predeclare one primary proper score, initially weekly emitted-count CRPS on coverage-qualified targets. Report units and a declared reference for CRPSS. For typed targets, add categorical log/Brier and joint typed-vector energy scores; actor/state/transition scores require verified conditional opportunities. Positive-minimum coverage probabilities remain stress diagnostics because overproduction can maximize them.

Treat an election as the generalization unit. Freeze training choices and hyperparameters before a held-out campaign; use chronological validation for an as-of forecast claim or leave-one-campaign-out for retrospective transfer claims. Keep within-campaign folds as development diagnostics. Compare a simple frozen baseline and propagate parameter uncertainty once per simulated path where using a posterior-predictive model. Report calibration/interval coverage and campaign-level uncertainty; four campaigns cannot support unlimited model complexity.

Completion requires the repaired executable model, consistent reviewed targets, a frozen evaluation specification, and held-out results. No target is to maximize the likelihood of one supplied exact historical trail.

## Files and permitted claims

Current audit deliverables:

- [Findings and evidence interpretation](historical-calibration-audit-2026-12-09.md)
- [Reproduction script](audit-2026-12-09/reproduce.py)
- [Machine evidence and file fingerprints](audit-2026-12-09/evidence.json)
- [Full test log](audit-2026-12-09/test-results.txt)

Current data entry points: `annotations/occurrences.json`; `benchmark/counting-policy-france-2017-20-week.json`; `benchmark/france-2017-20-week-fitted-parameters.json`; `benchmark/france-2017-20-week-count-fit-diagnostic.json`; `benchmark/france-2017-20-week-actor-exposure.json`; `benchmark/historical-2017-20-week-rule-replay.json`; `benchmark/france-presidential-wcep-reconciliation.jsonl`; `benchmark/independent-review/README.md`.

Safe current description: a reproducible 2017 **annotation calibration**, useful ontology/rule replay, and evidence of observation undercoverage. Unsupported descriptions: historically validated general model; complete-trail likelihood; reliable 2022 context fit; inferred true rate 3.65/week; independently accepted labels; held-out campaign validation; or calibrated opinion/election effects.
