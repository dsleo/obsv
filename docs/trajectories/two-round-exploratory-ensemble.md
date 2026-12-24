# Exploratory two-round ensemble

The scenarios page uses 2,000 2027 model draws and a separate 1,000-draw seed range to check Monte Carlo stability. It is **not an election forecast**; `releaseReady` is false. The only outside check is a [backtest on 2017 and 2022](ensemble-backtest.md).

## Reproduce

```sh
npm run data:collect                                  # refresh data/incoming/sondax.csv
python3 -m scripts.trajectories.poll_inputs_2027      # poll averages, line-ups, duel drift, transfer fit
python3 -m scripts.trajectories.first_round_noise     # only to refit the first-round noise
npm run scenario:two-round                            # a few minutes, no model calls
```

The deploy workflow runs the second and fourth steps on every build. If they fail, nothing is deployed: the site keeps its last figures and the run is red. Two cases need a person: someone without a position polling at 5% or more, and the last forecast, which must be committed before the first round (the model does not cover the campaign between the rounds). Scheduled deploys stop on the eve and day of each round. Each run writes a summary to `data/trajectories/snapshots/<polls as of>.json`. CI keeps its copy as a 90-day artifact only; a permanent archive means committing the file.

## What is simulated

- **Start:** the Monday after the latest poll, up to the first round.
- **Poll average:** a poll loses half its weight every 7 days; a pollster counts as much as its freshest poll; 45-day window (106 for duels). In the 2017 and 2022 polls, a shorter half-life always predicted later polls better, 1 to 14 and 22 to 35 days ahead (error in points 22 to 35 days ahead, 2017 / 2022: 3 days 2.65 / 1.80, 7 days 2.72 / 1.83, 14 days 2.80 / 1.88, no weighting 2.95 / 1.98). 7 rather than 3 because each 2027 line-up has few polls. The page shows the result at 3, 14 and 28 days.
- **Age of the polls:** drift runs from the polls' mean date, per line-up and per duel, not from the start date.
- **Line-ups:** polls disagree on who stands among Attal, Philippe, Retailleau and Lisnard. Each combination tested in at least 4 configurations by 2 pollsters is a line-up, with its own poll averages. Line-ups get equal weight (a judgment) and the page shows each one. Other candidacies, including a left alliance, are not varied: polls do not test them enough.
- **Events:** the controlled generator (`coupled_demo` with the `policy_2027` rules) draws dated visits, proposals, statements, interviews, endorsements, agreements, legal steps, debates and context events, with an intensity each. Withdrawals and Jordan Bardella taking Marine Le Pen's ballot slot come from a judgment table (`ExitAssumptions`) scaled to the weeks left.
- **Event effects:** precomputed, see below.
- **First round:** weekly drift plus one final polling error, Student-t tails ([method](first-round-uncertainty.md)).

The two highest candidates qualify.

## Event effects

[`generate-event-cells.ts`](../../scripts/trajectories/generate-event-cells.ts) asks each of the 200 personas of the frozen panel how they react to each event **naming the candidate**, as one bounded vote transfer (`simplex-transfer`): 13 event kinds × 12 candidates plus Bardella, badly received versions of proposals and statements, and five context events, each at **three intensities with their own wording**, and three neutral controls. The result is [`event-cells-2027-v1.json`](../../configs/trajectories/event-cells-2027-v1.json). The ensemble reads it and makes no model calls.

[`event_cells.py`](../../scripts/trajectories/event_cells.py) applies it through the persona panel of the coupled simulation:

