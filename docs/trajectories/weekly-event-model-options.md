# Weekly event generation: model options and implementation decision

Recorded 10 December 2026. This is the design/handoff for the discussion about history conditioning, sparse weekly observations, pretrained forecasting, and rule-based participant assignment.

**Decision:** implement the smallest Option-1 experiment, evaluate it chronologically, and retain the existing default unless evidence supports promotion. Option 2 is documented for later; no pretrained model is installed or run. The current comparison does not support replacing the baseline. See the [generated comparison](../../data/trajectories/historical/events/benchmark/france-2017-option1-comparison.md) and its [full JSON](../../data/trajectories/historical/events/benchmark/france-2017-option1-comparison.json).

**Data-first evaluation gate, agreed 10 December:** defer Option 2 while completing the historical observation panels and rerunning the baseline/Option-1 comparison across campaigns. The current result is an implementation and annotation-series diagnostic, not sufficient evidence to select a general event model. Retaining the baseline is a provisional operational choice, not a finding of memorylessness or model superiority. See the [historical data completion and evaluation plan](historical-data-completion-plan.md).

## Shared representation and scope

Keep weekly bins. Each reviewed event has an onset week, ontology type, stable episode-local participant/target identifiers, attributes, and provenance. Aggregate new arrivals into broad family counts and retain the typed records for event construction. Empty source coverage is unknown; zero collected annotations is not a verified event-free week. Do not join disjoint campaign windows as consecutive weeks.

Names are not predictive features. Maintain participant identity, status, roles and relationships under consistent placeholder identifiers throughout an episode. A learned participant model would require consistent episode-level relabeling and an as-of roster; it must not receive the eventual candidate list in advance. The implemented count model receives no names or identities. Its constrained demonstration uses `candidate_1`, `candidate_2`, and `candidate_3`.

Use the existing two arrival populations for compatibility: campaign-dependent events and planned-sequence arrivals (26 context events plus one legal-case opening in the 2017 window). Existing legal follow-ups are excluded from arrival targets and continue through their separate stage mechanism. The existing campaign stream includes debates and primary results; moving known fixtures out of that stream requires recoding targets and is deferred, not silently performed here.

## Option 1: a small Bayesian count regression

For arrival family f and week w:

\[
N_{f,w}\mid\lambda_f,\beta_f,H_{w-1}
\sim\operatorname{Poisson}\left(\lambda_f\exp(x_{f,w}^{\mathsf T}\beta_f)\right).
\]

The smallest implementation has three features:

| Feature | Definition | Purpose |
| --- | --- | --- |
| Calendar | `(week_index - 9.5) / 10` in the fixed 20-week window | A parsimonious campaign-time trend |
| Recent own events | `log(1 + mean of the preceding up-to-four own-family counts))` | Persistence or inhibition within an arrival family |
| Previous other events | `log(1 + other-family count in the preceding week))` | One cross-family history effect |

All inputs precede the predicted week. The two families' current-week predictions do not use one another's current-week realizations. No arbitrary within-week historical order is manufactured. The calendar scale is a declared study-window constant, not a normalization estimated from future targets. Week zero conditions the lag features and is omitted from the regression likelihood; pre-window events are not invented as zeros.

The baseline-rate prior is `p(lambda | beta) proportional to lambda^(-1/2)`. For each slope vector:

\[
\lambda_f\mid\beta_f,D
\sim\operatorname{Gamma}\left(\sum_w N_{f,w}+\tfrac12,
\operatorname{rate}=\sum_w\exp(x_{f,w}^{\mathsf T}\beta_f)\right).
\]

To keep this small prototype dependency-free and integrate uncertainty without an optimizer or MCMC convergence problem, each slope has explicit finite prior masses proportional to `exp(-beta^2 / (2*s^2))` on `[-1, -.75, -.5, -.25, 0, .25, .5, .75, 1]`, with primary `s=.35`. This is a declared finite Bayesian model, **not an exact continuous Gaussian regression posterior**. Enumerating its 729 slope configurations and analytically integrating the Gamma rate gives deterministic predictive probabilities. There is no plug-in coefficient estimate. Posterior boundary mass is reported to expose grid limitations. Broader/narrower priors (`s=.5`, `.2`) are sensitivity checks, not values selected by the evaluation scores.

