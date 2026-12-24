# Posterior-predictive event simulation

The default event demo now uses the fitted Gamma–Poisson and Dirichlet–categorical arrival models. This propagates conditional parameter uncertainty from the incomplete 2017 annotations. It does not repair observation coverage or establish historical validation.

For **each simulated campaign path**, independently for campaign and planned arrivals:

1. Draw one weekly rate from its Gamma posterior.
2. Draw one type-probability vector from its Dirichlet posterior.
3. Keep that rate and type vector fixed throughout the path.
4. Each week, draw a Poisson request/arrival count using that rate, then categorical types using that vector. Campaign state and eligibility checks determine which requests become emitted events.

| Stream | Gamma posterior, shape/rate | Dirichlet posterior |
| --- | --- | --- |
| Campaign | Gamma(20.5, 20) | Observed counts + 10 for each of 12 declared types |
| Planned arrivals | Gamma(27.5, 20) | Observed counts + 2 for each of six declared types |

Gamma rate 20 is equivalent to scale 0.05. A sampled rate is already per week; it is not divided by 20 again. The exact Gamma parameters and Dirichlet concentration vectors are exposed in the [fitted profile](../../data/trajectories/historical/events/benchmark/france-2017-20-week-fitted-parameters.json).

The nominal posterior means remain 1.025 and 1.375 arrivals/week. The actual simulated rate and type vector vary across path seeds and appear in the demo's JSON output. Reusing the same seed reproduces the same parameter draws and event trace.

Holding the rate fixed for each path preserves shared uncertainty across its weeks. For 20 weeks of raw campaign requests, the posterior-predictive mean is 20.5 and variance is 41. Using the fixed mean rate instead would give Poisson mean and variance 20.5. Emitted-event counts additionally depend on state and eligibility.

Run the default posterior mode:

```sh
npm run demo:events -- --json --seed 7 --weeks 20
```

Run the explicit point-parameter comparison:

```sh
npm run demo:events -- --json --seed 7 --weeks 20 --parameter-mode point
```

Point-only configurations must explicitly request point mode; posterior mode requires the full fitted profile and never silently substitutes means. Profile loading remains at call time, or callers may inject a full profile into `run_demo`.

This change covers **arrival rates and type probabilities**. Legal-stage transitions retain their separately labeled exploratory point means, including the unsupported 0.30 appeal assumption. These draws represent uncertainty under the chosen annotation model, not independently established variation between real election campaigns.

The retrospective campaign emission diagnostic uses the same fitted-posterior loader and retains old point, fitted point and posterior-predictive comparisons. Its historical-data and opportunity limitations remain explicit. The [generated calibration status](../../data/trajectories/historical/events/benchmark/calibration-status.md) records the current default and validation status.

Verification: all **151 trajectory tests pass** ([test log](posterior-predictive-test-results.txt)), including seven posterior-sampling regressions for the two streams, per-path parameter retention, seeded reproducibility, explicit point mode, CLI behavior and predictive moments. The [path verification](posterior-predictive-verification.json) records an additional 200-path, 20-week check of both arrival streams.