- personas are grouped into five **age bands**, raked so that together they match the line-up's starting shares;
- a cell becomes, per band, the fraction of each choice's voters who move to each other choice, **minus the average of the neutral controls**;
- the three levels of one event are held **monotone** (a stronger one never moves less, by the bounded isotonic fit of [`monotonic_response.py`](../../scripts/trajectories/monotonic_response.py), per age band). Before the fit, 151 of 174 events (87%) were already monotone in national terms, above the 80% gate of the [rank-signal rules](../rank-signal-rules.md); the number of adjusted band cells is in the output provenance;
- nothing moves to or from a candidate who is not standing;
- a proposal or statement has a badly received version of its cell; each occurrence draws which one applies, with **even odds** (an assumption, see the [sensitivity](ensemble-backtest.md#events-on-past-campaigns));
- the effect is multiplied by **0.65**, fitted on [past campaign events](ensemble-backtest.md#events-on-past-campaigns); zero-intensity events move nothing;
- context news repeats within a campaign, so the k-th story of one kind counts **1/√k** as much (a fourth counts half). An assumption: no past data set its strength, and the gain fit is unaffected because it scores single events. On 1,000 campaigns per setting (seeds 310000 to 310999, 200 overlap seeds, 24 December 2026), Le Pen won 70.6% with no discount, 69.6% with 1/√k and 68.9% with 1/k.

### Publics

[`generate-event-targeting.ts`](../../scripts/trajectories/generate-event-targeting.ts) runs OBSV's targeting step ([`pipeline.ts`](../../pipeline/radar/pipeline.ts)) once per event, on its ordinary sentence: a model proposes publics as filters on age, sex, education, occupation, household and density, and the filters are matched to the 200 personas. The site names each public from its filter alone, because the model's own titles claimed political leanings the filter cannot know. 273 calls (some on stronger wordings, then unused). Result: [`event-targeting-2027-v1.json`](../../configs/trajectories/event-targeting-2027-v1.json). The publics of an event react in full, everyone else by **half**; an event with no usable group reaches everyone.

The half is an assumption that past campaigns cannot test, because the gain is refitted to it. The personas themselves answered much alike inside and outside the named publics: before this weighting, the candidate concerned moved 0.97 points inside against 0.88 outside. So which groups carry an event comes mostly from the targeting step, not from the persona reactions.

### Not counting movement twice

- **Turnout:** the starting abstention is an election-day assumption, so the average mobilisation of a simulated campaign is removed week by week. Only departures from it remain.
- **Drift:** first-round noise was fitted on past polls that moved with their campaigns' events, so it is shrunk by the variance the events add.

Both are measured on 400 separate seeds (each simulated with and without events) before the draws, and recorded in the provenance.

### Open issues

- **Average tilt:** events do not cancel out. Over 280 campaigns with and without them (seeds 310000 to 310279, before noise), the first-round share moves by −1.33 points for Lisnard, −0.85 for Philippe, −0.42 for Mélenchon and +0.36 for Le Pen (standard error under 0.1). Without events Le Pen wins 65% of campaigns instead of 70%. No past data confirm this tilt.
- **Announcements:** nothing generates their content, so which ones land badly is a seeded draw.
- **Debates:** the participant judged most convincing and the one in difficulty are drawn at random, whatever their size or past form. Who wins a debate is not modelled.
- **Accuracy:** not demonstrated; see the backtest.
- **Appeals** have no consistent direction: for 9 of 13 candidates the sign changes between intensity levels.
- **Small candidates** gain nearly as many points from a favourable event as large ones, while losses grow with size. With even odds, an average announcement therefore costs the largest candidates a little and helps the smallest.
- A **court decision** moves slightly less than a charge for some candidates at the ordinary level, whose wording says the candidate appeals and stays in the race.

Regenerate with (resumable, one checkpoint per cell; run a second time with `OBSV_ROSTER_JSON` naming the `le-pen` slot "Jordan Bardella" for the replacement cells):

```sh
OBSV_PROVIDER_ATTEMPT_LIMIT=30000 OBSV_PROVIDER_AUDIT_PATH=<run>/provider-attempts.jsonl \
node --env-file-if-exists=.env --env-file-if-exists=.env.local --import tsx scripts/trajectories/generate-event-cells.ts
```

The committed cells took about 30,550 requests to `gpt-6-luna` (87M input and 6.2M output tokens).

The older type-keyed impact library (`data/trajectories/impact-library/`) is not used here: its cells are anonymous and have no event context, so the simulation never matched them to a generated event.

## Runoff

- **Polled duels:** the duel poll average is the level; the model supplies only movement from the starting point.
- **Unpolled duels** (including every Bardella duel): the spatial model, whose distance scale and eliminated-voter turnout are fitted to the polled duels. Candidate positions, finalist retention (90%) and cross-vote (5%) remain judgments.
- **Error:** the election-eve miss in 2017 and 2022, plus drift for the weeks left, estimated from how 2027 duel polls have moved so far. That history is under a year and pre-campaign, so it probably understates campaign movement. Unpolled duels add the model's misfit on polled ones.
- First-round abstainers and the "other" group are excluded.

A duel's win rates are conditional on both qualifying, so they can differ from today's duel poll.

## Reading the numbers

Each draw has equal weight. A duel's frequency is its share of all draws. A path family groups finalist pair, winner and presence of a withdrawal. A family never drawn is not proven impossible. The second seed range measures sampling noise only.

`data/trajectories/runs/fr-2027-two-round-exploratory-v2` and `-v3` record earlier generators.

## 2017 and 2022

```sh
python3 -m scripts.trajectories.historical_ensemble
```

The same experiment run from about 17 weeks before each past first round, writing `src/data/scenario-ensemble-2017.json` and `-2022.json` (2,000 draws and a 1,000-draw check each, no model calls). Differences from 2027:

- The 2027 event cells name 2027 candidates, so events move votes through the name-free rule that `backtest_events.py` derives from them (event type and left-right distance), at the same three intensities. One electorate, no age bands.
- One ballot (the candidates polled at the starting date) with their poll average; noise fitted on the other election; no duel polls.
- Debates and withdrawal odds sit at the same distance from the first round as in 2027. No replacement candidate.

The ballot and candidate positions are set knowing what happened, and the event size (gain) was calibrated on these two elections. This is not an out-of-sample test; that is what the [backtest](ensemble-backtest.md) is for, and it runs without events.

## Withdrawals

A candidate who drops out no longer has their voters split in proportion to everyone's share. Each remaining candidate receives them in proportion to share × exp(−left-right distance / 0.82), and 8.9% stop expressing a vote ([`withdrawal_transfer.py`](../../scripts/trajectories/withdrawal_transfer.py)). Both numbers are fitted to the second-choice table of undecided voters in Ipsos/Cevipof wave 8, 21–24 March 2022 ([`withdrawal-transfer.json`](../../configs/trajectories/withdrawal-transfer.json)): mean gap 2.9 points per cell, against 6.8 when ideology is ignored. Limits: one table, from 2022; voters certain to vote, so abstention is probably understated; the December 2026 wave of the same panel publishes no equivalent. Fitting and testing on 2022 is in-sample.

**Editing the transfers on the page.** `runoff_ensemble.py` and `historical_ensemble.py` also write `src/data/scenario-draws-<year>.json`: election-day shares, drawn withdrawals and runoff error for each of the 2,000 campaigns. `/scenarios/trajectoires` loads it when the panel is opened and [`recompute.ts`](../../src/components/trajectories/recompute.ts) redoes both rounds in the browser. With no edit it reproduces the published duels and winners exactly (tested). After an edit, events are not replayed.

**Declared withdrawals.** `WITHDRAWN` in `runoff_ensemble.py` takes a candidate off the 2027 ballot and redistributes their polled share by the same rule (Marine Tondelier, 13 December 2026).

## Judicial affairs (campaign timing)

The weekly odds of moving between stages come from a single 2017 case, Fillon's. The cases are simulated for a drawn candidate, but the published files name nobody and give no effect (`UNNAMED` in `runoff_ensemble.py`), since the effect would reveal who it was.

One matter per candidate and per campaign. Assumed minimum delays: 2 weeks from opening to investigation, 3 more to a charge, 12 from opening to a judgment, 1 to an appeal (`MIN_WEEKS` in [`scheduled_sequences.py`](../../scripts/trajectories/scheduled_sequences.py)). An appeal moves no votes. These are judgments, not fits.
