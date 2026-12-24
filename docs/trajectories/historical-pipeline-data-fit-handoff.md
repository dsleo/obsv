# Historical data fitting: AI handoff

> **Superseded pre-repair handoff.** Preserved as the input to the audit. Use the [current parameter handoff](france-2017-parameter-calibration-handoff.md), [generated status](../../data/trajectories/historical/events/benchmark/calibration-status.md) and [remediation report](historical-calibration-remediation-2026-12-09.md). The old 73-summary triage and Monte Carlo count scores below refer to the earlier policy/run.


Updated 9 December 2026. This note explains why the project compares its event
generation pipeline with historical campaign data, what the current evidence
says, and what must happen before parameters can be selected as historically
supported.

## The goal

The goal is to select the event-generation model and parameter distributions
that best predict historical event trails under a consistent observation and
counting policy. Historical data are meant to challenge the pipeline: estimate
arrival rates and type probabilities, reveal missing event types or invalid
transitions, test whether state-dependent options reproduce observed actions,
and show whether the assumed mechanisms generate plausible trails.

This is not just a check that each hand-entered event can be represented. Nor is
the target the WCEP or GDELT record count. The target is a dated, deduplicated,
reviewed series of political occurrences in the project's ontology, with
reliable observation coverage and declared exposure.

## What the pipeline represents

The generator currently separates:

1. **Campaign-dependent arrivals**, such as candidacies, endorsements, debates,
   proposals and withdrawals.
2. **Planned-sequence/context arrivals**, such as institutional, security,
   social, justice and economic events.
3. **State-dependent event options and rules.** A type may have positive weight,
   but an event is emitted only if a valid actor/target option exists in the
   current campaign state. Accepted events can change that state.
4. **Follow-up processes**, especially legal stages, which transition from an
   existing case and are not counted as new context arrivals.

The current count model is a separate Poisson rate for each arrival stream and
a categorical distribution over that stream's event types. A Gamma posterior
represents rate uncertainty; a Dirichlet posterior represents type-mix
uncertainty. The legal-stage mechanism uses separate transition probabilities.
The implementation must distinguish requested Poisson arrivals from events
that survive option/state checks; those are not automatically the same count.

## What historical data currently establish

All windows below are exactly 140 days, ending the day before the French
presidential first-round ballot.

### Data layers and what they can support

| Data layer | Collected/structured material | Permitted use in fitting |
|---|---|---|
| Canonical annotations | Occurrence IDs, dates, source evidence, actors/targets, ontology mapping, generation mode, threads and counting decisions | Current lower-bound count/type estimates, subject to incomplete coverage and pending independent review |
| WCEP | 16,879 global summary records; 454 France-related candidate summaries; source page/revision, date, linked references and France match cues | Discovery, duplicate/source linking and triage; summary counts are not incidence or verified zeros |
| GDELT 2017 | 140/140 daily archives; France-filtered CAMEO records; 2,155 actor-match rows and 1,923 metadata clusters | Discovery/coverage diagnostics; actor clusters are not canonical events without article review |
| BnF electoral web catalogue | 54,394 selected website rows and 48,561 URL strings for 2002–2024 | Historical source leads only; archived page content is not in this corpus |
| Non-election windows | WCEP and GDELT diagnostics for 2018 and 2023 140-day windows | Separate context-stream sensitivity work; not merged into presidential campaign rates |

The canonical annotation layer is the only layer presently used for the
posterior rate/type profile. An older 2017 evaluation artifact described the
initial 45-event lower-bound trail; four source-backed campaign occurrences
were subsequently added. The current calibration files therefore use **49**
annotations. Use the current count manifest and fitted profile as authoritative
for this iteration, while retaining their lower-bound and review-pending status.

### Canonical annotations and fitted parameters

| Window | Campaign arrivals | Planned arrivals | Legal follow-ups | Evidence status |
|---|---:|---:|---:|---|
| 2017 | 20 | 27 | 2 | 49 supported-mapping annotations; lower bound; independent review pending |
| 2022 | 12 | 1 | — | 15 annotation rows, 13 supported and 2 ontology gaps; lower bound |
| 2007 | — | — | — | No canonical occurrences yet |
| 2012 | — | — | — | No canonical occurrences yet |

The 2017 trail has accepted annotations on 37 of 140 days. The other 103 days
mean “no accepted annotation in this incomplete dataset,” not verified zero
events. GDELT candidates and WCEP summaries are discovery evidence; they have
not been added to canonical counts merely because they occur in a dataset.