The alternative models use exactly the same rate prior: zero slopes for the memoryless matched baseline, or only the calendar slope for the timing ablation. A separate operational baseline uses *all* earlier weeks, matching the current Gamma–Poisson estimator. This distinguishes history effects from the loss of the initial conditioning observation.

This experiment does not estimate cross-election random effects or every pairwise event-type dependency. The two arrival families are fitted separately. Type allocation retains the existing regularized Dirichlet/Categorical head. More detailed history-conditioned type allocation, partial pooling across campaigns/types, eligibility covariates, and negative-binomial residual dispersion require additional data and are deferred. Many zeros alone do not justify adding a hurdle or zero-inflation component.

Poisson/negative-binomial time-series regression with covariates and lagged observations is an established approach: [Liboschik, Fokianos and Fried (2017)](https://www.jstatsoft.org/article/view/v082i05).

## Option 2: frozen Chronos-2 and a count adapter

Provide related broad-family weekly count series and known calendar covariates to pretrained Chronos-2. Keep the pretrained weights frozen. Obtain next-week forecast quantiles and feed a small selection of those quantiles into a regularized Poisson count adapter, optionally alongside calendar variables. The adapter supplies a proper distribution over `0, 1, 2, ...`, after which the downstream pipeline is identical to Option 1.

This adapter is a proposed component to build and validate, not an already available Chronos capability. Rounding a median discards uncertainty. Chronos-2 quantiles alone do not specify a coherent joint integer path across event families and weeks. A Poisson adapter would model its own count uncertainty; it would not recover the pretrained model's complete posterior uncertainty. Chronos must improve on the count baseline in held-out evaluation to justify the extra machinery.

Chronos-2 is a 120M-parameter pretrained model supporting multivariate series and covariates with quantile output: [official model card](https://huggingface.co/amazon/chronos-2). Its pretrained temporal patterns may help, but performance on sparse political annotation counts has not been demonstrated here. Twenty weeks do not justify fine-tuning its full weights.

Other candidates checked during design:

| Candidate | Possible use | Relevant limitation |
| --- | --- | --- |
| [Chronos-T5 Tiny](https://huggingface.co/amazon/chronos-t5-tiny) | Approximately 8M parameters; sampled numerical trajectories for a cheap comparison | Univariate; numerical samples still need count support and calibration |
| [FIM-PP](https://huggingface.co/FIM4Science/fim-pp) | Event-native marked temporal point-process inference, up to 22 marks | Exact event-time context differs from weekly event bags; do not invent timestamps to fit its interface |
| [Moirai-2 Small](https://huggingface.co/Salesforce/moirai-2.0-R-small) | Another pretrained quantile forecaster | Released under CC-BY-NC-4.0; count/path adaptation still required |
| [EventFM preprint](https://arxiv.org/abs/2612.08454) | Recent event-sequence foundation-model direction | A downloadable checkpoint was not verified during the 10 December review |

Pretraining supplies assumptions learned elsewhere, not missing local historical observations. Sparse subtypes should not each receive a large independent forecasting model by default.

## From occurrence forecasts to complete events

```mermaid
flowchart TD
  D[Reviewed typed events and coverage] --> H[Weekly history, current state, as-of calendar]
  H --> A[Option 1: count regression]
  H --> B[Option 2: frozen Chronos-2 and count adapter]
  A --> N[Sample arrival counts by family]
  B --> N
  N --> T[Allocate event types]
  T --> P[Assign eligible participants]
  P --> V[Fill type-specific attributes]
  V --> E[Validate and apply weekly events]
  E --> S[Update state and event history]
  S --> H
  H --> F[Separate calendar fixtures and legal follow-ups]
  F --> E
  R[Shared consistency rules] -.-> N
  R -.-> T
  R -.-> P
  R -.-> E
```

1. **Occurrence:** predict count probabilities, not a single rounded mean. A sparse family can legitimately assign most mass to zero while retaining positive probabilities of one or more arrivals.
2. **Type:** allocate each sampled family count to ontology types. The initial head uses the existing type prior rather than fitting a new neural sequence model.
3. **Participants:** hard rules determine validity and identity continuity. Explicit heuristic weights choose among valid instances. Political preference assumptions are not hard impossibility constraints or learned facts. The implemented comparison reuses the existing uniform choice among valid instances.
4. **Attributes:** existing type-specific builders supply identifiers and structured details. A later learned attribute distribution needs corresponding reviewed examples. No new electoral-impact model is inferred from arrival counts.
5. **Application:** use the ontology and legal-thread engine to validate events and update state. Internal order is an explicit simulation convention, not a learned order within a weekly bag.
6. **Feedback:** draw one uncertain coefficient vector, baseline rate and type mix per family per trajectory; recompute means each week from the evolving path. Generated history contains actual emitted campaign events and new planned arrivals, not legal follow-ups or future historical counts.

The diagram is the target architecture. The current implementation deliberately retains existing availability thinning: invalid requested types leave unused slots, which are counted explicitly. It does **not** condition the count distribution on all state/capacity constraints upstream. Changing that probability law requires a separate target/likelihood design; silently redrawing until a request becomes feasible would change the distribution. Therefore the report separates raw arrival forecasts from final constrained emissions and does not claim that annotation-fitted request rates calibrate emitted events.

## Implemented evaluation and outcome

The available 2017 window has 20 campaign arrivals, 27 planned arrivals and two separate legal follow-ups. Its coverage and first-known timestamps are incomplete. This is a development annotation-series experiment, not historical incidence estimation or a blind as-of backtest.

Use weeks 0–7 as initial history, then forecast weeks 8–19 one at a time. At each origin fit only earlier targets. The next origin receives the next observed annotation week, as in expanding-window forecasting. There are 12 scored weeks per stream within one campaign, not 12 independent elections. No hyperparameter is selected from those scores. Report discrete CRPS, negative log predictive probability and the Brier score for zero counts.

Separate 12-week rollouts freeze the fit at week 8, use fictional participant state, retain the existing exploratory legal point parameters, and consume generated history thereafter. These rollouts test wiring, validity, thinning and stability; their descriptive scores do not establish historical forecasting accuracy.

The primary run (`s=.35`) gives these next-week CRPS values (lower is better):

| Arrival family | Operational Gamma–Poisson baseline | Option 1 | Option-1 change |
| --- | ---: | ---: | ---: |
| Campaign-dependent | 0.903524 | 0.905097 | 0.17% worse |
| Planned/context arrivals | 0.473133 | 0.496021 | 4.84% worse |

Against the matched baseline, Option 1 improves campaign CRPS by 2.40%, but calendar-only achieves essentially the same score. History slightly worsens CRPS relative to calendar-only for both families. Both negative log score and zero-count Brier also favor the operational baseline over Option 1 for both families. These numerical results do not prove memorylessness; they show that this specific small history model has not earned promotion on the available data.

**Retain the current baseline.** The next evidence milestone is complete reviewed weekly coverage and additional campaign windows, followed by whole-campaign holdouts. Do not increase model complexity or tune repeatedly against these same 12 weeks to manufacture a gain.

## Run and inspect

```bash
npm run data:compare-option1
npm run test:trajectories
npm run data:calibrate-france-2017
npm run data:check-historical-calibration
```

The standalone comparison rebuilds its annotation inputs in a temporary directory, preserves canonical data, and writes the adjacent JSON/Markdown report. The calibration runner also generates and fingerprints those reports in its staged dependency graph. No extra numerical dependency is required. The existing `demo:events` default is unchanged.

Verification on 10 December: 160 trajectory tests passed, including nine new checks for conjugate baseline equivalence, finite-prior integration, exclusion of future targets, recovery of a synthetic signal, legal participant continuity, once-per-path parameter sampling, generated-history feedback, and request accounting. The primary stress run completed 64 paths per model (128 total) with no failures. Test output is preserved in [option1-test-results.txt](option1-test-results.txt).

Implementation: [count model](../../scripts/trajectories/sparse_count_model.py), [comparison and constrained paths](../../scripts/trajectories/historical_sparse_count_comparison.py), and [regression tests](../../tests/trajectories/test_sparse_count_model.py).
