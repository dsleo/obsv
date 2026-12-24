# Context-share cap review (2026-12-18)

Question: is `UNTARGETED_CONTEXT_SHARE_CAP = 0.55` (`scripts/trajectories/policy_2027.py:23`) the right cap on untargeted context events among applied events?

## Sources checked

- `data/trajectories/historical/events/benchmark/france-2017-20-week-fitted-parameters.json`: `planned_sequence_arrivals` type counts are context:economy 1, institutional 8, justice 4, security 8, social 5, judicial_matter_opened 1 (27 planned arrivals). `campaign_dependent` has 20. Accepted total 49, with 2 legal follow-ups excluded from the arrival rate.
- `france-2017-20-week-count-fit-diagnostic.json` and `historical-2017-20-week-generator-likelihood.json`: same labels and counts. This is the same data, not an independent source.
- `france-2017-20-week-weekly-canonical-counts.csv`: per-week `context_lower_bound` and `canonical_total_lower_bound`.
- `data/trajectories/historical/events/annotations/occurrences.json` (49 selected occurrences): context occurrences have empty `actorIds` and `targetIds`. Counting untargeted events by that flag gives 25 of 49 (0.51). The fit has context:justice 4 but only 3 justice_context occurrences, so one judicial occurrence with an actor is counted as context in the fit.
- `backtest-2022/events-2022-v4.json`: 46 items with no type field, and no context categories. Six have empty `actors` (0.13), but these are mostly draft and control entries. Not comparable, so not usable as a second source.
- `france-2017-option1-comparison.json`: the 1.27 mean is an Option 1 count-regression output (total stream), not a context rate.

## Findings

1. **Provenance comment is off by one.** The policy comment says "26 of 47 ... context:* and judicial_matter_opened". The 26 is context:* only. With judicial it would be 27 of 47 (0.57). 26/47 is a valid arrival ratio (47 excludes the 2 follow-ups), but the weekly CSV and explorer use 49 applied events, so 26/49 is the consistent denominator.
2. **The "~1.27 context/week" in the comment is unsupported.** It appears to come from the Option 1 total-stream mean, not a context rate.
3. **Pooled share, several definitions:** 26/49 = 0.531 (label, full window); 25/49 = 0.510 (actor-flag); 23/43 = 0.535 (weeks 0-16, matching the 17-week 2027 window).
4. **Strongly non-stationary.** Weeks 0-9: 13/17 = 0.76. Weeks 10-19: 13/32 = 0.41. Per-week shares swing between 0 and 1 (17 non-zero weeks, mean 0.62, sd 0.30). Early pre-campaign weeks are context-heavy.

## Recommendation

Keep **0.55**, but correct the provenance comment to say: pooled 2017 share 0.53 (26/49, label-based), range 0.51-0.55 across definitions, and not stationary.

Reason: 0.55 sits just above the pooled central estimate, so it works as a ceiling that rarely binds on average and still blocks context-dominated weeks. A value of 0.53 would bind about half the time, which would clip normal weeks.

Confidence: **low-moderate (about 55%)**. The estimate rests on 49 annotations that are an incomplete lower bound with no verified zero weeks, a single campaign, and no independent second source. Revisit if complete coverage lands, or switch to a time-varying cap if the early-campaign spike matters for 2027 paths.
