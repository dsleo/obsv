# First-round opinion uncertainty

`scripts/trajectories/first_round_noise.py` adds two things to a weekly
first-round path: drift that accumulates from week to week, and one final
polling error on election day. It is a rough empirical spread fitted on two
elections, not a validated forecast error.

```bash
python3 -m scripts.trajectories.first_round_noise        # refit, rewrite config, print checks
python3 -m unittest tests.trajectories.test_first_round_noise
```

```python
config = json.loads(Path("configs/trajectories/first-round-noise.json").read_text())
path, election_day = apply_noise(weekly, config["pooled"], seed)
# 2022 backtest without look-ahead: config["elections"]["2017"] (and the reverse)
```

## Method

- Tails are Student-t. Degrees of freedom are fitted by likelihood (pooled: 5 for
  drift, 10 for final error). A candidate draws one volatility factor for the
  whole campaign, so a surge or collapse persists. Variance is unchanged.
- Bloc correlation was measured and not added: candidates of the same political
  family move slightly against each other (about -0.05 above the renormalisation
  baseline for drift), not together.
- Abstention is not varied: it scales all candidates equally, so it cannot change
  finalists or winners.
- Each candidate's share **among candidates** gets an independent shock
  on the log scale, then shares are renormalised. Abstention, `other` and the
  candidates' total are unchanged; a candidate at 0 stays at 0.
- The log standard deviation is `scale × share^-exponent`, so small candidates
  move more in relative terms. Shares are floored at 0.5% in this formula.
- Drift is a random walk. The first input week already carries one week of it.
- Both pairs of parameters are Gaussian maximum likelihood, correcting to first
  order for the effect of renormalisation.

Data preparation:

- Polls are averaged per pollster, then across pollsters, by week before the
  first round, over final-ballot candidates only.
- Rows naming Hollande, Juppé, Sarkozy, Valls or Bertrand are dropped, as are
  rows missing a main nominee (the lists are in the module). This leaves 2017
  with week 20, then weeks 15 to 0; 2022 with weeks 33 to 0, with a few gaps.
- Drift is fitted on 4-week changes, because one-week changes are inflated by
  sampling noise.
- Final error is the actual result against the last week's poll average.

## Fitted values and coverage

Run the command above; the values are in
[`first-round-noise.json`](../../configs/trajectories/first-round-noise.json). With
pooled values, 17 weeks of drift plus final error put 6 of 9 (2017) and 4 of 12
(2022) actual results inside the simulated 50% range, and 9 of 9 and 10 of 12
inside the 90% range. Heavier tails did not improve coverage: the 50% ranges got
slightly narrower.

## Limits

- Two elections. Candidates within one election move against each other, so the
  observations are far from independent and the counts above are weak evidence.
- Pooled drift is weighted by observation, so 2022 counts about three times as
  much as 2017.
- There is no momentum, and no correlation between candidates.
- Historical poll movement already contains the effects of campaign events,
  including Bayrou's 2017 withdrawal. A simulation that also applies event
  persuasion or withdrawals would count some movement twice.
- The final error is measured from the last week of polls, so it includes a few
  days of late movement. It is house-average error, not one pollster's.
- There is no separate error on the starting point, and none on abstention.
- Applying 2027 drift from a registered baseline that is not a current poll
  average is outside what was fitted here.
