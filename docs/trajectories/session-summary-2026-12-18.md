# Session summary: scenario explorer, 18 December 2026

Scope: backend only. The frontend is out of scope, except for the page data swap and one corrected sentence. Branch `codex/opinion-engine-implementation`.

**What the explorer is.** An honest scenario explorer: a hypothetical 2027 event path is generated, each event is simulated against a synthetic persona panel, and the simulation is calibrated against past campaigns (2022 backtest; 2017 parked). It is not a forecast. `releaseReady = false`.

## 1. Result in one table

| Item | Input | Output | Status |
|---|---|---|---|
| Impact gain $g$ | 39 scored 2022 events, 468 cells | $g^\* = 0.51$; $g = 0.5$ chosen | Defensible, not validated |
| Fading retention $r$ | 2022 slopes by window | not estimable (1 qualifying event) | Assumption $r = 1.0$ |
| Context cap $c$ | 2017 pooled share $26/49$ | $c = 0.55$, sample floor 4 | Historical ceiling, not a calibration |
| 2027 explorer path | seed 2027, 17 weeks, 200 personas | 37 events, 0 unavailable | Current page data |
| Stale analyses | 16 stale, 5 orphaned | 16 regenerated, 5 archived; 302/302 pass | Done |
| GDELT 2017 labels | 88 candidates | 35 yes, 32 no, 21 unclear (3 passes) | Not fit for the benchmark |
| Voter validation | public panels | none feasible | Blocked (restricted access) |
| Tests | full suite | see §4 | Firefox: 1 open failure |
| Commit | working tree | one commit on the branch | See §5 |

Notation: $y$ observed poll change (points), $\hat y$ simulated change, $\rho$ assumed reach ($0$, $0.5$, $1$), $r$ weekly retention, $g$ impact gain, $c$ context cap, $N_t$ applied events up to week $t$, $C_t$ untargeted context events among them.

## 2. Steps: input, operation, output

### Step 1. Impact gain $g$ (leave-one-event-out)

- **Input.** For each 2022 event $i$ and candidate cell $k$: simulated change $\hat y_{ik}$ at gain 1, observed poll change $y_{ik}$. $n = 39$ events, 468 cells.
- **Operation.** Least-squares gain $g^\* = \dfrac{\sum_{ik} y_{ik}\hat y_{ik}}{\sum_{ik} \hat y_{ik}^2}$, refitted with each event left out, plus random-halves and bootstrap resampling.
- **Output.**
  - $g^\* = 0.51$ in-sample.
  - Leave-one-out median $0.514$ (5th–95th percentile $0.48$–$0.55$).
  - Bootstrap 90% interval $0.31$–$0.74$.
  - Out-of-sample MSE: $0.352$ fitted; $0.368$ at $g = 1$; $0.349$ at $g = 0.5$ (in-sample, so not a fair comparison).
  - Correlation $0.24$, unchanged. The gain sets effect size, not direction.
- **Choice.** $g = 0.5$. Source: `scripts/trajectories/gain_loo_2022.py`, `data/trajectories/historical/backtest-2022-v4/gain-loo.json`.

### Step 2. Fading retention $r$

- **Input.** Events with no other scored event within 56 days. Model: effect at lag $k$ weeks is $\hat y_k = r^k \hat y_0$.
- **Operation.** Slope of $y$ on $\hat y$ in four windows: days 2–8, 9–15, 16–29, 30–56.
- **Output.** The pre-registered rule leaves one event (2022-04-05), so $r$ cannot be estimated. A confounded sensitivity (all 39 events, not valid for fading) gives slopes $0.51$, $0.73$, $1.18$, $0.44$.
- **Choice.** $r = 1.0$ as an untested assumption. A $0.5$–$1.0$ sensitivity range is suggested but not run. Source: `scripts/trajectories/fading_windows_2022.py`, `docs/trajectories/fading-calibration-2026-12-18.md`.

### Step 3. Context cap $c$ and sample floor

- **Input.** 2017 annotated events: $26$ context-type events out of $49$ pooled. Planned arrival rate about $1.375$/week; campaign-dependent about $1.025$/week.
- **Operation.** Share $s = \dfrac{26}{49} = 0.531$. Admission rule for an untargeted context event:
  $$\text{admit} \iff N_t < 4 \;\lor\; C_t + 1 \le c\,(N_t + 1), \qquad c = 0.55.$$
