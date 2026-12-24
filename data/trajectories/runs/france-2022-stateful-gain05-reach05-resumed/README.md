# Synthetic 2022 gain-0.5, reach-0.5 replay

This retrospective 44-event stateful panel replay used gain 0.5, seeded 50% persona exposure, and no withdrawals. It made 2,201 successful provider attempts. An independent cache-only replay gave 44 hits and identical event traces and poll scores. The cache and attempt audit are stored alongside the result.

Across 290 polls the replay MSE was 5.414, versus 5.770 for the unchanged starting poll and 0.893 for the latest earlier poll. Against the 2022 first-round result its candidate MSE was 18.538, versus 3.568 for the latest poll; both ranked the actual top two correctly. See `comparison.json` and `endpoint.json` for details.

These are synthetic retrospective results, not a forecast or a causal exposure estimate. Poll publication and fieldwork dates are unknown; provider knowledge of the historical outcome may influence responses. Exposure is independently seeded and assumed, not measured. The sample and bootstrap do not capture provider or campaign uncertainty.
