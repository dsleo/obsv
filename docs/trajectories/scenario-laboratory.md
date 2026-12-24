# Scenario laboratory

> **Retired from the site on 22 December 2026.** `/scenarios` no longer shows this lab or the recorded path; see [the two-round ensemble](two-round-exploratory-ensemble.md). The exporter and its data file remain.

> **Update, 18 December 2026.** The page data in `src/data/scenario-lab-2027.json` is now the current explorer run: 200-persona panel, impact gain 0.5, weekly persuasion retention 1.0 (no fading), context cap 0.55 with a sample floor of 4, 37 events, 0 unavailable responses. The fading sentence on the page was corrected to match. The body below describes the earlier frozen 16 December diagnostic and is kept as the record of that state. See [the filled path and calibration](explorer-fill-and-2022-backtest-2026-12-18.md) and [the session summary](session-summary-2026-12-18.md).

`/scenarios/` contains two clearly separated experiences:

1. A read-only view of one frozen 2027 stateful-panel diagnostic. It displays the fixed 15 December 2026 baseline, its two poll sources and the assumptions used to express shares on a registered-voter basis. It shows the generated hypothetical events, the declared 0%, 50% or 100% reach case, unavailable responses, and the same-path zero-persuasion comparison. Events and structural withdrawals are fictional; no allegation or forecast about any person is implied.
2. A separate fictional matrix sandbox with fictional candidates. Its user-entered transfers do not alter or reproduce the recorded 2027 path, and it makes no provider calls.

The 2027 panel uses 2,000 synthetic profiles weighted to resident-adult INSEE cells, not registered-voter weights. The 96.8% figure is supported-cell coverage within the source's France-hors-Mayotte adult target; it does not repair synthetic selection bias. Reach is an unmeasured sensitivity assumption. `other` includes valid votes outside the roster and unresolved/non-valid intentions; the baseline is not a directly measured registered-voter vector.

The frozen offline path uses seed 2027. At 50% and 100% reach, 38 of 44 events have unavailable ordinary responses. The interface suppresses all selected-path shares and differences from the **first week containing an unavailable response onward**, including subsequent structural events. The zero-persuasion comparator remains visible as a hypothetical path with ordinary persuasion suppressed, not as evidence that missing responses are zero. At 0% reach, ordinary responses are not needed because no persona is exposed; that does not establish a zero effect under exposure. The same full event path and baseline are required for all three cases and their comparators.

The public artifact [`scenario-lab-2027.json`](../../src/data/scenario-lab-2027.json) contains aggregate shares, event context and response status only. It contains no persona states, prompts, model output or credentials. The [exporter](../../scripts/trajectories/export_scenario_lab.py) verifies the paired and individual record hashes, replays both panel traces, checks weekly continuity and exact path/baseline/comparator equality, validates the reach cases and closed release flags, and then suppresses incomplete selected values. The exported record hashes and input hashes provide provenance; the saved static artifact is not a live forecast and does not update when inputs change.

To regenerate, run the three cases separately using the same frozen inputs and new output directories (the commands make **no live provider calls**):

```sh
npm run scenario:run-2027 -- --paths 1 --seed 2027 --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json --stateful-panel --panel data/trajectories/persona-panel/weighted-panel-2027-v1.json --exposure-plan data/trajectories/persona-panel/exposure-sensitivity-2027-v1.json --exposure-scenario none --allow-unavailable --output /tmp/lab-none
npm run scenario:run-2027 -- --paths 1 --seed 2027 --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json --stateful-panel --panel data/trajectories/persona-panel/weighted-panel-2027-v1.json --exposure-plan data/trajectories/persona-panel/exposure-sensitivity-2027-v1.json --exposure-scenario half --allow-unavailable --output /tmp/lab-half
npm run scenario:run-2027 -- --paths 1 --seed 2027 --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json --stateful-panel --panel data/trajectories/persona-panel/weighted-panel-2027-v1.json --exposure-plan data/trajectories/persona-panel/exposure-sensitivity-2027-v1.json --exposure-scenario full --allow-unavailable --output /tmp/lab-full
python3 -m scripts.trajectories.export_scenario_lab --none /tmp/lab-none --half /tmp/lab-half --full /tmp/lab-full --output src/data/scenario-lab-2027.json
```

Regeneration does not validate voter responses or open the release gate. New baseline, roster, event, panel or exposure artifacts require an explicit review of their provenance and claim boundary before a new public snapshot is used.
