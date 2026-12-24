# Scenario explorer: filled path and 2022 retrospective check — 18 December 2026

**Goal.** An honest scenario explorer: generate a hypothetical event path, simulate each event's effect on a synthetic panel, and check the simulated effects against past campaigns. This is not a forecast, and `releaseReady` stays false.

## What changed

- `scenario:run-2027` accepts `--obsv-response-format simplex-transfer`. The original full-vector prompt returned "no change" in the 17 December studies; the one-transfer format produces valid movement. It stays opt-in.
- The simplex evaluator runs persona chunks concurrently, retries a chunk once when a reply names the wrong personas or choices, and, in path runs, removes withdrawn candidates from the prompt and the allowed transfers (`OBSV_DROP_PANEL_ZERO_CHOICES`).
- `--obsv-cache-dir` reuses provider responses for byte-identical inputs, so an interrupted run is not paid for twice.
- `--fixed-event-path` weights actor selection by baseline shares. Without it, the persuasion path and its zero-persuasion comparator pick different events from the eighth event on, so they cannot be compared event by event.
- `--persuasion-weekly-retention` (default 1.0 = no fading). At 0.5, each persona's persuasion effect is halved every week, decaying toward that persona's no-persuasion state. Structural transfers (withdrawals, endorsements) are not faded. The replay audit applies the same fades, and the exporter checks them.
- `OBSV_ROSTER_JSON` and `OBSV_LOCAL_CONTEXT_ELECTIONS` let the same response code run on another election's candidates.
- The lab exporter accepts model-backed runs and records `modelResponses`, `responseFormat`, `fixedEventPath` and `weeklyRetention` per case.

## Filled 2027 path

Seed 2027, 17 weeks, [200-persona panel](../../data/trajectories/persona-panel/explorer-panel-200-v1.json), one fixed event path for all cases. The current run uses three settings: an untargeted-context cap of 0.55 with a sample floor of 4 (context events are admitted freely until four events have been applied, so the opening weeks are not empty), impact gain 0.5, and no fading (weekly retention 1.0). It produced 37 events, 20 of them untargeted context (0.54), with no withdrawn-actor events after withdrawal and 0 unavailable responses. Per-week counts run 1, 3, 1, 0, 1, 0, 3, 2, 4, 2, 6, 4, 3, 0, 2, 3, 2. Run records: [`fr-2027-explorer-mincontext-2026-12-18`](../../data/trajectories/runs/fr-2027-explorer-mincontext-2026-12-18/), with lab export [`scenario-lab-2027-mincontext.json`](../../data/trajectories/runs/fr-2027-explorer-mincontext-2026-12-18/scenario-lab-2027-mincontext.json).

Differences from zero persuasion at the end of the path (points of registered voters):

| Reach | Unavailable responses | Retailleau | Abstention | Philippe | Arthaud |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0% | 0 | none | none | none | none |
| 50% | 0 | +1.0 | −1.3 | +0.2 | +0.2 |
| 100% | 0 | +2.2 | −2.8 | +0.2 | +0.4 |

For comparison, earlier runs (all with 0 unavailable responses):

| Run | Path | Gain | Fading | 100%: Retailleau | 100%: abstention |
| --- | --- | ---: | --- | ---: | ---: |
| [no fading](../../data/trajectories/runs/fr-2027-explorer-2026-12-18/) | pre-fix, 44 events | 1.0 | none | +6.2 | −7.5 |
| [weekly fading 0.5](../../data/trajectories/runs/fr-2027-explorer-fade05-2026-12-18/) | pre-fix, 44 events | 1.0 | 0.5 | +1.1 | −1.3 |
| [capdata](../../data/trajectories/runs/fr-2027-explorer-capdata-2026-12-18/) | cap 0.55, 37 events | 1.0 | 0.5 | +1.0 | −1.1 |
| [gain05](../../data/trajectories/runs/fr-2027-explorer-gain05-2026-12-18/) | cap 0.55, 37 events, opening weeks empty | 0.5 | none | +2.4 | −3.1 |

Without fading, the 15 security context events of the pre-fix path added up to 5.6 points of Retailleau's gain at full reach. The gain and the cap now keep that sum down: at 100% Retailleau is +2.4, against +6.2 before.

Things to read before trusting the shape of these paths:

1. **Both parameters are initial values.** The gain 0.5 is fitted on the same 2022 events it is tested against, so it is not an independent check. The no-fading setting is supported by the 2022 data, which show no decay, but the one-week window is confounded by later events.
2. **The cap is a historical share, not a calibration.** The 0.55 cap matches the 2017 mix, but that mix comes from 47 annotations over 20 weeks with no complete event census.
3. **The sample floor is a shortcut.** Context events are admitted freely for the first four applied events, then the share cap applies. The share still holds over the path, but the opening weeks are not drawn from a share-controlled process.

