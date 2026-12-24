# Stateful OBSV responses on campaign paths

**Purpose.** This note specifies the respondent-level mechanism needed to apply event responses sequentially without treating a fixed aggregate precompute as valid at every later campaign state. It distinguishes the intended panel contract from the aggregate-delta runtime already documented in the [opinion engine plan](opinion-engine-implementation-plan.md). Do not describe the stateful mechanism as supported until the implementation status below and its executable checks are updated against the code.

## Why the aggregate precompute is insufficient

The current aggregate library stores a mean event-minus-control vector, such as
\(\bar\delta_e = J^{-1}\sum_j(y_{j,e}-b_{j,e})\), and applies it to the path's
current share vector. This is a fixed aggregate response. It does not retain
which personas are exposed, their current opinions, or how their responses
change after earlier events. Reapplying that same delta at later states assumes
the response is invariant to campaign history. It can also become infeasible
even if each original respondent vector was valid.

The respondent panel below makes path state explicit. It is a synthetic
scenario mechanism, not a population survey, causal estimate, or empirical
model of voter behavior.

## Contract and notation

Let \(K\) be the fixed choice universe, including candidates, abstention and
`other`. Each panel member \(j=1,\ldots,J\) has an opinion-share vector
\(x_{j,t}\in\Delta^{K-1}\) immediately before event \(e_t\), where
\(\Delta^{K-1}=\{x:x_k\geq0,\sum_{k\in K}x_k=1\}\). The panel has fixed
nonnegative weights \(w_j\) with \(\sum_jw_j=1\). Its aggregate is

\[
p_t=\sum_{j=1}^{J} w_jx_{j,t}.
\]

### Inputs

1. **Initial panel:** persona IDs, descriptions or stable persona references,
   initial states \(x_{j,0}\), weights \(w_j\), choice-universe version and
   source/sample provenance. The required invariant is
   \(p_0=\sum_jw_jx_{j,0}\), within a declared numeric tolerance, against the
   requested baseline. The current synthetic persona files do not provide
   survey-design weights. Use equal weights \(w_j=1/J\) unless a versioned
   panel explicitly contains defensible weights; do not imply that equal
   weights make the synthetic panel nationally representative. If the panel
   cannot reproduce the baseline, the mismatch must be reported or the run
   must fail; silently calibrating persona vectors changes the input data.
2. **Ordered event:** the actual event occurrence and its structured context,
   as emitted by the path, plus the active choice universe at that time.
3. **Exposure:** a per-person value \(z_{j,t}\in[0,1]\), with provenance and
   an explicit meaning (for example, modeled reach or probability of being
   affected). If exposure is represented as binary membership,
   \(z_{j,t}\in\{0,1\}\). Unknown exposure is unavailable; it is not silently
   set to zero. A sampled exposed subpopulation must be drawn from the frozen
   general panel using a declared selection rule and seed, and its size,
   composition and selection rule must be recorded. That sample size is the
   exposed subset, not a new unweighted population to aggregate on its own.
4. **OBSV response:** for each exposed persona, the current state \(x_{j,t}\)
   and event \(e_t\) are supplied to OBSV. OBSV returns a complete valid
   distribution \(y_{j,t}=T_j(x_{j,t},e_t)\in\Delta^{K-1}\), under a prompt and
   model version. It may return the updated vector directly or a delta
   \(d_{j,t}\) that is validated by requiring
   \(y_{j,t}=x_{j,t}+d_{j,t}\in\Delta^{K-1}\) and
   \(\sum_kd_{j,t,k}=0\). A delta outside the simplex is rejected; it is not
   clipped or renormalized into a different response. In the current OBSV API,
   the modeled choice set is the listed candidates plus abstention. The adapter
   passes the current state conditional on those represented choices and holds
   that persona's `other` share fixed when it restores the full registered-voter
   vector. This is an explicit limitation; it does not estimate event-driven
   movement into or out of `other`. Before returning the supplied full baseline,
   the adapter checks the provider's raw no-event vector for the exact represented
   roster, finite nonnegative simplex shares, and agreement within `1e-8` per choice
   with the supplied current state conditional on represented choices. A malformed
   or mismatched response is unavailable; it is not normalized into agreement.

