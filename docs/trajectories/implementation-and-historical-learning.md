# Trajectory simulation: implementation, evidence, and review guide

Current event-generation calibration: [generated status](../../data/trajectories/historical/events/benchmark/calibration-status.md) and [audit remediation](historical-calibration-remediation-2026-12-09.md). The opinion-effects/poll diagnostics below remain separate from event incidence and do not validate historical generation.

Weekly occurrence-model alternatives and the implemented Option-1 experiment: [design and handoff](weekly-event-model-options.md), [chronological comparison](../../data/trajectories/historical/events/benchmark/france-2017-option1-comparison.md). The default remains the Gamma–Poisson baseline; the small history-conditioned regression did not improve on its operational next-week count scores. No pretrained model was run.


> **Implementation and experiment record.** Read [Ontology](event-ontology.html), [Validity](logic-constraints-review.html), and [Sampling and fitting](probabilistic-sampling-review.html) for the weekly event model. The runnable campaign-generation path is weekly: it applies planned thread events, then draws a weekly count and samples eligible event types sequentially. The separate 500 × 20 opinion-mechanics pilot uses a weekly Gamma–Dirichlet draw over unaudited feed categories; it does not use ontology events or provide a campaign forecast.

This document is the companion to the [architecture overview](architecture.md) and [opinion-engine implementation plan](opinion-engine-implementation-plan.md). It records what runs today, what the bundled data actually support, and what remains before the system could make a forecast. The machine-readable outputs are generated from the repository data so the numbers can be checked and reproduced.

## Review artifacts

| Artifact | What it answers |
|---|---|
| [`architecture.md`](architecture.md) | Current architecture direction and the separation between observed news, frozen event generation, and opinion simulation. |
| [`opinion-engine-implementation-plan.md`](opinion-engine-implementation-plan.md) | Proposed implementation phases, hypotheses, tests, and forecast release gates. |
| [`spec-overview.html`](spec-overview.html) | Historical design snapshot; superseded as the architecture entry point. |
| [`event-ontology.html`](event-ontology.html) | The distinction between event types, state rules, and occurrence identity; includes cross-event constraints and duplicate handling. |
| [`logic-constraints-review.html`](logic-constraints-review.html) | Exact validity predicate, STRIPS rule matrix, candidate and `LEGAL_EVENT_FLOW` state machines, and an interactive rule check. |
| [`probabilistic-sampling-review.html`](probabilistic-sampling-review.html) | Weekly event sampling and fitting, plus the separate opinion-mechanics pilot. |
| [`historical-evidence-review.html`](historical-evidence-review.html) | Historical input structure and forecast diagnostics. |
| [`pilot-report.json`](../../data/trajectories/historical/pilot-report.json) | Historical 2017/2022 poll-persistence and archived-forecast diagnostics. |
| [`current-event-rate-pilot.json`](../../data/trajectories/current-event-rate-pilot.json) | Auditable event count and pooled rate for the repository's current news feed window. |
| [2027 impact library](../../data/trajectories/impact-library/README.md) and [builder](../../scripts/trajectories/build_impact_precompute.py) | 112 design cells with a populated synthetic precompute. The [audit](../../data/trajectories/impact-library/impact-audit-2027-v1.json) found 74 of 75 modeled cells identical to control. The legacy catalog remains available for exact identity or reviewed overrides. |
| [`pilot-simulation-run.json`](../../data/trajectories/pilot-simulation-run.json) | Seeded 500-path × 20-week mechanics run, with weekly summaries and three example paths. |
| [`jadot-withdrawal-case-study.html`](jadot-withdrawal-case-study.html) and [`jadot-withdrawal-transition.json`](../../data/trajectories/historical/jadot-withdrawal-transition.json) | Observed 2017 panel transition after Yannick Jadot's withdrawal and endorsement of Benoît Hamon; includes interpretation limits. |
| [`historical/README.md`](../../data/trajectories/historical/README.md) and [`LICENCES.md`](../../data/trajectories/historical/LICENCES.md) | Source files, coverage, provenance, and redistribution terms for historical data. |