- **Output.** Opening weeks are no longer starved (per-week counts $1, 3, 1, 0, \dots$ instead of near-empty). Final share $20/37 = 0.541 \le 0.55$.
- **Caveat.** The share drifts ($0.76$ in weeks 0–9, $0.41$ in weeks 10–19). The 2022 data have no context categories, so there is no second source. Confidence about 55%. Sources: `scripts/trajectories/policy_2027.py`, `scripts/trajectories/coupled_simulation.py`, `docs/trajectories/context-cap-review-2026-12-18.md`.

### Step 4. 2027 explorer path and persuasion

- **Input.** Seed 2027; 17 weeks; fixed path of 37 events; 200-persona panel `explorer-panel-200-v1.json`; $g = 0.5$; $r = 1.0$; $c = 0.55$, floor 4; reach cases $\rho \in \{0, 0.5, 1\}$.
- **Operation.** Each persona $j$ holds a state $x_j$ on the simplex over candidates. An event with target $y_j$ updates
  $$x_j \leftarrow x_j + \min(1,\; g\,z_j)\,(y_j - x_j), \qquad z_j = \rho\cdot\text{reach}_j.$$
  Output share is the mean over personas. Effect is $\Delta = \text{share}_\rho - \text{share}_0$ at the last week, on the same path.
- **Output.**

| Reach $\rho$ | Unavailable | Retailleau $\Delta$ | Abstention $\Delta$ | Philippe $\Delta$ | Arthaud $\Delta$ |
|---|---:|---:|---:|---:|---:|
| 0% | 0 | — | — | — | — |
| 50% | 0 | $+1.0$ | $-1.3$ | $+0.2$ | $+0.2$ |
| 100% | 0 | $+2.2$ | $-2.8$ | $+0.2$ | $+0.4$ |

- **Event mix.** 20 of 37 events are untargeted context (0.54). Per-week counts: $1, 3, 1, 0, 1, 0, 3, 2, 4, 2, 6, 4, 3, 0, 2, 3, 2$.
- **Source.** `data/trajectories/runs/fr-2027-explorer-mincontext-2026-12-18/`, export `scenario-lab-2027-mincontext.json`. Previous runs are compared in `docs/trajectories/explorer-fill-and-2022-backtest-2026-12-18.md`.

### Step 5. Stale analyses

- **Input.** 302 analysis files. A file is stale when its stored hash differs from the current event hash: $h(a) \ne h(e)$. Five files have no matching event (orphans).
- **Operation.** `analyze-events.ts --force --only` on the 16 stale IDs, reading `.env.local`. Orphans moved to `data/generated/analyses-orphaned-2026-12-18/`, not deleted.
- **Output.**
  - 16 files rewritten. All 16 now use `gpt-6-luna`; 14 previously used `gpt-4.1-mini`, so their model changed.
  - Calls: 1,043. Tokens: 3,259,063 input + 1,215,762 output = 4,474,825. Cost not computed.
  - Check: 302 publishable, 0 pending, 0 stale, 0 invalid.
- **Note.** The archive folder sits under `data/generated/`, which is git-ignored, so it is local only. The deletions of the five files are committed.

### Step 6. GDELT 2017 re-adjudication (labels, not a verdict)

- **Input.** 120 candidate rows (C001–C120), 30 background rows. Rows were judged by agents, not people, from source URLs and searches.
- **Operation.** Three passes: two over the 88 candidate rows, then a third over the 26 rows still unclear, each reader checking up to three searches per row.
- **Output.** After the third pass (`final-candidate-part3-unclear.csv`, 26 rows): 35 yes, 32 no, 21 unclear. Before it: 35 yes, 27 no, 26 unclear, with evidence 33 two-source, 10 one-source, 19 snippet, 26 unclear. Rate of yes: $\hat p = 35/88 = 0.40$. Background sample: 1 of 30 confirmed.
- **Problems.** Several yes rows have dates that differ from the sample date. C115 places the event in Nice, not Paris. Many links were blocked.
- **Consequence.** Labels are not fit for the incidence benchmark, which stays blocked until a person checks the sources. Files: `data/trajectories/historical/events/adjudication-2017/reviews/final-candidate-part1.csv` and `part2.csv`.

### Step 7. Voter validation

