# Frozen stateful response control study — 17 December 2026

**Result:** neither prompt is ready to promote as a validated voter-response model. The current compact prompt returned identity responses for every accepted named-event persona vector. The exploratory matched prompt produced some nonzero named-event responses but had more rejected event vectors and exceeded the preregistered repeat-variation flag in both named-event cells for which both calls were usable. `releaseReady` remains false.

## Design and thresholds

The [private frozen plan](../../data/trajectories/private-response-controls/stateful-large-controls-tehrb0ms/study.json) was written at 20:24:26 UTC before collection. It fixed three neutral hypothetical vignettes and two named hypothetical vignettes (a debate and a policy proposal involving two actor/target combinations). Each was crossed with two prompts, two arm orders, two disjoint draws of four synthetic personas, and two independent model calls: **80 planned calls**. The draws were seeded, excluded the four personas used in the preliminary stateful prompt experiment, and are not probability samples or registered-voter weighted. The earlier control archive already contained the two named scenarios and two neutral scenarios, so these contexts are not held out from earlier exploratory work. Vignettes and persona states were fixed across prompt and order comparisons; per-process task orders were seeded and shuffled.

Before collection, the study fixed two *diagnostic flags*: neutral mean movement over 0.1 percentage points of persona-level total variation, and same-cell repeat mean variation over 0.1 percentage points. A cell is event × prompt × arm order × draw, with two calls and four personas. These provisional tolerances are not statistically calibrated, voter-validity thresholds or release criteria. An incomplete cell is not evaluated or silently scored as zero. The compact and matched prompts also use different schema names; the event-first option reverses response field order and, for the matched prompt, the order in which the arms are described. Thus this comparison tests those bundled configurations, not isolated wording alone.

## Results

| Measure | Current compact prompt | Exploratory matched prompt |
| --- | ---: | ---: |
| Accepted calls | 39 / 40 | 30 / 40 |
| Unavailable calls | 1 / 40 | 10 / 40 |
| Neutral cells above 0.1 pp movement flag | 0 / 12 complete | 0 / 12 complete |
| All complete cells above 0.1 pp repeat-variation flag | 0 / 19 | 2 / 14 |
| Incomplete cells | 1 / 20 | 6 / 20 |

Every accepted compact-prompt named-event persona vector was identical to its no-event vector: 60 / 60 across 15 accepted calls. For the matched prompt, 23 / 24 named-event persona vectors across six accepted calls were non-identical. All neutral event vectors in accepted calls were identical to their corresponding no-event vectors under both prompts. This does not establish that the named responses are correct or that real voters would be unaffected by neutral events.

Only two of the matched prompt's eight named-event cells had both calls accepted. Both exceeded the 0.1 pp repeat-variation flag: 0.169 pp for the debate and 0.204 pp for the proposal, measured as mean persona total variation between the repeated represented-choice responses. Their respective mean event movements were 0.173 pp and 0.224 pp. The other six named matched cells were incomplete, so an overall matched-prompt repeat pass rate or reliable arm-order/draw comparison cannot be inferred. The machine-readable [audit summary](../../data/trajectories/stateful-control-study-2026-12-17.json) retains each cell and failure reason.

## Response failures and raw audit

All 80 HTTP attempts succeeded on their first try; this is separate from application-level acceptance. Eleven calls were unavailable because at least one event vector failed the existing sum-to-one check: one compact call and ten matched calls, all in named-event cases. Across 320 raw persona event vectors, two compact and fourteen matched vectors had sum errors greater than 1e-6; the largest absolute sum error was 0.004. These vectors were not clipped or normalized into accepted results. They remain captured privately for investigation.

All 320 raw no-event vectors matched the supplied represented-choice states exactly. Every one of the 80 raw captures was associated with its corresponding attempt. The audit checked task completion against the frozen design, persona rosters, event text, arm order, actual system/user request and prompt hashes, response IDs, reported model and code version. It found no binding errors. The 42 recorded Node response-side code files matched their recorded hashes and reproduced the frozen code fingerprint. The plan also records hashes for the Python collector, panel bridge, pilot helpers, panel, index and source stimuli, which were checked before calls. The audit script was written after collection; the measurements and flag tolerances were specified in the pre-call plan. These local hashes and timestamps are not independently authenticated receipts.

## Operational boundary and next step

The four bridge processes had a combined cap of 96 provider attempts including retries, concurrency four, and individual 480-second session deadlines. They made 80 attempts and did not hit a cap, retry or timeout. The provider reported the configured and resolved identifier `gpt-6-luna`; that name alone does not establish an immutable dated snapshot. It reported 241,840 input tokens and 117,163 output tokens, 359,003 total. The actual monetary cost was not established and the attempt limit is not a spending limit.

The matched variant must not be promoted merely because it produces movement. A next technical experiment should test output representations that conserve the simplex by construction, while retaining zero as a valid response and the strict raw-baseline check. Freeze the representation, tolerances and evaluation on new event/persona contexts before collection; do not normalize these rejected vectors into the present results or reuse this study as a held-out test. Response accuracy still needs exposure-linked held-out voter observations, and poll prediction, reach, weighting and uncertainty require separate evidence.

Private [study results](../../data/trajectories/private-response-controls/stateful-large-controls-tehrb0ms/run/results.json), raw captures and attempt logs are Git-ignored within a mode-0700 directory; record files are mode 0600. The private plan SHA-256 is `03b375797ee20d73a423d8d080ca3fbc05b9ce520ff2e4638f64c5793d6bbffa`; results SHA-256 is `44ad1bd403daf752c9f977971d32c664ed92b8dd5169e724c87b46fb84290239`.