## What is implemented

The code is a set of small, typed Python modules using the standard library. The [7 December decision log](review-decisions.md) records the current decisions, limitations, and acceptance criteria. The three explanation pages distinguish tested mechanics from unsupported assumptions and proposed work. The pieces and their integration status are:

| Piece | Code | Current behavior |
|---|---|---|
| Campaign state and event rules | [`ontology.py`](../../scripts/trajectories/ontology.py) | Immutable fact state, candidate-status invariants, explicit STRIPS preconditions and effects for the implemented event templates. |
| Event-rate posterior | [`event_priors.py`](../../scripts/trajectories/event_priors.py) | Fits and samples weekly Gamma–Poisson counts and a Dirichlet raw-category mix. The current mixed-feed estimate is descriptive and used by the mechanics pilot; campaign event sampling requires campaign-dependent parameters. |
| Weekly campaign generation | [`sequential_events.py`](../../scripts/trajectories/sequential_events.py), [`event_demo.py`](../../scripts/trajectories/event_demo.py) | Draws a weekly count and type mix, selects a concrete valid event, applies it, then refreshes eligible options. The runnable example draws provisional 2017 Gamma rates and Dirichlet type vectors once per path as request-parameter proxies; shared state-valid options and emission diagnostics expose thinning. These are not historically validated incidence parameters. |
| Typed threads and weekly path order | [`event_threads.py`](../../scripts/trajectories/event_threads.py), [`path_simulation.py`](../../scripts/trajectories/path_simulation.py) | Applies scheduled exogenous sequence events (`legal_process`, `public_context`) due that week before weekly campaign-dependent draws; rejects campaign-dependent families in planned inputs. |
| Exogenous schedule simulator | [`scheduled_sequences.py`](../../scripts/trajectories/scheduled_sequences.py) | Simulates full-horizon exogenous arrivals (`public_context`, new `judicial_matter_opened` cases) and evolves seeded/new legal cases along `LEGAL_EVENT_FLOW` before Week 0; probabilities carry explicit assumption provenance. |
| Registered-voter baseline | [`opinion_baseline.py`](../../scripts/trajectories/opinion_baseline.py) | Validates complete registered-voter vectors or converts valid-vote intentions only when turnout, abstention and residual assumptions are explicit. |
| Conserving opinion transitions | [`opinion_transition.py`](../../scripts/trajectories/opinion_transition.py) | Applies row-stochastic vote-transfer matrices with explicit prior-choice reach, structural withdrawal rows and no clipping or hidden normalization. |
| Integrated conditional scenario runner | [`opinion_scenario.py`](../../scripts/trajectories/opinion_scenario.py), [`scenario_demo.py`](../../scripts/trajectories/scenario_demo.py), [`obsv_runtime.py`](../../scripts/trajectories/obsv_runtime.py) | Replays generated or supplied typed paths with recorded intensity, resolves exact ontology type × intensity (or an explicitly precomputed family × intensity cell), applies aggregate deltas, keeps withdrawal transfer rows separate, records missing cells, compares against zero impact and replays schema-v4 runs. It does not claim predictive accuracy. |
| Legacy illustrative matrix inventory | [`impact_library.py`](../../scripts/trajectories/impact_library.py), [`manifest-v1.json`](../../data/trajectories/impact-library/manifest-v1.json) | Provides 112 illustrative cases for coverage experiments. It is not consumed for ordinary-event runtime impacts; its counts are not `obsv` precompute coverage. |
| Opinion state transitions | [`transition.py`](../../scripts/trajectories/transition.py) | Immutable base and temporary-buzz vectors, simplex/bounds reconciliation, candidate withdrawal and activation, with analyst-supplied transfer weights used for withdrawal or redistribution. |
| Impact-grid builder and runtime lookup | [`impact_grid.py`](../../scripts/trajectories/impact_grid.py), [`obsv_adapter.py`](../../scripts/trajectories/obsv_adapter.py), [`obsv_runtime.py`](../../scripts/trajectories/obsv_runtime.py) | Builds exploratory raw-category joint deltas from `obsv`; the runtime maps supported event types to same-name categories and requires an exact choice universe. |
| Current-feed event log | [`snapshot_event_log.py`](../../scripts/trajectories/snapshot_event_log.py) | Uses shared occurrence coding, quarantines unresolved repeated stories, takes explicit exposure dates, and reports descriptive mixed-feed rate/count diagnostics for the mechanics pilot. |
| Mechanics trajectory engine | [`trajectory_engine.py`](../../scripts/trajectories/trajectory_engine.py), [`simulate_pilot.py`](../../scripts/trajectories/simulate_pilot.py) | Runs 500 sequential 20-week paths from real bundled inputs, samples one rate/type mix per path, draws story shift vectors, and compares no-impact, week-only and permanent opinion memory, with drift and bound-correction diagnostics. The lineup is fixed; this is a mechanics demo, not a forecast. |
| Historical diagnostics | [`historical.py`](../../scripts/trajectories/historical.py), [`historical_report.py`](../../scripts/trajectories/historical_report.py) | Scores source-archive forecast snapshots and a same-pollster/same-lineup one-step poll persistence baseline. |