### Reproducing the explorer runs

The commands below reproduce the earlier fading run: weekly retention 0.5 and impact gain 1 (the CLI default is now 0.5, so `--impact-gain 1` is passed explicitly). For the current run, use `--persuasion-weekly-retention 1 --impact-gain 0.5` and a new output folder.

Run each reach case with the same fixed path, then export all three together. The online runs call the provider; the cache directory makes a repeat free for identical inputs.

```bash
npm run -s scenario:run-2027 -- --paths 1 --seed 2027 --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json --stateful-panel --panel data/trajectories/persona-panel/explorer-panel-200-v1.json --exposure-plan data/trajectories/persona-panel/explorer-exposure-200-v1.json --fixed-event-path --persuasion-weekly-retention 0.5 --impact-gain 1 --allow-unavailable --exposure-scenario none --output OUT/fade-none
npm run -s scenario:run-2027 -- --paths 1 --seed 2027 --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json --stateful-panel --panel data/trajectories/persona-panel/explorer-panel-200-v1.json --exposure-plan data/trajectories/persona-panel/explorer-exposure-200-v1.json --fixed-event-path --persuasion-weekly-retention 0.5 --impact-gain 1 --allow-unavailable --exposure-scenario half --online-obsv --obsv-response-format simplex-transfer --obsv-cache-dir OUT/cache --obsv-batch 4 --obsv-concurrency 8 --obsv-max-attempts 2600 --obsv-deadline-seconds 3600 --output OUT/fade-half
npm run -s scenario:run-2027 -- --paths 1 --seed 2027 --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json --stateful-panel --panel data/trajectories/persona-panel/explorer-panel-200-v1.json --exposure-plan data/trajectories/persona-panel/explorer-exposure-200-v1.json --fixed-event-path --persuasion-weekly-retention 0.5 --impact-gain 1 --allow-unavailable --exposure-scenario full --online-obsv --obsv-response-format simplex-transfer --obsv-cache-dir OUT/cache --obsv-batch 4 --obsv-concurrency 8 --obsv-max-attempts 2600 --obsv-deadline-seconds 3600 --output OUT/fade-full
python3 -m scripts.trajectories.export_scenario_lab --none OUT/fade-none --half OUT/fade-half --full OUT/fade-full --output src/data/scenario-lab-2027.json
```

Replace `OUT` with a scratch directory. The exporter refuses runs whose path, baseline or comparator differ. The no-fading runs are the same commands with `--persuasion-weekly-retention 1`.

## 2022 retrospective check

