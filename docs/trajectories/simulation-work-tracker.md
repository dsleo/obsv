# Synthetic simulation work tracker

This tracks the implementation program for the 2027 synthetic scenario engine. A completed engineering task does not imply real-world forecasting accuracy. Existing human-review release gates are historical analytical controls; the synthetic workflows do not require new human reviews to run.

Status: **done** = implemented and checked; **partial** = a usable part exists but the stated goal is incomplete; **todo** = not yet implemented or verified. Update this file when work lands or a limitation changes.

## Exploratory v1 checklist

| Item | Status | Evidence and scope |
|---|---|---|
| Canonical 2027 configuration | Done for an explicitly incomplete offline diagnostic | [v1 guide](v1.md); a clean checkout imported the frozen input archive and reported 31 unavailable impacts in both output and manifest. |
| Input and cache portability | Done | The 151 MB canonical input archive is distributed as a separate v1.0.0 release asset. The online smoke grid has a [verifiable response-cache and path bundle](../../data/trajectories/runs/fr-2027-v1-online-grid-v2/README.md); one bundled case reproduced its event path and weekly shares in an isolated checkout without credentials, Node dependencies or the persona index. Matching bridge source and the recorded portable cache identity remain necessary. |
| Withdrawn choices | Done for the simplex panel path | Explicit inactive candidates are excluded from provider choices and responses with inactive mass are rejected. Full-vector responses fail unavailable after withdrawal. Older recorded historical runs used the previous behavior. |
| Online sensitivity grid | Done as a bounded smoke check | Eight cases over two seeds, two reach and two retention settings, two-week rolling starts, zero unavailable impacts; same-seed event paths matched. This is not a full-campaign uncertainty study. |
| Explorer assumptions and ranges | Done | The recorded explorer shows baseline context, gain, retention, reach, coverage and a clearly labeled range across the three recorded reach assumptions. |
| Release checks and guide | Done | [v1 guide](v1.md), Python/Node tests, TypeScript, production build and targeted Chromium/Firefox tests. WebKit is deferred to CI. |

The v1 label applies to the **exploratory synthetic workflow**. It does not assert release readiness for analytical or forecast claims. The broader scientific and operational work below remains open.

## Priority workflows

| Work | Status | Remaining work |
|---|---|---|
| Canonical versioned 2027 configuration, preflight and provenance | Partial | [Configured runner](configured-run.md) checks hashes, records Git HEAD and dirty state, and explicitly reports incomplete coverage. A portable release archive and isolated-checkout run are verified (37 events, 31 unavailable impacts). A fully responding offline input set remains future work. |
| Continuous 2022 campaign replay and baseline evaluation | Partial | Full 44-event provider runs at gain 1, gain 0.5, an independent gain-0.5 repeat, reach 0.5, and two hypothetical withdrawal transfers are complete and cache-verified. Broaden model, panel, event and parameter sensitivity; improve baselines and uncertainty. |
| Multi-seed sensitivity sweep | Partial | The [online v1 smoke grid](../../data/trajectories/runs/fr-2027-v1-online-grid-v2/README.md) passed eight two-week cases with matching same-seed event paths and zero unavailable impacts. Full-campaign grids, event-rate variation, interactions and broader uncertainty remain. |
| Chronological isolated-event gain check | Done | Nine-day event gap; publication and fieldwork availability remain unknown. Re-evaluate when improved poll data is available. |

**Interruption recovery:** The first gain-0.5, reach and repeat attempts were interrupted and their temporary caches disappeared. They were restarted with event caches and provider audits under `data/trajectories/runs/`; incomplete runs must not be interpreted as campaign results. The completed gain-1 run and one-event response repeatability pilot were preserved.

Persistent restart directories: `france-2022-gain05-persistent`, `france-2022-stateful-gain05-reach05-resumed`, and `france-2022-gain05-repeat-2026-12-19`. Their `response-cache/` directories are checkpointed per completed event. Resume with the same scenario parameters, execution environment and a new audit file; subtract all previous audited attempts from the intended total budget.

Two hypothetical transfer branches completed in `france-2022-gain05-jadot-to-abstention` and `france-2022-gain05-jadot-to-melenchon`. Each copied the first 35 gain-0.5 cache entries, used full reach and 450 new attempts, and saved its cache and audit in the workspace. The withdrawal inputs are `data/trajectories/historical/backtest-2022/hypothetical-jadot-to-abstention.json` and `hypothetical-jadot-to-melenchon.json`; both scenarios are counterfactual, not historical claims.