### Update and output

The event-conditioned state update is

\[
x_{j,t+1}=(1-z_{j,t})x_{j,t}+z_{j,t}y_{j,t}
          =x_{j,t}+z_{j,t}(y_{j,t}-x_{j,t}).
\]

For \(z_{j,t}=0\), the persona is unchanged. For \(z_{j,t}=1\), the full
OBSV response is used. Because this is a convex combination of two simplex
vectors, \(x_{j,t+1}\) remains a simplex vector. Keep the same panel and
weights at every time step; do not resample the whole population after each
event. The aggregate output is

\[
p_{t+1}=\sum_jw_jx_{j,t+1}
       =p_t+\sum_jw_jz_{j,t}(y_{j,t}-x_{j,t}).
\]

This weighted aggregation also remains in the simplex. Persist the before and
after persona states or an equivalent replayable state artifact, exposure,
response provenance, weighted aggregate, validation results and event-level
hashes. The aggregate delta is now the consequence of persona-level responses
and exposure; it is not independently injected as another effect.

Structural roster changes (withdrawal, activation, disqualification) need a
separate, explicit operation on every panel state before the next event. They
must preserve each simplex vector and must not be conflated with OBSV's
ordinary-event response. If no compatible structural rule exists, the path is
unavailable or rejected.

## Precomputation and online fallback

Precomputation is a cache for OBSV work, not permission to reuse a response at
an incompatible state. A cache entry may be reused only when its key matches
the response's substantive inputs: persona/panel version, full ordered event
context and intensity, exact input state (or a deliberately defined and
validated state bucket), exposure treatment, choice universe, prompt/schema,
model and relevant code versions. Hash canonicalized inputs. Store the returned
persona vector, not only a mean delta, so that exposure and aggregation remain
replayable.

When a semantically suitable precompute is absent, call OBSV online with the
current state and event. Do not select by title similarity or silently reuse a
response generated from a different state. If online calls are unavailable,
record the event response as unavailable; do not substitute a fixed aggregate
delta unless the run explicitly selects the legacy aggregate mode and labels
its state-invariance assumption.

Exact-state cache keys can have low hit rates as the path state evolves. A
coarser state bucket can improve reuse only after a separately evaluated rule
shows that bucketed responses are adequate and preserves simplex validity.
Until then, state bucketing is aspirational and must not be presented as a
validated optimization.

## Evaluation and audit requirements

At minimum, a stateful run should check:

- The initial weighted panel matches the requested baseline and all weights,
  states and choice keys are valid.
- Every event uses the pre-event persona state, not the initial state or a
  state from another path occurrence.
- Exposure values and selection are present, bounded, and reproducible; an
  unknown value remains explicitly unknown.
- Every OBSV output is finite, complete and in the simplex; every update and
  aggregate remains in the simplex without clipping or renormalization.
- A zero-exposure event is an identity update; zero response is not inferred
  from missing exposure or missing OBSV output.
- Replay with the frozen panel, event path, exposure, cache records and model
  artifacts reproduces the same states and aggregate trace.
- Held-out evaluation splits by event/context and, where possible, by persona
  sample and time. Report comparisons with persistence, sensitivity to
  panel/exposure/prompt choices, uncertainty across independent panel draws,
  and coverage. Repeated model calls on the same small panel are not
  independent population samples.

Even if all checks pass, the result is a model-conditional synthetic scenario.
It does not establish representativeness, actual voter reactions or causal
effects. Campaign use also requires refreshed, reviewed event context and
baseline inputs; technical replayability alone does not establish 2027
readiness.

## Using the opt-in 2027 CLI workflow

