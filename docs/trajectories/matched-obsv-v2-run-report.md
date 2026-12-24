# Matched OBSV v2 run report

**Current runtime update:** The v3 projection experiment described below has been superseded. Current v4 paths use aggregate mean responses, reject projection and fail closed for absent reviewed actor/target context. Neither matched library contains such bindings. See the [external review handoff](external-review-handoff.md).

## Result

The 75 modeled event/intensity cells completed. The near-universal identity seen in v1 is reduced, but the new estimates remain small and variable. This run does not establish that the estimates measure real voter reactions.

The batch contains 25 event types at three intensities, a global discovery sample and six age-band samples, with 24 synthetic personas per scope and three repetitions. Zero controls and structural transfer cases required no model calls. The final run logged 1,612 completed requests, including 37 beyond the nominal 1,575. An earlier interrupted attempt completed 24 requests whose results were discarded.

## Raw results

Total variation is half the sum of absolute candidate and abstention share differences. An aggregate is classified as identical when its total variation is at most 1e-8. Values below are percentage points of total variation.

| Global intensity | Identical cells | Cells at or above 0.5 pp | Mean movement |
|---|---:|---:|---:|
| Ordinary | 11 / 25 | 1 / 25 | 0.083 pp |
| High | 5 / 25 | 4 / 25 | 0.217 pp |
| Extreme | 6 / 25 | 4 / 25 | 0.250 pp |
| All | 22 / 75 | 9 / 75 | 0.183 pp |

The previous global batch had 74 / 75 identical aggregate cells and mean movement of 0.037 pp. The prompts, samples, stimuli and repetition counts differ, so this comparison cannot isolate the cause of the improvement.

Across the six age bands, 85 / 450 aggregate cells were identical. Including global, 107 / 525 were identical and 64 / 525 reached 0.5 pp. Results are exploratory synthetic estimates and the scopes are not nationally weighted.

## Stability and constraints

Eight of 25 global event groups violated nondecreasing raw movement. Across global and age-band scopes, 79 of 175 groups violated it. The optional constrained artifact adjusts 14 global intensity cells and 135 age-band intensity cells. Its largest global magnitude adjustment is 0.151 pp.

Mean disagreement between pairs of global repetition-level delta vectors was 0.184 pp in total variation, similar in size to the mean raw effect of 0.183 pp. The supplied baseline and model-generated no-event controls also differ. Across matched levels, mean control drift was 0.013 pp per global persona comparison. Independent A/A calls are still needed to characterize false movement.

## Runtime smoke test

Both new artifacts pass precompute validation and cover the 112 inventory cells, with 12 structural cells handled separately. The 2027 path smoke tests failed the runtime coverage gate with 22 unavailable impacts for the raw artifact and 21 for the constrained artifact. The current policy does not supply an inactive-candidate projection, and nonzero deltas involving inactive candidates are rejected by lookup. A reviewed projection policy is needed before using these artifacts for full path runs. No new 2027 path ensemble was produced.

Both artifacts retain `releaseReady: false`. Anonymous public-awareness scenarios and synthetic responses cannot establish candidate-specific causal effects.

The historical v3 experiment used the [roster conditioning policy](impact-roster-conditioning.md); it is no longer used in v4. The source libraries remain unchanged.

## Files

- [Paired v2 batch](../../data/trajectories/impact-library/paired-opinion-batch-matched-v2.json)
- [Raw audit](../../data/trajectories/impact-library/impact-audit-matched-v2.json)
- [Raw precompute](../../data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json)
- [Constrained precompute](../../data/trajectories/impact-library/precomputed-impact-matched-monotonic-v2.json)
- [Protocol](matched-obsv-response-protocol.md)
