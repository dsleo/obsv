# Impact response diagnostics and next steps

## What happened

The 2027 batch contains 75 modeled event and intensity cells, each with 24 synthetic persona pairs. The audit compares the normalized event and control vectors using an absolute tolerance of 1e-8 per choice.

| Intensity | Modeled cells | Identical cells | Identical pairs | Pairs |
|---|---:|---:|---:|---:|
| Ordinary | 25 | 25 | 600 | 600 |
| High | 25 | 24 | 576 | 600 |
| Extreme | 25 | 25 | 600 | 600 |

The sole nonzero cell is `charge_issued-high-illustrative-v1`. Its mean total variation distance is about 2.76 percentage points. The vignette identifies no actor, yet the response changes named candidate shares. This is a reason to investigate the response, not evidence that the charge would affect those candidates.

The 25 zero intensity controls were constructed as identity responses. The 12 structural cells use separate withdrawal or disqualification handling. Neither group is part of the 75 modeled cells above. The 112 cell coverage check confirms that entries exist, including structural entries. It says nothing about whether a response is informative.

Sources are the [paired batch](../../data/trajectories/impact-library/paired-opinion-batch-v1.json), [audit](../../data/trajectories/impact-library/impact-audit-2027-v1.json), [stimuli](../../data/trajectories/impact-library/impact-stimuli-2027-v1.json) and [20 path summary](../../data/trajectories/runs/fr-2027-conditional-v1/summary.json).

## Is this expected?

Some identical responses are plausible for low salience events. Near universal identity across ordinary, high and extreme levels is a diagnostic warning. We cannot infer that voters would be unaffected.

The following mechanisms are visible in the implementation.

- The [compact prompt](../../pipeline/radar/probabilisticResponse.ts) tells the model to leave both arms identical by default unless a concrete mechanism justifies a change for that profile. The compact branch bypasses the longer prompt variants. The intensity label and narrative reach the model, but there is no separate calibrated intensity response.
- The [batch generator](../../scripts/trajectories/generate-opinion-impact-batch.ts) supplies one anonymous narrative per cell and an intensity description. Several vignettes differ mainly in news coverage. Coverage does not establish who benefits or how voters respond. The same type response is reused across actors and targets.
- The batch used 24 equally weighted synthetic personas and one repetition. It is a convenience sample and does not measure representative voter behavior or independent model repeatability. The A/A checks copy a control vector and therefore check identity handling only.
- The estimator normalizes returned distributions before the batch stores them. The stored vectors cannot tell us whether the model returned identical raw numbers or proportional numbers that normalized to the same vector. Raw model responses were not retained for this batch.

These facts make identity understandable. They do not prove which cause dominated. A prompt, sample, normalization or model behavior issue could contribute. Two exploratory calls with explicitly named hypothetical actors produced one nonzero response and one identity response. They are outside the library and do not establish reliability.

## Work to strengthen the engine

### 1. Diagnose the response boundary

- Save raw structured responses securely alongside normalized vectors, model version, prompt hash, inputs and request identifiers. Check each arm's sum, normalization changes, exact equality and differences before and after rounding.
- Run independent A/A calls with identical information and event/control order randomized. Measure false movement and between-call variance. Keep paired personas and record actual model repetitions.
- Compare neutral controls with clearly specified hypothetical events. Include positive controls where the candidate or target is explicitly identified and the event mechanism is concrete. Assess whether the model identifies the intended choice without instructing it to move votes.
- Break down responses by event type, intensity and sample unit. Inspect the lone nonzero cell. Compare compact and explanatory prompts under the same conditions. Record null results and stop if controls fail.

### 2. Define what intensity means

- Separate event content, exposure, attention and the response conditional on exposure. Specify observable differences between levels for each event type. Extreme coverage can still produce little change in voting intention.
- Use multiple vignettes per type and level. Vary actor, target, direction of the event, timing and reach independently where meaningful. Include neutral events and cases with no response.
- Decide how a response is selected for the actual actor and target. Test a small set of explicit actor and target scenarios before expanding the library. Avoid copying a named candidate's movement to an unrelated actor. Keep context events distinct from candidate events.
- Estimate uncertainty across vignettes and independent model calls. Persona bootstrap intervals alone do not capture prompt or model uncertainty. An optional monotonic scenario constraint is now available for matched levels. Keep raw estimates and inspect adjustments before interpreting the constrained output. See [Matched OBSV response protocol](matched-obsv-response-protocol.md).

### 3. Check simulation and transfer behavior

- Keep structural withdrawal and disqualification rows separate. New 2027 runs use the proportional default; the frozen v1 run used 41% for endorsements. The [2017 Jadot case](../../data/trajectories/historical/jadot-withdrawal-transition.json) is descriptive evidence from one transition and does not establish a general rate. Compare alternatives only as explicitly labelled sensitivity scenarios.
- Audit the frozen v1 run's roster conditioning and feasibility scaling, as well as `other` treatment. New runs do not condition or feasibility-scale responses: incompatible impacts are unavailable and infeasible effects are rejected. Compare selected paths with zero persuasion and with fixed event paths.
- Label paths with unavailable or unsupported actor contexts. Track how many events actually change shares. In the first 20 paths only one selected event had a nonzero response.

### 4. Validate before analytical release

- Freeze inputs and evaluation dates before observing follow-up polls. Seek compatible same-roster, same-denominator poll pairs and retain polling uncertainty. The current [evaluation contract](opinion-impact-evaluation.md) has zero eligible held-out pairs.
- Compare the selected path with zero persuasion and persistence on held-out episodes. Report results by campaign and examine sensitivity to baseline turnout, event rates and transfer assumptions. Poll changes do not identify individual event effects.
- Review historical event coverage and event coding before interpreting the provisional 2017 rate as 2027 incidence. Obtain independent transition evidence for structural rows where possible.
- Keep `runtimeReady` and analytical readiness separate. The current artifact has complete runtime coverage and `releaseReady: false`. Until the checks above succeed, label outputs exploratory conditional scenarios.

## Acceptance criteria

Record the criteria before collecting a new batch. Report independent A/A variation, positive control performance, candidate and target consistency, stability across vignettes and model calls, and held-out performance against persistence. Agree tolerances using the control results and the intended use. Keep the current artifact and paths frozen so revisions can be compared.

The matched v2 generator, optional adjustment, and an independent A/A and named-positive-control pilot are implemented. The first pilot is descriptive and has no acceptance thresholds; its [aggregate results](../../data/trajectories/impact-library/response-control-pilot-v1-summary.json) show no A/A movement in two pairs and nonzero positive-control responses. They do not validate the frozen v1 batch, which remains unchanged along with the 20 paths described above. See [Matched OBSV response protocol](matched-obsv-response-protocol.md) for the workflow and remaining validation.