The Python path API accepts a fixed `PersonaPanel`, an explicit exposure
policy, and a response callback. The 2027 command exposes that path through a
local TypeScript bridge to OBSV. The strongest available interim weights use
INSEE 2022 resident-adult population by region, sex and age, calibrated over
the larger synthetic frame. They are **adult-population proxy weights**, not
registered-voter survey weights. In the current frame, 72 supported cells
cover 96.8% of the INSEE adult-population target **within the source's
France-hors-Mayotte scope**; Corsica and DROM cells without persona support
remain outside the represented frame. Calibration does not repair selection
bias in the synthetic personas or differences between residents and
registered voters.

Build the weight sidecar and panel:

```sh
npm run data:download-population-weight-sources

npm run data:build-population-weights -- \
  --index data/radar/complete-communes-calibrated-v5.jsonl \
  --source data/radar/raw/TD_POP1A_2022_csv.zip \
  --departments data/radar/raw/v_departement_2026.csv \
  --level region --out data/radar/2022-adult-population-weights.jsonl

npm run scenario:build-persona-panel -- \
  --baseline data/trajectories/impact-library/registered-baseline-2027-v1.json \
  --persona-index data/radar/complete-communes-calibrated-v5.jsonl \
  --population-weights data/radar/2022-adult-population-weights.jsonl \
  --size 2000 --seed panel-v1 \
  --output /tmp/persona-panel.json

npm run scenario:exposure-plan-template -- \
  --panel /tmp/persona-panel.json --sensitivity \
  --output /tmp/exposure-plan-sensitivity.json
```

The panel builder samples deterministically within each supported region × sex
× age cell, weights the panel to INSEE cell totals, and then calibrates
candidate-plus-abstention states to the frozen aggregate baseline. It holds
each persona's `other` share fixed. The artifact records weight basis, cell
coverage, Kish effective sample size, and the population-weight input hash.
These are poststratification weights for a synthetic scenario, not weights
from a population survey.

The sensitivity-plan command creates usable `none`, `half` and `full` reach
cases for every ordinary event type/intensity cell. Select one reach case at
the start of a path; that assumed rate stays fixed throughout the path. For
each event occurrence, the system selects a reproducible weighted subset by a
stable hash of occurrence and persona ID. The `half` case targets half the
panel's total weight, using a fractional boundary persona if needed. These
cases are **not estimates**. The profiles contain no personal
media-consumption or event-awareness measures, so the same reach rates are
used across event types and intensities. Run all three with the same path
seeds to see how strongly the results depend on reach. Structural roster
events remain separate.

Current generated artifacts: the [weighted 2,000-person panel](../../data/trajectories/persona-panel/weighted-panel-2027-v1.json)
and [reach-sensitivity plan](../../data/trajectories/persona-panel/exposure-sensitivity-2027-v1.json). Dated note, 18 December 2026: the explorer runs use a separate 200-persona panel ([explorer-panel-200-v1.json](../../data/trajectories/persona-panel/explorer-panel-200-v1.json)); the 2,000-person panel remains the input of the frozen offline path.
The panel reproduces the frozen aggregate baseline with a maximum absolute
calibration residual of `2.1e-11`; that is a construction check, not evidence
that the personas represent voters or that the impact responses are accurate.

For example, run the `half` reach sensitivity case:

```sh
npm run scenario:run-2027 -- --paths 1 --seed 2027 \
  --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json \
  --stateful-panel \
  --panel data/trajectories/persona-panel/weighted-panel-2027-v1.json \
  --exposure-plan data/trajectories/persona-panel/exposure-sensitivity-2027-v1.json \
  --exposure-scenario half \
  --online-obsv --allow-unavailable --output /tmp/fr-2027-panel-run
```

`--online-obsv` calls OBSV only for exposed personas without an exact paired
precompute for the full event context, persona and current state. Provider
responses are recorded with their evidence boundary and diagnostics. The
local `.env` or `.env.local` must contain the configured provider credential;
this option makes real model calls. `--exposure-scenario` is required for a
scenario-assumption plan. The summary records the assumption and never calls
it measured reach. `--allow-unavailable` writes a clearly incomplete
diagnostic when a policy or provider response is missing.
Omit it to fail closed. The output remains `releaseReady: false` regardless
of technical completion.

For direct library callers, `run_coupled_demo` and `run_coupled_path` accept
the same three matching inputs:

```python
run_coupled_demo(
    persona_panel=panel,
    panel_exposure_policy=lambda event, panel: {persona_id: 1.0 for persona_id in panel.persona_ids},
    panel_response=obsv_callback,
    ...,
)
```

The example exposure is a plumbing fixture, not a recommended campaign
exposure assumption. A production policy must return an explicit value for
every panel member and document how exposed members are selected. The OBSV
callback receives only positive-exposure personas without an exact paired
precompute match; it returns one complete conditional event vector per ID.
`evaluateCurrentStateEvent` is the TypeScript API for that OBSV call, and
`ObsvNodeBridge` provides the JSONL Python-to-TypeScript connection. Invalid
vectors fail closed, and missing exposure or a provider failure is recorded as
unavailable. The workflow does not invent campaign reach or contextual
evidence.

## Implementation status (2026-12-17)

The legacy default for `scenario:run-2027` remains aggregate precomputed
deltas. The stateful path is opt-in and is connected to the CLI through
weighted panel artifacts, reviewed exposure plans or explicitly labeled reach
sensitivity plans, and the persistent Python-to-TypeScript OBSV bridge.
Missing exposure/response is unavailable, never silently zero. Sensitivity
cases make the workflow runnable; they are not evidence of actual audience
reach or voter response.

| Component | Status | Evidence / remaining work |
| --- | --- | --- |
| Persistent persona states across events | Implemented in the stateful path hook | Event trace stores before/after states, conditional responses, exposure, weights, and aggregate. Tested over a generated 2027 path with a deterministic response stub. |
| Current state passed to OBSV | Implemented in the TypeScript repeated-rank API and CLI bridge | `currentStates` validation and baseline prompt substitution are covered by focused tests. The bridge sends only currently exposed personas and checks returned no-event baselines against those states. |
| Exposure and exposed-subset selection | Scenario reach is fixed per path; subset selection is reproducible per event occurrence | The half case targets exactly 50% of panel weight per event, including a fractional boundary persona if needed. Cases are scenario design points because no personal media-exposure data exist. Reviewed event-specific exposure plans remain accepted. |
| Weighted aggregation and baseline reconciliation | Implemented with INSEE age × sex × region poststratification | Current input covers 96.8% of the resident-adult target within the source scope, across 72 supported cells. The frozen 2,000-person artifact reproduces its supplied aggregate baseline to a maximum absolute residual of 2.1e-11. This is a construction check; the weights are not registered-voter weights and do not repair synthetic-frame selection. |
| Structural roster changes | Implemented for the path hook | Withdrawal transfer is applied to every persona and aggregate reconciliation is checked; activation preserves zero mass. Still relies on the existing structural assumption. |
| Exact-state response reuse | Implemented and unit tested | The path checks the selected paired precompute for an exact reviewed event context, matching persona ID and exact current state conditional on the fixed `other` share. Other personas/states fall through to the online callback. The separate in-memory cache also keys by full event payload, namespace, panel fingerprint, persona ID and current state. |
| Online fallback | Connected through the stateful 2027 CLI | Exact compatible precomputes are reused; the bridge calls OBSV for remaining exposed personas at their current state. Live provider behavior still requires credentialed operational validation; synthetic tests do not establish response quality. |
| Frozen panel replay | Implemented for stateful path records | `replay_panel_trace` replays from the stored initial panel, structural matrices, exposures and conditional responses, and rejects tampering. It does not rerun or validate the remote model call or how the exposure policy selected people. |
| 2027 campaign readiness | Not established | Need event-specific audience evidence or a validated reach model, registered-voter calibration or a real weighted sample, credentialed provider validation, stronger held-out evidence, and an explicit release gate. |

Focused validation currently covers the panel reducer, cache exactness,
baseline reconciliation, unavailable/invalid responses, TypeScript current
state input, and a 2027 CLI mechanics run over a generated path with an
explicit all-zero test exposure fixture; that CLI check made no live provider
calls. This proves wiring and deterministic replay, not the scientific quality
of OBSV outputs or the truth of any exposure policy.