The demo profile was changed from its rough rates of **2.00 campaign** and
**0.75 planned arrivals per week** to the 2017 annotation-based posterior means:
**1.025** and **1.375 per week**, respectively. The rate posterior is
`Gamma(n + 0.5, rate = 20 weeks)`. The current campaign type profile uses a
symmetric Dirichlet concentration of 10 per type; the planned type profile uses
concentration 2. Those concentrations were selected by leave-one-occurrence-out
scores on the same incomplete 2017 sample, so they are development settings,
not externally validated hyperparameters.

The 2017 annotated type mix is informative but small: endorsements are 6/20
campaign arrivals; institutional and security context are 8/27 each, social 5,
justice 4, and economy and judicial opening 1 each. Shrinkage keeps types with
zero or one observed count from receiving brittle probabilities. Do not treat
these proportions as stable population frequencies yet.

The current 2022 lower-bound rate estimates are 0.625 campaign and 0.075
planned arrivals per week. The dramatic difference in context rate from 2017
cannot be interpreted as genuine between-election variation: the 2022 canonical
context annotation set is visibly incomplete.

### Broader source-summary review

A common first-pass crosswalk was applied to the WCEP summary queues:

| Window | France-filtered summaries | Provisional candidate events | Candidate intensity/week |
|---|---:|---:|---:|
| 2007 | 31 | 24 | 1.20 |
| 2012 | 51 | 43 | 2.15 |
| 2017 | 47 | Existing crosswalk: 34 source rows link to canonical occurrence(s) | Not a new incidence estimate |
| 2022 | 87 | 73; 12 repeated COVID case-count updates grouped as follow-ups; 2 excluded | 3.65 |

The 2022 provisional candidates map to 34 institutional, 21 security, 12
social, 3 economy and 3 justice summaries. This is strong evidence that the
single currently supported 2022 context arrival is a coverage artifact. The
candidate totals and intensities are **not canonical incidence estimates**:
publisher articles, exact occurrence dates, duplicate identity, ontology labels
and inclusion decisions still require source verification and independent
review. WCEP is an editorially selected summary source, not a continuous-news
census; an empty WCEP day is not an event-free day.

There are no exact WCEP source-ID matches from the 87-row 2022 France-filtered
queue to its current canonical annotations. One exact WCEP match to the Ukraine
invasion is present in the global-context source but was dropped by the France
keyword filter. Same-date matches are explicitly not treated as duplicates.
This shows both annotation undercoverage and a retrieval-policy blind spot.

## Ontology and mechanism conclusions

- **The ontology is a useful starting vocabulary, not yet proven complete.**
  The reviewed 2017 trail maps to supported types and the rule replay accepts
  49/49 annotations. Most 2007/2012/2022 WCEP summaries can be given provisional
  existing-type suggestions. That establishes mapping feasibility, not
  independent ontology validity.
- **Potential gaps are structural as well as lexical.** Two 2012 summaries
  suggest explicit formal campaign-opening/final-day milestones may be missing.
  Two 2022 canonical annotations remain ontology gaps. Inspect and adjudicate
  those records before adding types. Do not import an external event codebook as
  a replacement for the simulator ontology; use standards such as CAMEO/Plover
  as a completeness checklist or crosswalk only when their distinctions matter
  to the modeled mechanism.
- **Two arrival streams are a defensible current decomposition.** Historical
  review keeps candidate/election actions distinct from context arrivals, and
  legal follow-ups distinct from both. More streams, phase effects or actor
  hazards should be introduced only when adjudicated data improve held-out
  predictive scores.
- **Poisson plus categorical is a baseline hypothesis, not a conclusion.**
  Compare it with alternatives such as overdispersed or phase-varying rates only
  after occurrence and zero-event-day coverage is credible. Summary-selection
  intensity cannot decide this model question.
- **State rules pass a replay test, but complete sampling ability is unproven.**
  The 2017 oracle replay accepts all 49 current annotations. An actor/state
  audit finds a positive type weight and exact actor/target option for all 20
  campaign annotations under a retrospective roster. The complete historical
  path probability remains uncomputed: event coverage, actors, as-of
  opportunities and zero days are incomplete, and the retrospective setup
  leaks scheduled debate/primary opportunities.
- **Legal transition estimates are especially weak.** One Fillon case informs
  opened and investigation transitions. The decision-to-appeal parameter has
  no observed exposure and remains the demo's 0.30 assumption. Do not describe
  this as a calibrated legal-process population model.

## What has been scored, and how to interpret it

For 2017, leave-one-week-out CRPS improved from 0.888 to 0.673 for campaign
counts and 0.643 to 0.511 for planned-arrival counts. The corresponding CRPSS
values are 0.242 and 0.206. Raw CRPS is **not normalized**: it is in events per
week-bin; CRPSS is dimensionless relative skill against the previous demo.
Categorical type log loss and Brier scores also improved modestly over a uniform
mix on this same sample.