The backend runner composes event generation, registered voter shares, type and intensity responses, and structural withdrawal rows. The [2027 run](2027-conditional-run.md) executes 20 conditional paths. Only one event used a nonzero synthetic response. Historical incidence and impact validation remain unresolved. The older 500-path mechanics run remains separate historical work and does not create ontology events.

## Historical data and what it teaches

The local source copies are in [`data/trajectories/historical/`](../../data/trajectories/historical/README.md). They contain 2017 and 2022 poll series, election results, available source timelines, and licensing notes from [D'après les sondages](https://dapreslessondages.fr/donnees/). The 2017 data derive from Depuis1958 / contributors under CC BY-SA 3.0 FR; 2022 derives from NSPPolls under MIT. Keep the included [`LICENCES.md`](../../data/trajectories/historical/LICENCES.md) and source attribution with redistributed derivatives.

| Election | Poll records | Listed timeline events | Matched consecutive poll pairs | Candidate-poll comparisons | Persistence MAE | Mean gap |
|---:|---:|---:|---:|---:|---:|---:|
| 2017 | 188 | 15 | 74 | 750 | 0.85 percentage points | 8.7 days |
| 2022 | 471 | 0 | 187 | 2,217 | 0.68 percentage points | 11.6 days |

The persistence baseline predicts that the next poll equals the previous poll for the same pollster and exact tested candidate set, with a 3–35 day gap. Its MAE includes poll sampling and house noise. It is not latent voter movement, and the two rows are not a fair comparison of forecast quality because the poll designs and samples differ.

The archive also has 29 dated source `victoire` forecasts per election. Against the official second-round winner, their mean Brier scores are 1.010 (2017) and 0.059 (2022); 2017 mean log loss is unbounded because some snapshots assigned the eventual winner zero probability, while 2022 mean log loss is 0.194. These are repeated forecasts of one result per election, not 58 independent episodes. Both elections ended with the same winner, so they cannot establish broad calibration.

For archived first-round share intervals, average coverage of the final ballot is 38.9% in 2017 and 52.0% in 2022. Among represented candidates, stored-interval coverage is 66.7% and 48.1%, and median absolute error is 5.20 and 5.89 percentage points. The intervals' nominal coverage level is unspecified. These are descriptive checks of the archive's forecasts, not a validation result for this simulator.

**What can be learned:** file ingestion, candidate-lineup matching, chronology, one-step poll scoring, and a simple baseline that any richer predictor should beat in whole-election holdouts.

**What cannot be learned from these two archives:** a complete event rate, category or phase event rates, causal event impacts, or a many-parameter persistence model. One event timeline is short and curated; the other is empty. A poll movement near an event does not label the event as its cause.

## Event frequency: simple, pooled, and conditional on the log

The current feed snapshot is an **unaudited feed-proxy diagnostic**, not a rate of politically relevant events. There are 300 rows and 284 story IDs. The shared identity policy quarantines all 32 uncoded rows in repeated story groups, leaving 268 singleton source-row proxies. Explicit `occurrenceId` coding can later merge duplicate reports or split distinct updates in one thread. Never infer one occurrence from a shared story ID alone.

The inclusive exposure window is declared in [`feed-observation-policy.json`](../../data/trajectories/feed-observation-policy.json): September 1–November 30, 2026 (13 weeks), including quiet boundaries. Its completeness is unverified. Any source row outside it causes an error rather than silently changing the denominator. Exclusions and grouping hashes are shared between the rate and impact adapters.

For the mixed-feed mechanics pilot, the current log produces $N$ retained proxies over $W$ weeks. The pilot samples one path-level rate and raw-category mix:

$$\lambda_p\mid D\sim\mathrm{Gamma}(N+\tfrac12,\;\operatorname{rate}=W),\qquad
\boldsymbol\pi_p\mid D\sim\mathrm{Dirichlet}(N_1+\tfrac12,\ldots,N_J+\tfrac12).$$

The Gamma uses shape/rate form. `trajectory_engine.py` draws weekly counts, then samples raw categories and stored opinion-impact vectors. It does not construct ontology event records or apply campaign-state rules. The weekly campaign path uses the same parameter class but requires `campaign_dependent` scope; it is not called by the mechanics pilot.

The half-counts are weak-prior conventions, not estimates from the election archive. The snapshot-derived posterior mean, 20.65/week, is conditional on the collection process and inclusion rules of this feed. Its uncertainty does **not** account for missing stories, editorial selection, changes in collection, or raw-to-canonical category mapping. It is not a national campaign-event rate and does not drive the weekly ontology demo.

The full-week count variance/mean ratio is 2.06; only 1.63% of 10,000 pooled-model replicas were at least that dispersed. Audit coverage and identities first, then compare one simple count alternative before introducing phases, actor hazards or a large model. This check is not a fitted alternative or a calibration claim.

## Event impact: available evidence and its limits

The revised grid has 247 usable global impact records after shared identity exclusions. Version 2 uses `occurrenceCount` and `occurrenceImpactVectors`; these are occurrence proxies, not independent human observations. Explicitly coded duplicate reports are averaged within their occurrence. Singleton rows remain unaudited; missing analyses can make the retained impact subset selective. `occurrencesWithoutImpact` records that gap.

Joint vectors keep all candidate components and abstention together. Their between-proxy bootstrap variation is model-output variation, not human sampling uncertainty or causal uncertainty. Marginal stored `lo`/`hi` values are never sampled independently. Resampling assumes exchangeability and ignores dependence. These inputs are suitable for wiring and stress tests only.

The next defensible impact dataset is paired event/control outputs for a defined canonical event grid (type × a small number of intensity levels, plus only context fields that change the intervention). Save each paired joint candidate shift vector and provenance. Bootstrap at the independent unit actually sampled (for example persona, phrasing, or event story); preserve vector pairing and sum-to-zero. Do not equate event category with a causal treatment until the intervention is well-defined.

Keep the two controls distinct. The event impact needs an event-vs-no-event contrast for the same persona/seed. An A/A test uses identical inputs in both arms and should return zero; it is pipeline QA when the model or aggregation changes. It is not a neutral-event effect to subtract from every grid cell. Sensitivity runs are a third thing: they stress named ontology events across observed or explicitly supported ranges. The existing permanent-vs-week-only pilot tests memory assumptions; it does not yet test event-intensity sensitivity.

## Historical withdrawal example: Jadot → Hamon

The 2017 Ipsos/CEVIPOF panel provides an observed destination mix for a **withdrawal with endorsement** event. Yannick Jadot announced on February 23 that he was withdrawing in favor of Benoît Hamon; party members approved the agreement on February 26. The panel compared prior intentions from February 7–12 with stated intentions from March 1–5. Among respondents who had previously intended to vote for Jadot, the published destination shares were:

| March stated intention among prior Jadot supporters | Share |
|---|---:|
| Benoît Hamon | 41% |
| Abstention, blank, or null | 22% |
| Emmanuel Macron | 20% |
| Jean-Luc Mélenchon | 11% |
| Another candidate | 6% |

These shares sum to 100% and describe the conditional destination mix for prior Jadot supporters. They can inform $T_{\text{Jadot}\to j}$ for this specific **withdrawal-plus-endorsement** scenario, but cannot yet be used as a calibrated row: the published figure does not specify whether its denominator matches the model's registered-voter share basis. Also, 41% does not mean Hamon gained 41 percentage points nationally. In the same report, Hamon's expressed-intention share moved from 14.5% to 14.0%; the report decomposes this as +3.0 points of transfer gains, −3.5 points of transfer losses (including +1.0 point attributed to former Jadot supporters), and zero net change from mobilization. This shows how the endorsement can route some support to Hamon while his total share falls because of other movements.

The report states that 14,941 people answered both panel waves, but it does not publish the prior-Jadot subgroup denominator or an uncertainty interval for this mix. It records intended votes, not ballots. Withdrawal, endorsement, and other intervening campaign events are not separately randomized, so this is not a causal estimate of withdrawal alone. Preserve the observation and its provenance; harmonize its denominator and obtain uncertainty from source microdata or comparable surveys before using it as a numeric $T$ row. Do not treat it as a universal withdrawal rule. The state transition removes Jadot from the active lineup; a validated transfer row separately routes his current modeled share. Any additional persuasion effect belongs in the event-impact lookup, not in $T$.

Sources: [Ipsos / CEVIPOF / Fondation Jean-Jaurès / Le Monde, March 2017 report](https://www.ipsos.com/sites/default/files/files-fr-fr/doc_associe/rapport_cevipof_fjj_-_eef2017_vague_mars_ipsos_lemonde_-_publication.pdf) (transition and vote-change decomposition); [Le Monde, February 23, 2017](https://www.lemonde.fr/election-presidentielle-2017/live/2017/02/23/en-direct-posez-vos-questions-sur-l-actualite-politique_5084024_4854003.html) (withdrawal announcement); [Le Monde, February 26, 2017](https://www.lemonde.fr/politique/article/2017/02/26/presidentielle-les-electeurs-ecologistes-approuvent-a-pres-de-80-l-accord-entre-hamon-et-jadot_5085810_823448.html) (approval of the Hamon–Jadot agreement). See the [visual case study](jadot-withdrawal-case-study.html).

## What the 500 × 20 run does, and what it shows

The saved run uses 500 paths × 20 weeks (seed 20261206), with one rate and mix per path. It averages 20.62 category/vector draws per week and 412.316 per path. The lineup remains fixed; this runner does not use ontology/thread sampling or update from new polls.

The paired sensitivity cases are **no effect**, **week-only**, and **permanent**. They are assumptions, not estimated persistence or bounds on outcomes. The run validates source and grouping hashes, rejects a stale observation policy, and records input content hashes.

**Observed failure:** all category-average effects increase abstention. Their expected pre-clipping additive drift is 5.77 percentage points/week. Initial abstention is 27.9%; final means are 27.9% (no effect), 33.8% (week-only), and 96.2% (permanent). Bound corrections are counted in `realismDiagnostics`. The artifact says `forecastReady: false`. Keeping the simplex valid does not make these outputs realistic. Investigate impact generation and additive reuse; do not hide the failure through post-hoc centering, decay or bounds.

## Delayed feedback and learning design

Treat each historical election as one episode. Freeze each forecast with its timestamp, data cutoff, candidate lineup, parameters, and seed. Score weekly forecasts only against later compatible polls through an observation model that accounts for sample size, house effects, and overlapping poll dependence. Score the terminal predictive distribution against official election results. When evaluating a held-out election, fit no parameters from any week in that election.

The useful reinforcement-learning analogy is the episode boundary: many forecasts are made during the campaign, then a terminal outcome arrives. That terminal score can update a small set of broad parameters or clone weights, but it does not identify which event caused the error. Eligibility traces would distribute credit by a chosen decay rule; they do not establish causal attribution. Begin with proper predictive scores against declared baselines and update only under a predeclared rule. With only two historical election episodes, keep updates diagnostic and avoid fitting a large parameter vector.

For clone selection, compare fixed configurations as hyperparameters. For each historical campaign $r$, run $K$ paths under clone $m$ with the same $\theta_m$ throughout that batch, then compute the campaign's frozen weekly and terminal scores. Repeat for each clone and each training election. Select a clone or small ensemble using whole-election validation, then lock it before testing the next election. Path randomness estimates a clone's predictive distribution; it does not create independent historical evidence. A 2017-fit/2022-test split is conceptually correct only if the 2022 event chronology is reconstructed. The available 2022 file has no listed events, so the existing archive cannot run this event-conditioned holdout yet. If 2022 is used to pick parameters, it becomes training data rather than a test.

The existing 500 × 20 mechanics run serves a different purpose: it samples an event-rate/type distribution and stress-tests opinion memory using current snapshot data. It does not compare fixed clones and supports no best-parameter claim. With only two election episodes and sparse/incomplete event histories, any historical clone search today would be underpowered and likely to overfit. Build more consistently coded episodes before treating the selected clone as a preset.

## Reproduction and tests

From the repository root:

```bash
python3 -m scripts.trajectories.historical_report
python3 -m scripts.trajectories.snapshot_event_log
python3 -m scripts.trajectories.obsv_adapter
npm run test:trajectories
npm run demo:events
python3 -m scripts.trajectories.simulate_pilot
```

The final command reruns the seeded 500 × 20 mechanics demo and rewrites its JSON artifact. It is the slowest step. The focused suite checks the event ontology, rate model, sequential event sampling, opinion transitions, impact-grid adapter, historical scoring, and mechanics engine.

## Library choices

The current code uses `dataclasses`, `enum`, `json`, `random`, and `unittest`. No third-party library is needed for the present scale or for the artifacts above. NumPy's seeded random generator becomes reasonable if profiling shows that a larger path budget needs vectorization. SciPy may help if the observation likelihood or uncertainty calculations grow beyond simple, tested routines. Pydantic is not justified for these local, controlled JSON artifacts yet; a state-machine framework would add little to explicit STRIPS rules and invariants. Add dependencies when measured complexity warrants them.

## Work still required for a forecast-capable system

1. Review and map current feed categories into a versioned event ontology; validate actor, intensity, occurrence identity, and event time.
2. Connect scheduled structural forks and the sequential ontology sampler to each path's campaign state, so candidate eligibility changes the future event set and opinion universe.
3. Implemented the versioned ontology and intensity response contract and paired artifact builder. The [2027 batch](../../data/trajectories/impact-library/paired-opinion-batch-v1.json) now populates the library, with major quality limits described in [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md). The legacy catalog remains for exact identity or reviewed replay.
4. Define and estimate the poll observation model, then replay historical event streams and score one-step poll and terminal predictions under whole-election holdouts.
5. Estimate only the persistence/impact-scale parameters that those held-out episodes can identify; retain uncertainty and compare against simple baselines.
6. Keep transfer rows limited to structural candidate withdrawal. Ordinary generated events resolve a paired aggregate impact by ontology type and intensity; the UI must not present an ordinary effect as a vote-transfer matrix.

These are explicit gaps in the current run, not hidden assumptions in its reported output.
