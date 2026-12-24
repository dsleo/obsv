# Offline event-effect table (v1)

**Verdict: do not switch this on in the published ensemble.** The data are too thin, come almost entirely from one simulated path, and on the 2022 events that can be typed the table does no better than predicting no change. It is usable as a labelled sensitivity run.

No model or API calls are made. Everything is read from responses already on disk.

- Table: [`event-effect-table-v1.json`](../../configs/trajectories/event-effect-table-v1.json)
- Code: [`effect_table.py`](../../scripts/trajectories/effect_table.py)
- Rebuild, evaluate and measure accumulation: `python3 -m scripts.trajectories.effect_table` (`--report-only` keeps the existing table)

The 11 input files are explorer and v1-grid `path-*.json.gz` records. They are **not tracked by git**, so only a checkout that has them can rebuild the table. Their SHA-256 hashes are in the table.

## What goes in

| Source | Used | Why |
| --- | --- | --- |
| Full-reach stateful panel responses (explorer and v1 grid) | Yes | Event type, intensity, actors and targets are known, and the prompt named them |
| Half-reach and zero-reach cases | No | Partial reach samples other personas; zero reach has no response |
| Zero-intensity events | No | A declared identity, not a response |
| Impact library (112 cells) | No | Its stimuli name no candidate ("A prosecutor formally issues a charge…"), so actor and target are undefined. Its candidate movements cannot be assigned to a role without guessing |
| 2022 backtest responses | No | No intensity and no abstention. Kept for evaluation |

Each effect is the change in registered-voter share at full reach and gain 1, summed by role: actor, target, rivals (all other candidates) and abstention. Reruns of the same event are averaged and counted once. A cell is pulled towards its type's pooled value, and the type towards zero, with weight n / (n + 5). The spread is divided by n + 5 as well, so sparse cells are also quiet.

## Coverage

44 distinct events, in 17 cells covering 15 of the 28 event types. Points are shrunk values at gain 1; the default gain of 0.5 halves them.

| Type | Intensity | n | Actor | Target | Rivals | Abstention |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| context:security | ordinary | 15 | 0 | 0 | +0.38 | −0.38 |
| context:institutional | ordinary | 5 | 0 | 0 | +0.03 | −0.03 |
| context:justice | ordinary | 3 | 0 | 0 | +0.06 | −0.06 |
| endorsement | ordinary | 3 | −0.12 | +0.19 | −0.02 | −0.05 |
| endorsement | high | 1 | −0.10 | +0.13 | −0.01 | −0.02 |
| proposal | ordinary | 2 | +0.10 | 0 | −0.03 | −0.07 |
| judicial_matter_opened | ordinary | 2 | −0.08 | 0 | 0 | +0.08 |
| context:economy | ordinary | 2 | 0 | 0 | +0.09 | −0.09 |
| context:social | ordinary | 2 | 0 | 0 | +0.02 | −0.02 |
| agreement_ratified | ordinary | 2 | −0.01 | −0.02 | 0 | +0.03 |
| campaign_visit | high | 1 | +0.14 | 0 | −0.01 | −0.13 |
| debate | ordinary | 1 | +0.10 | 0 | 0 | −0.11 |
| campaign_interview | high | 1 | +0.06 | 0 | 0 | −0.06 |
| campaign_interview | ordinary | 1 | +0.04 | 0 | 0 | −0.04 |
| statement | ordinary | 1 | +0.04 | 0 | 0 | −0.03 |
| investigation_opened | ordinary | 1 | −0.03 | 0 | 0 | +0.03 |
| decision_issued | ordinary | 1 | +0.01 | 0 | 0 | −0.01 |

**No data (13 types):** withdrawal, withdrawal_with_endorsement, disqualification, disqualification_permitted, inquiry_opened, candidacy, non_candidacy, primary_candidacy, primary_result, judicial, charge_issued, appeal_filed and bare `context`. No cell has `extreme` intensity. Events without a cell have no effect; `unknown_events()` counts them.

Limits of the source data:

- Nearly all events come from seed 2027, where Le Pen is withdrawn in the second week. There is almost nothing on how responses look with the front-runner in the race.
- Reruns and near-identical prompts (15 security bulletins) are not independent samples. The n column overstates the evidence.
- The prompts carry only the event type, candidate IDs and a few structured fields. These are synthetic responses, not measured voter effects.
- Context events move only turnout: candidates gain or lose in proportion, so valid-vote shares and runoff ranking do not change.

## Accumulated effect over a 17-week path

Measured on the 3,000 stored paths of the two-round ensemble (29.7 events per path), starting from each path's final shares, gain 0.5. Those records dropped intensity, so it is redrawn from the generator's policy weights. 29.5% of events have no cell and 5.0% are zero intensity.

| | Mean effects | With spread |
| --- | ---: | ---: |
| Largest share change on a path, median | 0.72 pt | 0.72 pt |
| 95th percentile | 1.50 pt | 1.52 pt |
| Maximum | 3.05 pt | 3.10 pt |
| Mean abstention change | −0.77 pt | −0.77 pt |

Effects do not pile up much over 30 events. As a guard, one `apply_effects` call moves no share by more than 3 points (`maxShift`, an assumption, not an estimate). It binds on 1 path in 3,000. The cap is per call: calling once per week would bound each week, not the campaign.

Applying the table once to each stored path, outside the CLI, changed the two finalists in 1.6% of paths and the winner in 0.7%. No candidate's win frequency moved by more than 0.1 point. That check applies all effects after the last week, so it ignores any interaction with withdrawals along the way.

For comparison, the model-backed explorer path at gain 0.5 moved Retailleau by +2.2 and abstention by −2.8 points. The table is much quieter, partly because of the shrinkage.

## 2022 evaluation

Only 9 of the 39 scored events have a type that can be taken from the repository without guessing: those matched by date and actors to [`occurrences.json`](../../data/trajectories/historical/events/annotations/occurrences.json), whose labels are agent-checked with independent review pending. **The other 30 events cannot be evaluated.** Intensity is not annotated, so the type-level pooled value is used. Only 6 of the 9 have a type the table covers.

| Prediction (9 events, 108 cells) | Mean squared error |
| --- | ---: |
| No change | 0.309 |
| Table, gain 0.5 | 0.311 |
| Stored per-event simulation, gain 0.5 | 0.280 |

The largest table move on any of these events is under 0.05 point, against observed moves whose squared error averages 0.31. The table neither helps nor visibly hurts. Nine events cannot separate these options, and gain 0.5 was fitted on the 39 events (on the direct simulation, not on this table), so none of this is an independent test.

On all 39 events: no change 0.370, direct simulation 0.368 at gain 1 and 0.349 at gain 0.5.

## Using it

```python
from scripts.trajectories.effect_table import apply_effects, unknown_events, TABLE

table = json.loads(TABLE.read_text())
events = [{"type": e["eventType"], "intensity": e["impactIntensity"], "actors": e["actors"], "targets": e["targets"]}
          for e in path]
after = apply_effects(shares, events, table, random.Random(seed))  # gain=0.5
missing = unknown_events(events, table)
```

`shares` covers the candidates plus `abstention` and `other`. Zero-share candidates stay at zero, `other` is never moved, and `rng=None` applies mean effects only. If an event's actor or target is not in the race, that role's part goes to the rivals.

## What would change the verdict

Role-named responses from many seeds, with several distinct events in each cell and with the front-runner present, then a typed 2022 set large enough to score. Both need new work; the first needs model calls.
