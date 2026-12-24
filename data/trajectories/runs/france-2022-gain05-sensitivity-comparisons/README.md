# 2022 gain-0.5 synthetic sensitivity

These are retrospective stateful panel runs using the same 44 dated historical events, 200 synthetic personas, poll inputs, and gain 0.5. Each event response is conditional on the evolving synthetic state. Provider outputs are independently generated after paths diverge; differences between scenarios therefore include response-draw variation. They are not causal estimates, forecasts, or validation of voter behavior. Gain 0.5 was selected using isolated-event analysis of the same campaign.

| Scenario | Poll MSE, 290 polls | First-round candidate MSE |
|---|---:|---:|
| Gain 1, full reach, earlier run | 5.833 | 9.476 |
| Gain 0.5, full reach | 5.295 | 15.169 |
| Gain 0.5, full reach, independent response repeat | 5.407 | 15.175 |
| Gain 0.5, 50% seeded reach | 5.414 | 18.538 |
| No change from starting poll | 5.770 | — |
| Latest earlier poll | 0.893 | 3.568 |

The paired poll-date bootstrap for reach-0.5 minus full-reach MSE is −0.018 to +0.252. It summarizes sampled poll dates only; it does not capture uncertainty across response draws or campaigns. The independent same-configuration repeat differs by +0.112 MSE, nearly as much as the reach comparison's +0.119, illustrating why the latter must not be interpreted as a clean reach effect. Two response draws are not enough to estimate a model-variation distribution.

## Hypothetical transfer branches

The two `withdrawal-*.json` comparisons assume Yannick Jadot withdraws on 20 March 2022. This did not occur in the modeled historical campaign. One sends all his synthetic support to abstention; the other sends it to Jean-Luc Mélenchon. They are extreme illustrative inputs, not estimated transfer rates or political claims. Both reuse the same 35 cached prior event responses as the full-reach gain-0.5 run and generate nine new responses after the paths diverge. Candidate choices remain in the provider prompt after withdrawal, and later mass allocated to the withdrawn choice is routed by the transfer rule.

Compared with no withdrawal, the last-event expressed share of Jadot falls 8.299 points in both branches. The Mélenchon-transfer branch gains him 8.364 points; the abstention-transfer branch changes other expressed shares through the denominator and subsequent synthetic responses. Poll MSEs of 5.754 and 6.307 are descriptive comparisons to the historical polls, not measures of counterfactual accuracy.

Each completed gain-0.5, reach, repeat and transfer run has a saved response cache and audit in its run directory. Each was verified by a 44-hit cache-only replay. The three full new provider runs used 2,200, 2,201 and 2,201 attempts; each transfer branch made 450 additional attempts after its cached prefix. Their audits recorded approximately 18.83 million tokens in total. Earlier attempts lost during the interruption are not included. Costs are not estimated here.

Machine-readable comparisons were generated with `python3 -m scripts.trajectories.compare_stateful_scenarios REFERENCE.json CANDIDATE.json --output NEW.json`. The comparator checks input hashes, event paths and poll-row alignment. Archived poll dates do not establish publication or fieldwork availability; the provider may know the 2022 outcome.
