# WCEP-only Option 1 experiment: conclusion

10 December 2026

## Conclusion

Keep the Gamma–Poisson baseline as the current default for predicting weekly WCEP France-candidate summary listings. Option 1 did not improve mean CRPS across the three scored elections: **1.4926 for Option 1 versus 1.4456 for the matched baseline**. Lower scores are better. Option 1 beat the baseline only on the 2017 window; it scored worse on 2012 and 2022. The full-prefix baseline averaged 1.4409.

This is a provisional source-process result. The target is WCEP listing activity, not every event that happened. The 2017 window was used during model development, and only three held-out election windows were scored. Keep Option 1 as a challenger; this experiment does not justify replacing the baseline or claiming general historical validity.

## Target and evaluation

The target is one row per France-candidate summary in the existing WCEP reconciliation queue, assigned to the week of its WCEP listing date. All 216 rows are counted, regardless of their separate occurrence-policy disposition: 31 in 2007, 51 in 2012, 47 in 2017, and 87 in 2022. This means a zero is a week with no candidate summary in this WCEP extraction, not a verified event-free week.

The comparison uses chronological training. 2007 is training only; the held-out windows are 2012, 2017, and 2022, each scored on weeks 1–19 after week 0 conditions history. Option 1 is adapted to the single total-count stream, so there is no cross-stream lag feature in this experiment.

| Held-out election | Baseline CRPS | Option 1 CRPS | Calendar-only CRPS |
| --- | ---: | ---: | ---: |
| 2012 | 1.1125 | 1.1314 | 1.1032 |
| 2017 | 1.2416 | 1.2052 | 1.2036 |
| 2022 | 1.9826 | 2.1413 | 2.1776 |
| Mean | 1.4456 | 1.4926 | 1.4948 |

The detailed fold scores and training parameters are in the [comparison output](../../data/trajectories/historical/events/completion/wcep-only-option1-comparison.json). The [weekly input series](../../data/trajectories/historical/events/completion/wcep-only-weekly-summary-counts.json) records the source rows and listing dates.

## Adjusted baseline parameter

Fit the baseline to the full 80-week WCEP series: 216 summary rows across four 20-week election windows. With the Jeffreys rate prior, the posterior is:

\[
\lambda_{\mathrm{WCEP}} \mid D \sim \operatorname{Gamma}(216.5, 80)
\]

using the **shape–rate** parameterization. Its posterior mean is **2.70625 WCEP summaries per week**; the maximum-likelihood rate is **2.7 per week**. For a one-week forecast, integrating over this rate gives a negative-binomial predictive distribution with shape 216.5 and success probability \(80/81\).

For a posterior-predictive 20-week path, draw \(\lambda_{\mathrm{WCEP}}\) once from this Gamma posterior and then draw each week’s WCEP summary count conditional on that shared rate. This parameter is only for the WCEP listing-count target. It does not replace the earlier 2017 annotation-based campaign/context rates.

The machine-readable parameter record is [wcep-only-baseline-parameters.json](../../data/trajectories/historical/events/completion/wcep-only-baseline-parameters.json). Rerun the comparison and parameter fit with `npm run data:compare-wcep-option1`.