## Commands and findings

```sh
python3 -m scripts.trajectories.configured_run_2027 configs/trajectories/2027-synthetic-v1.json
python3 -m scripts.trajectories.replay_2022_frozen --output /tmp/replay-2022.json
python3 -m scripts.trajectories.replay_2022_stateful --mode identity --output /tmp/stateful-2022.json
python3 -m scripts.trajectories.sweep_2027 --impact-library data/trajectories/impact-library/precomputed-impact-matched-monotonic-v2.json --seeds 2027 2028 --allow-unavailable --output /tmp/sweep-2027
python3 -m scripts.trajectories.sweep_panel_2027 --impact-library data/trajectories/impact-library/precomputed-impact-matched-monotonic-v2.json --baseline data/trajectories/impact-library/registered-baseline-2027-v1.json --panel data/trajectories/persona-panel/explorer-panel-200-v1.json --exposure-plan data/trajectories/persona-panel/explorer-exposure-200-v1.json --seeds 2027 2028 --gains 0.3 0.5 --retentions 0.5 1 --reaches none half full --output /tmp/panel-grid
```

The configured example and sweeps require local ignored input artifacts; preflight reports missing inputs. The panel sweep command above prints a plan by default; `--run` executes it. Online calls require `--online` and a sufficient explicit `--max-total-attempts`. Offline cases can have unavailable responses: their ranges are conditional diagnostics, not full opinion scenarios or forecast intervals. The separate aggregate sweep does not vary panel gain, reach or retention.

A withdrawal file can, for example, contain `[{"date":"2022-03-01","candidate":"candidate-slug","transfer":{"abstention":0.6,"another-candidate-slug":0.4}}]`; omitted transfer rows default to full transfer to abstention. These are scenario inputs, and choice slugs must exist in the replay panel. The current simplex provider path explicitly excludes withdrawn choices; full-vector mode is unavailable after withdrawal. The older historical transfer-branch artifacts predate this change and did include withdrawn choices in the provider prompt. Exposure selects a reproducible nested subset for each event at the specified reach; it does not estimate historical exposure.

`--impact-gain` interpolates each exposed persona's response toward its pre-event state, within 0–1; it defaults to 1.0. The approximately 0.5 gain is an exploratory isolated-event fit, and separate gain-0.5 stateful paths have now been generated. This remains an in-campaign retrospective evaluation, not independent validation.

A [response repeatability pilot](../../data/trajectories/runs/france-2022-response-repeat-pilot-2026-12-19/README.md) independently generated two responses for the same first event and panel; their largest candidate-share difference was 0.144 percentage points. This measures a single event and model, not full-path or model-family uncertainty. An [offline toy](../../data/trajectories/runs/synthetic-transfer-sensitivity-toy-2026-12-19/README.md) exercises transfer and response-strength mechanics; it is not a historical backtest.

The stateful replay defaults to an identity response control, not a model-backed opinion simulation. On the existing v5 inputs it carried 44 events across 290 poll observations and matched its no-change comparator (MSE 5.770), as expected. `--mode online --max-events 1 --max-attempts N --audit-path NEWFILE --cache-dir DIR` enables bounded provider-backed execution and caches validated event responses; it may incur costs. `--mode cache-only --cache-dir DIR` fails on a miss without provider calls. Cache keys bind events, current states, code, prompt, persona index, roster and environment fingerprints; any environment-file change (including credentials) invalidates entries. The v1 bridge update invalidates earlier response caches under current source; recorded artifacts remain viewable. Cache hits reuse the recorded response, but model aliases may change when a fresh response is generated. `--reach` assumes independent seeded persona exposure; optional dated withdrawals route the withdrawn candidate's mass according to an explicit transfer distribution (default abstention), prohibit re-entry and are applied before same-day events and after same-day polls. Neither is measured behavior. Events are retrospective and provider knowledge of 2022 can leak outcomes.

The frozen-response replay accumulates event vectors without resetting to polls. On the existing v5 artifact it applies 44 events and scores 290 polls: mean poll MSE 5.670 versus 5.770 for the unchanged starting poll and 0.893 for the most recent earlier-date poll average, with 14 simplex projections. Earlier archive dates do not guarantee the poll was published at that point. The vectors were computed at historical pre-event states, not the evolving replay state, and may contain retrospective information. Event dates and poll dates lack fieldwork and publication times; same-day events follow input order and events on a poll date are not applied to that poll. These results are a diagnostic, not a validated stateful campaign backtest.