[`backtest_2022_events.py`](../../scripts/trajectories/backtest_2022_events.py) sets the 200-persona panel to the poll average just before each event (using each persona's modelled 2022 vote probabilities), exposes everyone, and compares the simulated change with the same-pollster poll change across the event. Events come from [`events-2022-v2.json`](../../data/trajectories/historical/backtest-2022/events-2022-v2.json): 65 dated events from 5 December 2021 to 6 April 2022, of which 57 could be scored, 4 had no poll pair in the 10 days before, and 4 are neutral controls. [Results](../../data/trajectories/historical/backtest-2022/summary.json).

| Measure | All 57 scored | 10 annotated | One week later (49, window 9–15 days) |
| --- | ---: | ---: | ---: |
| Event × candidate cells | 684 (60 on the candidates the event concerns) | 120 (15) | 588 (45) |
| Correlation, simulated vs observed | 0.21 | 0.27 | 0.21 |
| Observed points per simulated point | 0.50 (90% interval 0.30–0.72) | 0.42 (0.23–0.93) | 0.81 (0.47–1.10) |
| Sign agreement on the candidates the event concerns | 40 / 60 | 11 / 15 | 26 / 45 |

Before this run the check covered 9 events and gave a slope of 0.47 with a 0.27–1.12 interval, so the wider set narrows the interval but moves the central value little.

**Verified list (v3).** A source check of the 65 events kept 40 as verified, corrected 5 (Taubira's actor field, the Poutou sponsorship date, the La Défense Arena venue) and dropped 20, mostly because they are not campaign events. Re-scored on the 45 remaining events ([`events-2022-v3.json`](../../data/trajectories/historical/backtest-2022/events-2022-v3.json), [verification table](../../data/trajectories/historical/backtest-2022/events-2022-v3-verification.csv), [results](../../data/trajectories/historical/backtest-2022-v3/summary.json)), the numbers barely move:

| Measure | v2, 57 scored | v3, 38 scored |
| --- | ---: | ---: |
| All: correlation, slope (90% interval) | 0.21, 0.50 (0.30–0.72) | 0.22, 0.48 (0.29–0.72) |
| Annotated | 0.27, 0.42 (0.23–0.93) | 0.25, 0.37 (0.23–1.55) |
| One week later | 0.21, 0.81 (0.47–1.10) | 0.21, 0.73 (0.35–1.02) |
| Neutral controls | 4 | 2 |

Caveats for v3: most "verified" rows rest on search snippets rather than full articles; five events remain uncertain; two controls is too few to test for leakage. The Ukraine invasion was dropped by the v3 rule ("not a campaign event") and then kept as a decision in v4 (46 events, 39 scored): correlation 0.24, slope 0.51 (90% interval 0.31–0.75), sign agreement 32 of 51. Its simulated Macron move is +1.3 against +1.4 observed. Results: [v4](../../data/trajectories/historical/backtest-2022-v4/summary.json), [events](../../data/trajectories/historical/backtest-2022/events-2022-v4.json).

Sign agreement is weak overall. Restricted to the 27 cases where the simulation predicts a move of at least half a point, the sign is right in 23. Those large cases are where the simulation has something to say.

The two neutral controls (a weather forecast, a stamp issue) moved 4 and 1 of 200 personas, with aggregate changes of at most 0.01 point. The two other controls (winter solstice, Chandeleur) moved nothing.

Examples from the earlier 9-event set: Ukraine invasion, Macron +1.3 simulated and +1.4 observed; Pécresse's Zénith meeting, −1.7 and −0.8; retirement at 65 confirmed, Macron −2.2 and −0.3.

**What this supports and does not.**

- **Fading.** Measured one week later, observed movement is about 0.8 points per simulated point, higher than the 0.5 measured over the first week after each event. Poll moves did not decay in this sample. The 0.5 weekly retention is therefore not supported by 2022. The one-week window also contains every later event, so it is confounded and not a clean test of decay either way. Fading stays in the page as an explicit, uncalibrated assumption.
- **Size.** Full-reach effects are about twice the observed poll movement at the first-week window, which points to the 50% reach case as the one most consistent with 2022. It is not a validation.
- The model was trained after 2022 and knows how that campaign went. Agreement on Ukraine or Pécresse may be memory, not reasoning.
- The events file was drafted from source lookups by an agent. Most of the 57 scored event dates and descriptions have not been checked by hand, and about ten rest on a single source. The controls and the 12 annotated events are the most reliable part.
- The poll archive has one date per poll and no fieldwork window, and a poll change mixes every concurrent cause.
- Each event is tested alone from the real pre-event state. Accumulation over a path is tested only through the fading comparison above, which the backtest does not validate.

## Path realism fix

The generator blocks withdrawn candidates from endorsing, ratifying or being endorsed, and caps untargeted context events at 0.55 of applied events, set from the 2017 fitted mix. The current explorer run includes both changes and the gain 0.5 (see above). The cap is a historical share, not a calibrated parameter.

## Calibration status (backend only)

- **Impact gain.** On the 39 scored 2022 events (468 candidate cells), the least-squares gain is 0.51. Refitting on random halves of the events gives a median of 0.53 (interquartile range 0.44–0.62), and the fit beats a gain of 1 on 177 of 200 held-out splits. Mean squared error falls from 0.368 to 0.349. The correlation stays at 0.24, so the gain fixes the size of effects but not their direction. The gain used for the explorer is 0.5.
- **Fading.** The 2022 data do not support decay, but they cannot test it either. Observed slope is 0.48 in the first window and 0.73 one week later. Under the pre-registered rule (no competing event within 56 days), only one 2022 event qualifies, so no retention rate can be estimated. The explorer uses weekly retention r = 1.0 as an untested assumption; [fading windows](fading-calibration-2026-12-18.md).
- **Context cap.** c = 0.55, against a pooled 2017 share of 26/49 = 0.531. Applied with a sample floor of 4 events so the opening weeks are not starved. Second-source review: [context-cap-review](context-cap-review-2026-12-18.md).
- **Event incidence.** Not calibrated. Three agent passes labelled 88 GDELT 2017 candidates: 35 yes, 32 no, 21 unclear (the third pass moved 5 rows to no). Many links were blocked, and several yes labels carry dates that differ from the sample date, so the labels are not yet fit for the benchmark (see below).
- **Voter validation.** Not feasible from public data. The panels with dated waves publish only aggregate reports, and none records exposure to specific events. The realistic route is a restricted request (CDSP for Ipsos EnEF 2022 and ELIPSS, or the Lenz and Lachat authors). See [voter-panel-candidates](voter-panel-candidates-2026-12-18.md).

### GDELT 2017 reviewer labels (first pass)

Five reviewer agents labelled the sample in [`reviews/`](../../data/trajectories/historical/events/adjudication-2017/reviews/). They are not human adjudication.

| Sample | Rows | Yes | No | Unclear | Article checked |
| --- | ---: | ---: | ---: | ---: | ---: |
| Candidate-matched rows (A, B, C) | 120 | 50 | 22 | 48 | 32 |
| Background rows (D) | 30 | 1 | 28 | 1 | 10 |

Agreement between reviewer A and the blind recheck E on rows 1–20: 17 of 20 labels match, and on the 11 rows both labelled as yes or no, all 11 match. Most unclear labels reflect blocked or unreachable pages, not judgements. The background rows suggest that candidate-name matches are far more often campaign events than random French-geography rows, but the counts are too small for a precision estimate.

A second pass by agents re-checked the unclear and unchecked candidate rows with up to three searches each (`final-candidate-part1.csv` and `part2.csv`, 88 rows). Result: 35 yes, 27 no, 26 unclear. Evidence: 33 two-source, 10 one-source, 19 snippet-only, 26 unclear. Known problems: several yes rows have dates that differ from the sample date, and one (C115) places the event in Nice rather than Paris. The yes labels are therefore not yet fit for the incidence benchmark.

## Costs

The whole session, including crashed and superseded runs, made about 12,100 provider calls, estimated at about $5.2 from token counts (not a bill). The gain-0.5 explorer regeneration added a further few thousand calls, not separately recorded. The 16-analysis regeneration of 18 December made 1,043 calls to `gpt-6-luna`, with 3,259,063 input and 1,215,762 output tokens (4,474,825 in total). Its cost was not computed.

## Not done

- **2017.** The persona index has modelled vote probabilities for 2022 only, so a 2017 panel would need building first.
- **Stronger source check of the 2022 events.** Most verified rows rest on snippets. The five uncertain events and the 20 dropped events still need review.
- **Fading.** Cannot be estimated from 2022. A sensitivity range (r from 0.5 to 1.0) has been suggested but not run.
- **GDELT adjudication by a person.** The unclear rows and the snippet-only rows need a reviewer who can open the sources. The incidence benchmark stays blocked until then.
- **Firefox layout.** One browser test fails: a subgroup label on `google-6926` is clipped at the desktop two-line clamp. A three-line clamp did not fix it, so the design needs a decision.
- **Events feed.** Resolved 19 Dec 2026: collection succeeded and the feed runs to 18 Dec 2026 22:31 UTC (345 snapshot events). The explorer's path does not ingest the feed; `export_scenario_lab.py` now stamps `eventsThrough` and refuses a feed older than yesterday unless `--allow-stale-feed` is passed.
- **WebKit** browser checks run only in CI.


## Update 19 Dec 2026

**Analysis overspend, fixed.** A plain `data:analyze` on 18 Dec re-analysed every event (22,005 calls, about 94.6M tokens), because 216 committed analyses were built with `gpt-4.1-mini` and the hash includes the model. Guards now in code: `--dry-run` (plans with no model calls), `--max-events N` (default 25; `--allow-many` overrides), and `check-analyses` reports `run-hash stale` (`--strict` exits non-zero). Dry run verified; cap refusal verified with exit 2. The 285 rewritten analyses are kept. `google-4172` and `google-131414` were re-analysed with `--only` (77 calls each, about 330k tokens each). Final state: 345 publishable, 0 stale, 0 run-hash stale.

**2022 backtest v5.** Source-check decisions: the Pécresse event moves to 5 Jan 2022 (low confidence: one source dates it 5 Jan, coverage is 6 Jan); the Maréchal title now reads "apporte son soutien à" because she did not join Reconquête; the 19 dropped events stay dropped; Ukraine stays as a judgement. The two controls in the built-in list (14 and 23 March) are not in the v4 event file, so they play no part in the results. Two events needed live calls (about 200 provider attempts). Result: 39 scored, 468 cells, Pearson 0.244, slope 0.520 (90% bootstrap 0.32–0.75), actor sign agreement 32/51. Compare v4: Pearson 0.241, slope 0.513. Retention: the backtest never applies fading, so r = 0.5 and r = 1.0 give identical scores (MSE 0.368, slope 0.513); the fading sensitivity cannot be tested on 2022 data.

**GDELT 2017, round 4.** A fourth agent pass on the 21 unclear rows: 0 yes, 0 no, 21 unclear. Totals unchanged: 35 yes, 32 no, 21 unclear.

**Explorer.** Page data re-exported from the existing runs (no model calls): the numbers are identical to the 18 Dec page, and `eventsThrough` is now stamped. The explorer's path depends on 2017 event rates and the 15 Dec poll baseline; the feed does not change it. Making the feed drive the path would be a design change with model spend.

**Tests.** `npm test` 68/68 (Vitest) plus Node tests; `tsc --noEmit` clean; Python trajectory tests 350 OK; Chromium 29/29. Firefox was not run, and its `google-6926` layout failure is still open (frontend).