These are scores for the **observed annotation series**, not the complete
historical process. Unannotated type/week cells can contain real events, so the
count scoring treats incomplete annotations as lower observed counts. The
reported 57.4% and 56.3% chances of generating at least the 2017 observed stream
totals are lower-bound count diagnostics, not probabilities of the exact full
trail. No defensible full-path likelihood or complete-trail CRPS has been
computed.

## Conclusion for the project

The pipeline is now data-informed for one bounded development window: its
separate rates and type distributions were changed to match the accepted 2017
annotation counts, and its executable event/state rules replay those records.
The initial count scores improve over the old rough settings. The 2022 source
review then exposed enough missing context evidence to show that a large part
of the 2017–2022 rate spread is a collection/annotation mismatch, not a reliable
estimate of changing event intensity.

Therefore, **we have not yet selected the best general-purpose parameters from
historical data**. We have a provisional 2017 calibration and concrete evidence
that the observation process must be repaired before choosing final rates,
categorical distributions or a between-election parameter distribution. The
ontology and mechanisms are plausible and replayable, but not yet validated
against complete independent campaigns.

## Work plan for the next agent

1. **Promote candidates to canonical occurrences.** Verify linked publisher
   evidence and occurrence dates; use stable occurrence IDs; link duplicate
   reports to the same event; keep separate events even when they share a date;
   distinguish new arrivals from updates/follow-up stages. Apply the same
   policy to 2007, 2012, 2017 and 2022.
2. **Review ontology gaps.** Adjudicate the two 2022 gaps and 2012 phase
   milestones. Add a type only when the distinction is needed for generation,
   state updates or evaluation; version the ontology and keep a reviewed
   crosswalk from source terms.
3. **Improve observation coverage.** For the 20-week window, combine sources
   with explicit selection/coverage logs. Do not call empty summary days zero.
   Create a daily/weekly table with complete observed totals only where the
   source protocol justifies a zero; otherwise represent the count as
   censored/unknown and fit the observation process accordingly.
4. **Fit the two streams separately.** Estimate rate and categorical
   uncertainty for campaign-dependent and planned arrivals; keep legal stage
   transitions separate. Carry parameter uncertainty into simulated paths.
   With more campaigns, compare partial pooling by election/window against
   independent rates; do not estimate between-election variance from two
   incompletely observed windows.
5. **Select by held-out predictive performance.** Freeze each candidate model
   on training campaigns, then score held-out campaigns. Predeclare proper
   scores: weekly total-count CRPS (report units and CRPSS), type log score or
   Brier score, joint vector energy score for typed weekly counts, and
   actor/state/transition scores conditional on verified opportunity and
   exposure. Treat an election campaign as the generalization unit; its weeks
   are not independent campaigns. Use chronological or leave-one-campaign-out
   validation, not in-sample best likelihood alone.
6. **Keep the selection objective explicit.** Select the parameter/model set
   with the best held-out scores under a declared weighting or primary score,
   while checking calibration and interval coverage. Do not tune a large feature
   extractor or structural score to one historical trail. A simple count score
   is a good first target; richer structure is justified only if it yields
   stable gains across held-out campaigns.
7. **Only then claim historical generation ability.** Report predictive
   distributions and calibration for complete or properly censored targets.
   Separate “the rules can encode/replay this event” from “the fitted generator
   assigns realistic probability to this event sequence.”

## Reproducible project artifacts

- [Canonical event and source annotations](../../data/trajectories/historical/events/annotations/)
- [20-week rate/type estimates by election](../../data/trajectories/historical/events/benchmark/france-presidential-20-week-window-expansion.json)
- [WCEP summary reconciliation and ontology suggestions](../../data/trajectories/historical/events/benchmark/france-presidential-wcep-reconciliation.json)
- [Per-summary WCEP dispositions](../../data/trajectories/historical/events/benchmark/france-presidential-wcep-reconciliation.jsonl)
- [2017 fitted parameter profile](../../data/trajectories/historical/events/benchmark/france-2017-20-week-fitted-parameters.json)
- [2017 annotation-series evaluation](../../data/trajectories/historical/events/benchmark/historical-2017-20-week-generator-likelihood.json)
- [2017 rule replay](../../data/trajectories/historical/events/benchmark/historical-2017-20-week-rule-replay.json)
- [2017 canonical lower-bound series manifest](../../data/trajectories/historical/events/benchmark/france-2017-20-week-daily-canonical-counts.manifest.json)
- [Parameter calibration handoff](./france-2017-parameter-calibration-handoff.md)
- [Historical window expansion report](./historical-window-expansion.md)

Rebuild the recent election summary review and window report with:

```sh
npm run data:reconcile-election-wcep
npm run data:expand-historical-windows
```