- **Input.** Panels with dated waves: Ipsos EnEF 2022, Jean-Jaurès/Cevipof/Le Monde/Ipsos (12 waves, April 2021 to June 2022), Lenz and Lachat (two waves), Zenodo 18848264.
- **Operation.** Check whether any record exposure to specific events (debates, the 2 March address, sponsorship news).
- **Output.** None is usable from public data. Ipsos and Jean-Jaurès publish only aggregate PDFs; Lenz and Lachat have no public data; Zenodo is a single-wave experiment ($n = 1{,}972$). Restricted access remains: CDSP for EnEF 2022 and ELIPSS, or the authors. Terms unconfirmed. See `docs/trajectories/voter-panel-candidates-2026-12-18.md`.

### Step 8. Data collection and snapshot

- **Input.** `ELECTION_API_KEY` present in `.env`. Run `npm run data:collect`.
- **Output.** Polls fetched: 68. Events API returned HTTP 503 twice; events stayed at 327 with the watermark at 2026-12-12T16:17:36Z. `data:prepare` built snapshot `aea7611274bbaef0`: 68 polls, 329 events, 0 withheld.
- **Open.** Events are current only to 12 December until the API recovers.

## 3. Documents changed

- `docs/trajectories/explorer-fill-and-2022-backtest-2026-12-18.md`: the current explorer result, calibration status, costs and open items.
- `docs/trajectories/scenario-laboratory.md`: banner now states the current page data; body kept as the record of the 16 December state.
- `docs/trajectories/fading-calibration-2026-12-18.md`, `context-cap-review-2026-12-18.md`, `voter-panel-candidates-2026-12-18.md`: written during this session.
- Earlier dated corrections in `reviewer-start-here.md`, `stateful-obsv-persona-panel.md`, `event-standards-and-path-scoring.md`, `historical-benchmark.md` (GDELT collection facts; 37-event explorer path).
- This file.

## 4. Verification

| Check | Command | Result |
|---|---|---|
| Unit tests | `npm test` | Node 24/24; Vitest 68/68 (13 files) |
| Types | `npx tsc --noEmit -p .` | passes |
| Python trajectories | `python3 -m unittest discover -s tests/trajectories -p 'test_*.py'` | 350 OK |
| Analyses | `npm run data:check-analyses` | 302 publishable, 0 stale, 0 invalid |
| Browser, Chromium | `npm run test:browser -- --project=chromium` | 29/29 |
| Browser, Firefox | `npm run test:browser -- --project=firefox` | 28/29 |
| Browser, WebKit | — | deferred to CI (local binary incompatible) |

The Firefox failure is `tests/browser/impact-home.spec.ts:17`: the subgroup label of `google-6926` is clipped (`scrollHeight > clientHeight`). It fails deterministically. Allowing three lines on desktop did not fix it, so that change was reverted; a design decision is needed.

Test change made this session: `tests/browser/release.spec.ts` now opens week 3 before checking for "Aucune personne exposée", since week 2 holds only structural events.

## 5. Commit

Included: code, tests, documentation, the page data, the explorer runs' summaries and exports, reviewer CSVs, backtest caches and provider logs (audit evidence).

Excluded by `.gitignore` (regenerable, about 300 MB): `data/trajectories/impact-library/`, GDELT archives under `data/trajectories/historical/events/*.gz` and `*.jsonl`, and the full path files `runs/**/path-2027.json.gz`. These are rebuilt by the scripts.

## 6. Still open

1. Firefox subgroup clip on `google-6926` (design decision).
2. Events API: resolved 19 Dec (feed through 18 Dec 2026 22:31 UTC). See the explorer note, 'Update 19 Dec 2026'.
3. GDELT labels need a person who can open the sources before the incidence benchmark can run.
4. Fading and the 2022 event list cannot be validated further from current data.
5. Voter validation needs restricted access (CDSP or the authors).
6. Regeneration cost not computed; the explorer's few thousand calls not separately recorded.


## Update 19 Dec 2026

- Analysis overspend guard: `--dry-run`, `--max-events 25`, `run-hash stale` check. Verified; 285 rewritten analyses kept.
- Re-analysed `google-4172` and `google-131414` with `--only` (77 calls each).
- 2022 backtest v5: source-check decisions applied (Pécresse date, Maréchal title); 39 scored, Pearson 0.244, slope 0.520.
- GDELT 2017 round 4: no label changes (21 unclear).
- Explorer page data re-exported with `eventsThrough` stamp; freshness gate refuses feeds older than yesterday.
- Tests: Vitest 68/68, tsc clean, Python 350 OK, Chromium 29/29.
- Not done: Firefox layout (frontend), voter validation (restricted data request), push.
