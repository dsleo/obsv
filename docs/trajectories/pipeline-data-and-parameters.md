# Pipeline data and parameter reference

> **Combined-trajectory target contract / experiment record.** For the implemented weekly event-only generator, read [Ontology](event-ontology.html), [Validity](logic-constraints-review.html), and [Sampling & fitting](probabilistic-sampling-review.html). Historical measurements and opinion-pilot results below remain separate experiments; they are not fitted parameters for campaign event generation.

This companion defines the records that connect the [architecture overview](./architecture.md). See the [opinion-engine implementation plan](./opinion-engine-implementation-plan.md) for the agreed freeze boundary and proposed validation gates, [technical spec](./technical-spec.md) for target contracts, and [implementation and historical learning](./implementation-and-historical-learning.md) for the data and code available today.

## Current boundary (7 December 2026)

This file describes target contracts. The tested implementation, explicit assumptions and deferred features are listed in the [decision log](review-decisions.md). Current frequency estimation is a flat pooled model over unaudited singleton feed rows, not a learned hierarchy. Uncoded repeated story groups are quarantined, with the same grouping policy in rate and impact adapters. Exposure dates are declared in `feed-observation-policy.json` and source/grouping hashes are checked before joining artifacts. Thread replay is implemented; probabilistic thread generation and model-generated impacts remain exploratory. The saved pilot includes a no-impact baseline, drift/clipping diagnostics and `forecastReady: false`.

## 1. Data flow

| Stage | Required input | Produces |
|---|---|---|
| Poll baseline | Dated polls, pollster, tested candidate lineup, abstention source, data cutoff | Initial registered-voter share vector and its uncertainty |
| Event history | One row per unique occurrence, source cluster, date, ontology coding, actor, target, intensity, pre-event state when reconstructable | Training log for event-count and event-type distributions |
| Campaign state | Initial candidate statuses, structural fork distribution, calendar, event templates | Valid event set and deterministic hard-state transitions |
| Event frequency | Audited event history and weeks at risk | Posterior count rate and hierarchical family/type/actor distributions |
| Impact lookup | Ontology key, paired event/no-event `obsv` outcomes, population weighting, independent-unit IDs | Distribution over joint candidate shift vectors |
| Path simulation | Baseline, selected clone, world probabilities, posterior event parameters, impact distributions, analyst transfer choices | Sequential event and opinion histories with run provenance |
| Evaluation | Forecasts frozen before outcomes, later compatible polls, official final result | Separate weekly and terminal scores by held-out campaign |

## 2. Record keys

### Event occurrence

```text
occurrence_id, occurred_at, story_cluster_id, thread_id?, event_type, subtype,
actor_id, target_id?, intensity?, context?, state_before?, source_ids,
ontology_version, coding_confidence
```

`occurrence_id` identifies the political occurrence, not an article. Several articles about the same underlying event map to one occurrence. Two separate events can share every other field and remain separate. A shared story ID alone is insufficient to merge reports. Distinguish event time from publication time; ambiguous dates require upstream coding. Do not invent missing actor, intensity, or state values; use an explicit unknown value and parent-level model where needed.

### Impact observation

```text
ontology_key, independent_unit_id, choice_universe_version,
event_vector[], no_event_vector[], population_weight,
obsv_model_version, prompt/template_version, provenance
```

Subtract the paired vectors before aggregation. Keep all candidate components together, including abstention and `other`; each shift vector must sum to zero. `independent_unit_id` identifies what may be resampled. Marginal per-candidate intervals are insufficient to reconstruct this joint uncertainty.

### Clone definition

```text
clone_id, parameter_vector, frequency_model_version,
impact_model_version, training_campaign_ids, prior_specification
```

A clone is fixed across all simulation paths in its historical comparison batch. Clone weights, if used later, are supported by held-out campaign scores. Worlds and path-level random variables vary within a clone; they do not turn one clone into a clone-per-week model.

## 3. Parameter ownership

| Quantity | Owner | How it is set |
|---|---|---|
| Candidate status, legal preconditions, recurrence, automatic consequences | Formal ontology | Explicit rules with invariants; no probabilistic override |
| Structural fork probabilities | Analyst evidence model | Joint/conditional probabilities, source, timestamp, and uncertainty recorded |
| Event count and event-type hierarchy | Historical training data | Posterior predictive distribution with parent-level pooling; phase/actor detail only when held-out data support it |
| Event impact distribution | Precomputed paired `obsv` table | Same ontology key as event generation; joint vector uncertainty and provenance retained |
| Impact scale, persistence, decay, optional state-dependence | Clone | Candidate configurations compared on past campaigns and frozen during each campaign run |
| Transfer matrix $T^{(z)}$ | Analyst sensitivity input | Used for candidate withdrawal and bound-clipping residuals only; context may encode an endorsement |
| Bounds and fallback order | Explicit model policy | Versioned and applied consistently; fallback use recorded |
| Random seed and path budget | Run configuration | Recorded for reproducibility; budget controls Monte Carlo error, not evidence strength |

## 4. Learning and validation protocol

1. Split complete election campaigns into training and held-out episodes in chronological order.
2. Estimate event rates and parent/child type frequencies from training event logs only.
3. Generate a small set of plausible fixed clones from identifiable parameters and distribution choices. Use historical evidence to choose their values; do not assume a predetermined Cartesian grid.
4. For each clone, run the same number of paths per training episode. Freeze each simulated forecast before its target poll/result is read.
5. Score one-step-ahead polling distributions and terminal election distributions separately. Compare against persistence and source-forecast baselines; account for poll overlap.
6. Lock the selected clone or small supported ensemble before the next campaign. Report a campaign-level holdout score before adding that election to training for future runs.
7. During the live campaign, score new poll observations as a separate feedback stream. Do not restart parameter search on each poll; any weight update needs a predeclared, validated observation likelihood.

The campaign is the independent unit for claims about generalization. A campaign's repeated weekly polls help assess one episode but do not become independent elections. Terminal outcomes are delayed episode-level feedback; they score the whole predictive distribution and do not assign causal credit to individual events.

## 5. `obsv` null checks and sensitivity

The event-impact lookup requires event-vs-no-event paired runs. The A/A check is different: identical inputs on both arms should produce zero expected shift. Use A/A to detect pipeline drift when model, prompt, or aggregation changes; do not store it as a neutral event or subtract it from each impact cell.

Sensitivity runs use named ontology events and data-supported intensity ranges. Include no effect and plausible-to-stress-level conditions, then check direction, conservation, bounds, and transfer behavior. These checks test system response; they do not define likely event frequencies or replace historical validation.

## 6. Reproduction references

The current offline code and reports are listed in the [implementation guide](./implementation-and-historical-learning.md). Historical source files and licenses are in [`data/trajectories/historical/`](../../data/trajectories/historical/README.md). The [Jadot–Hamon case study](./jadot-withdrawal-case-study.html) shows how a published panel transition can inform one context-specific withdrawal transfer row without claiming that the observed movement is causal.

## 2027 impact response status

The [2027 runner](2027-conditional-run.md) uses provisional event rates and a synthetic impact library. Intensity weights remain scenario assumptions. See [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md) for the work needed on response quality, event coding and validation.
