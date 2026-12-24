# Historical pilot data

This pilot uses the year-specific `prevision-YYYY.json` files published by
[D'après les sondages](https://dapreslessondages.fr/donnees/). The files contain
poll hypotheses, candidate lineup, field dates, campaign event chronology (when
available), election results, upstream source, and license.

| File | Polls | Listed events | Upstream source | License |
|---|---:|---:|---|---|
| `prevision-2017.json` | 188 | 15 | Depuis1958 / contributors | CC BY-SA 3.0 FR |
| `prevision-2022.json` | 471 | 0 | NSPPolls | MIT |

D'après les sondages' own `LICENCES.md` is included verbatim. Poll data are
harmonized secondary-source records; preserve their source and license if
redistributing derivatives. The 2022 file's empty event list means it cannot
support event-rate estimation for that campaign. The 2017 chronology is a small,
curated list, not a complete census of newsworthy occurrences. Neither file
provides causal labels for poll changes.

## What the pilot can test

The included analysis groups consecutive polls only when pollster and exact
candidate lineup match, then scores a zero-change persistence forecast. This
quantifies poll-to-poll variation, including measurement error. It is not a
measurement of latent voter movement or of event impact. Election results are
retained in source files but not used to tune parameters in this first diagnostic.

Run `python3 -m scripts.trajectories.historical_report` to regenerate
[`pilot-report.json`](./pilot-report.json). The method, findings, and limits are
summarized in [the implementation review](../../../docs/trajectories/implementation-and-historical-learning.md).
The report also scores the source's archived weekly winner forecasts against
the final runoff winner, plus its first-round share intervals against official
results. These are source-forecast baselines: repeated weekly snapshots belong
to one election episode. Interval coverage/MAE use only final-ballot candidates
represented in each snapshot; the report also states what fraction of the full
ballot was represented. The interval summaries do not specify nominal coverage.

A separate [2017 Jadot–Hamon withdrawal case study](../../../docs/trajectories/jadot-withdrawal-case-study.html)
uses an Ipsos/CEVIPOF panel report to show stated intention transitions among
prior Jadot supporters. The extracted row and source metadata are in
[`jadot-withdrawal-transition.json`](./jadot-withdrawal-transition.json).
It is a context-specific descriptive transition, not a causal estimate of
withdrawal alone.

## Fetch / refresh

The files were downloaded from:

- `https://dapreslessondages.fr/donnees/prevision-2017.json`
- `https://dapreslessondages.fr/donnees/prevision-2022.json`
- `https://dapreslessondages.fr/donnees/LICENCES.md`

The local copies record upstream `source` and `licence` fields. Refresh them only
as an intentional data update, then re-run the historical report.

## Broader historical event collection

The [historical event discovery corpus](events/README.md) adds WCEP source
records across eight campaigns, a BnF electoral website catalogue and GDELT
archive probes. These records are unreviewed and excluded from event-rate fitting.
The [source comparison and pipeline review](../../../docs/trajectories/historical-event-dataset-review.md)
explains the remaining observation, annotation and calibration work.