Two full-campaign provider attempts stopped at the same event on invalid persona identifiers; five complete event responses were cached, and no response was imputed. The diagnostic bridge now falls back to single-persona calls after two batch validation failures; the changed source fingerprint intentionally invalidated the previous cache. A fresh [44-event campaign run](../../data/trajectories/runs/france-2022-stateful-provider-full-2026-12-19/README.md) completed with 2,213 successful attempts, gain 1, full reach and no withdrawals. Cache-only replay reproduced all 44 event traces and 290 poll scores. Across those polls its mean MSE was 5.833, compared with 5.770 for the unchanged starting poll and 0.893 for the latest earlier poll. Against the 2022 first round, candidate MSE was 9.476 versus 3.568 for the latest poll; both identified the actual top two. The response cache is stored with the run; matching execution settings remain necessary for exact reuse. This is a retrospective synthetic scenario, not prospective or causal validation.

The completed [gain-0.5 sensitivity comparison](../../data/trajectories/runs/france-2022-gain05-sensitivity-comparisons/README.md) reports poll MSE 5.295 at full reach, 5.414 at half reach and 5.407 for an independent full-reach provider repeat; the latest-earlier-poll baseline is 0.893. The two hypothetical transfer branches score 5.754 and 6.307 against historical polls, which is descriptive rather than counterfactual accuracy. These comparisons mix changed scenarios with different provider draws; the independent repeat gives only one measure of response variability. All five new paths reproduced their 44 event traces and poll scores from saved caches.

For a partial cached path, use `--max-events N --score-through YYYY-MM-DD` in cache-only mode, choosing a score cutoff no later than the date of the first omitted event. Polls on the same day as an event are scored before it. This prevents a partial campaign from being reported as a complete-campaign evaluation.

For a complete unrestricted run, `python3 -m scripts.trajectories.compare_replay_baselines RUN.json` compares matching poll rows and reports a day-cluster bootstrap interval; `python3 -m scripts.trajectories.score_2022_endpoint RUN.json` also compares the final synthetic state with the archived first-round result and last poll. The endpoint assumes no changes after the last modeled event; neither tool supplies prospective validation.

`python3 -m scripts.trajectories.compare_stateful_scenarios REFERENCE.json CANDIDATE.json --output NEW.json` compares matching input hashes, events and poll rows with paired poll-date bootstrap differences. Independently generated provider responses vary between runs, so changing a scenario does not isolate a causal effect. Bootstrapping polls does not quantify provider or campaign uncertainty.

## Remaining program

- **Reproducibility:** distribute the portable archive through an appropriate channel; cache portability and provider metadata; exact replay vs regeneration; cost budget and resumption; canonical clean-checkout quick start.
- **Historical evaluation:** actual-event and sampled-event replay; no-event, polling trend and random-walk baselines; time-series and final-round scores; fieldwork and publication timing; chronological splits; event-level uncertainty; event-type and candidate breakdowns; neutral controls; model-memory caveat; versioned scorecard.
- **Calibration:** fit versioned gain with uncertainty; gap-aware chronological evaluation; influential-event sensitivity; assess separate event-type gains; separate exposure from response gain; verify transfer between 2022 and 2027 model/prompt formats.
- **Event generator:** multi-seed weekly counts, types, actors and transitions; comparison with incomplete historical annotations; rate and context-cap sensitivity; temporal clustering; candidate-entry and exit assumptions; structural invariants and explicit parameter provenance.
- **Uncertainty:** parameter grid for gain, reach, retention and event rates; fixed-path comparisons and independent paths; output distributions and interaction analysis; panel-seed and provider-response variability; explorer reporting; label ranges as synthetic scenario distributions.
- **Synthetic panel:** panel-size and weight sensitivity; demographic coverage diagnostics; response conservation and roster invariants; neutral and repeated stimuli; compare prompts and formats; clarify monotonic library versus online response; path dependence, accumulation and saturation; failed-call diagnostics.
- **2027 inputs:** repeatable baseline and roster updates with source dates and compatible choice universes; explicit candidate changes; rolling-start history; decide live-feed integration; freshness checks; configurable election date; baseline comparison.
- **Operations:** coherent CLI; incomplete-run diagnostics; dry-run cost estimates; immutable outputs and safe resume; clean-checkout integration tests; schema documentation; visible run metadata and configuration comparison.
- **Documentation:** canonical status and superseded-run labels; parameter registry; interpretation examples; model change log; retain material failed experiments.
