# Ensemble backtest on 2017 and 2022

`python3 -m scripts.trajectories.backtest_ensemble` runs withdrawals, drift and poll error from 15 weeks (2017) and 17 weeks (2022) before the first round and scores them against the results. Campaign event effects are not included: their [cells](two-round-exploratory-ensemble.md#event-effects) name 2027 candidates. Output: [`ensemble-backtest.json`](../../data/trajectories/historical/ensemble-backtest.json).

The start is the same recency-weighted poll average as in 2027, with drift counted from the polls' mean date. Each election uses first-round noise fitted on the **other** election; the runoff error uses both. The ballot roster and the left-right positions in the runoff model are set with hindsight. The transfer parameters come from the 2027 positions file, not from these elections, and no duel polls are used, so every runoff is the spatial model with the larger error.

## Results (2,000 draws each)

| | 2017 (from 8 Jan) | 2022 (from 12 Dec 2021) |
| --- | ---: | ---: |
| Candidates scored | 9 | 12 |
| Results inside the 50% range | 7 | 5 |
| Results inside the 90% range | 8 | 10 |
| Probability given to the actual finalists | 24% | 28% |
| Probability given to the actual winner | 28% | 57% |
| Mean CRPS, points (lower is better) | 1.75 | 2.90 |
| Repeating the starting polls, mean absolute error | 2.73 | 4.03 |

The last row is a weak benchmark: it carries no uncertainty.

The previous generator (Gaussian noise, narrative events) scored 1.76 and 2.93, and the plain 45-day poll average 1.75 and 2.97. The changes did not improve these two elections; two elections cannot tell such differences apart.

The table above excludes events: their cells name 2027 candidates. They are scored separately below.

## Events on past campaigns

`python3 -m scripts.trajectories.backtest_events` removes the names from the cells: for each event type, how much moves between the subject and abstention, or rivals near, mid or far on the left-right scale. It applies that rule to 55 dated events (27 from 2017, from the annotations; 28 from 2022, typed by hand from their titles) and compares with the same-pollster poll change across each. No model calls; the cells carry the [publics each event concerns](two-round-exploratory-ensemble.md#publics). Output: [`event-backtest.json`](../../data/trajectories/historical/event-backtest.json).

| | Both | 2017 | 2022 |
| --- | ---: | ---: | ---: |
| Events | 55 | 27 | 28 |
| Correlation, predicted and observed | 0.16 | 0.13 | 0.21 |
| Fitted gain | 0.65 | 0.63 | 0.67 |
| Mean squared error, no event effect | 0.632 | 0.930 | 0.387 |
| Mean squared error, fitted gain, leave one event out | 0.619 | 0.924 | 0.376 |
| Mean squared error, gain fitted on the other election | | 0.915 | 0.370 |

**The events do slightly better than assuming no effect**, by 2% over both elections. The 90% interval of the pooled gain is 0.32 to 1.06, and the ensemble uses 0.65. Targeting publics did not improve the fit (correlation 0.16 before and after); the gain rose because profiles outside them now react by half.

By type, on the candidate the event is about: visits (8 of 12 right sign), endorsements (7 of 9), proposals (6 of 7), statements (4 of 6) and the two legal events (2 of 2) have the sign the polls showed. Interviews showed no average movement.

### Checks on the gain

- **Shuffling dates:** giving each event another event's date (1,000 shuffles, within an election) reaches the fitted gain 0.3% of the time.
- **Nearby events share the same polls:** resampling blocks of 1 to 4 weeks instead of single events leaves the 90% interval at about 0.3 to 1.0.
- **A trivial rule**, the same amount for whoever the event is about, scores 0.6310 against 0.6192 for the cells and 0.6315 for no effect. The cells are better in 89% of resamples: not conclusive.

These were one-off checks (23 December 2026), not part of the script.

### This is not an independent test

The first version treated every proposal and statement as good news, got 1 of 13 right, and barely beat no effect (0.630 against 0.632). Badly received versions were added **after** seeing that, so the improvement is partly fitted to these events. The share of announcements received badly is an assumption:

| Share received badly | 0 | 0.25 | 0.5 | 0.75 | 1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fitted gain | 0.40 | 0.69 | 0.65 | 0.48 | 0.35 |
| Error, leave one event out | 0.631 | 0.623 | 0.619 | 0.620 | 0.621 |

The data rule out "never" more than they choose among the other values.

With an earlier generator, adding events or the [offline effect table](event-effect-table.md) changed CRPS by less than 0.03 points.

## Limits

- Two elections catch gross failures only.
- The drift uncertainty does most of the work.
- Lassalle and Asselineau have no poll average at the 2017 start and are not scored.
