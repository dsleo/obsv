# Impact gain calibration check, 2026-12-18

Question: is the impact gain of 0.5 (least-squares fit on the 2022 backtest, v4) robust out of sample?

Method: observed = gain × predicted, least squares through the origin, pooled over 39 scored events (468 event-candidate cells). Script: [`scripts/trajectories/gain_loo_2022.py`](../../scripts/trajectories/gain_loo_2022.py). Output: [`gain-loo.json`](../../data/trajectories/historical/backtest-2022-v4/gain-loo.json).

## Results (all 39 events)

| Gain | In-sample MSE | Leave-one-event-out MSE |
|---|---|---|
| Fitted (0.513) | 0.349 | 0.352 |
| 1.0 | 0.368 | 0.368 |
| 0.5 (fixed) | 0.349 | 0.349 |

- Leave-one-event-out (LOO) gains: median 0.514, 5th–95th percentile 0.48–0.55 (range 0.45–0.57).
- Event bootstrap, 90% interval for the fitted gain: 0.31–0.74 (median 0.51).
- Excluding the Ukraine invasion (2022-02-24): fitted gain 0.48, LOO 5th–95th percentile 0.44–0.53, bootstrap 90% interval 0.28–0.71. LOO MSE 0.357 fitted, 0.375 at gain 1.0.

## Reading

- Out of sample, the fitted gain beats 1.0 (MSE 0.352 vs 0.368, about 4% lower). The LOO gains are tight, so the point estimate is stable.
- The 0.5 row is not an out-of-sample test. It is a rounding of the same data, so its MSE is in-sample and should not be compared directly with the LOO row.
- Ukraine moves the point estimate only from 0.51 to 0.48. Gain 0.5 stays inside the no-Ukraine LOO range.
- The 90% bootstrap interval is wide (0.31–0.74). The data support "roughly half", not a precise value.

## Caveats

- Only 39 events, and the 12 candidate cells within one event share its shock, so the effective sample is smaller than 468.
- Correlation between predicted and observed is 0.24. The gain fixes the size of effects, not their direction.
- The 2022 backtest is retrospective, and several events rest on search snippets (see [explorer note](explorer-fill-and-2022-backtest-2026-12-18.md)).

## Verdict

Gain 0.5 is defensible as an initial scale parameter. It is close to the out-of-sample fit, the LOO gains are stable, and it improves on gain 1.0. It is not a validated calibration: the interval runs from about 0.3 to 0.75, and it should not be presented as a precise estimate.
