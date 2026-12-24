# Fading calibration from the 2022 backtest (2026-12-18)

Script: `scripts/trajectories/fading_windows_2022.py`
Output: `data/trajectories/historical/backtest-2022-v4/fading-windows.json`

## Method

- For each of the 39 scored 2022 events, the observed same-pollster change is measured in four windows after the event: days 2-8, 9-15, 16-29, 30-56. Pairing and the before-poll rule reuse `poll_pairs` and `observed` from `backtest_2022_events.py`.
- Predicted values are `predictedFullReach` from `backtest-2022-v4/summary.json`.
- Slope is observed on predicted through the origin, pooled over the 12 roster candidates. Intervals are 90% event-level bootstrap intervals (2000 draws, seed 2022).
- Retention is the later-window slope divided by the days 2-8 slope, with a joint bootstrap interval.

## Result

**The pre-registered rule leaves one qualifying event**: 2022-04-05 ("Cinq candidats interrogés sur France 2"). Every other scored event has another scored event within 56 days. Its days 2-8 window has 7 poll pairs, and its later windows have none because the poll archive ends on 2022-04-08. Slopes and retention cannot be estimated from the primary sample. The days 2-8 point slope for this single event is -4.53, which is not informative.

Sensitivity, confounded (all 39 scored events, for comparison only):

| Window | Events with polls | Slope | 90% interval |
|---|---|---|---|
| days 2-8 | 39 | 0.51 | 0.31 to 0.74 |
| days 9-15 | 34 | 0.73 | 0.33 to 1.02 |
| days 16-29 | 28 | 1.18 | 0.50 to 1.65 |
| days 30-56 | 18 | 0.44 | -1.09 to 2.00 |

Retention vs days 2-8: 1.43 (0.57 to 2.47) for days 9-15, 2.29 (0.95 to 3.95) for days 16-29, 0.87 (-2.82 to 3.70) for days 30-56.

The days 2-8 point slope matches the existing summary (0.513). Its interval (0.31 to 0.74) differs slightly from the summary's (0.31 to 0.75) because the bootstrap draws differ.

## Caveats

- The primary rule cannot be satisfied by the 2022 data. Events come roughly every 2-3 days, and the archive ends 2022-04-08.
- The sensitivity estimates mix in the events they are meant to exclude. The later windows contain later events' effects, so they say nothing about fading.
- Poll changes contain every concurrent cause. The archive has one date per poll, with no fieldwork window.
- The model was trained after 2022 and knows the outcome.

## Recommendation

Keep retention at 1.0 in the explorer, and label it as an untested assumption, not a calibrated value. The 2022 data gives no evidence of fading, but it also cannot show that effects persist. A test needs events separated by at least 56 days, or a poll archive that runs well past the last event. Until then, the explorer could show a sensitivity range (for example 0.5 to 1.0) rather than a single value.
