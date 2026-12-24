# Three-call simplex ensemble stability study — 17 December 2026

**Result:** on four named-event × persona-draw cells, the three-call average reduced the observed mean repeat difference from 0.248 to 0.147 percentage points of persona-level total variation in represented-choice space, a 0.101-point or 40.6% reduction in the ratio of these two means. Two of four named cells still exceeded the preregistered 0.1-point repeat flag. This small synthetic result does not establish voter accuracy or calibrated uncertainty. The ensemble is experimental, the 2027 runner does not select it, and `releaseReady` remains false.

## Implementation

`average_simplex_responses` validates the complete declared number of samples, the persona and choice rosters, finite nonnegative simplex vectors, and an unchanged `other` share. It returns an equal-weight convex average with the supplied `other` share kept exact. It performs no clipping or renormalization and fails if any sample is missing or invalid. An average of three one-transfer vectors can have up to three distinct component transfers; it is not itself restricted to one transfer.

`ExperimentalSimplexEnsembleResponder` is an explicitly opt-in diagnostic wrapper: it requests exactly three separate one-transfer responses for identical inputs, requires distinct response IDs and matching model, prompt and code provenance, and returns no partial result if a call or validation fails. It uses no response cache. Callers must provide the bounded `--diagnostic-simplex` bridge and retain private member provenance. The wrapper was fixture-tested; the live study collected six separate calls and applied the same averaging function in the audit rather than calling this wrapper end to end. Neither component is wired into the production scenario runner or opens the release gate.

## Frozen study

The [private plan](../../data/trajectories/private-response-controls/simplex-stability-hmn7l1xx/study.json) was frozen at 20:58:05 UTC before calls. It fixed two new neutral and two new named hypothetical event contexts, two disjoint seeded draws of four synthetic personas, and six separate provider calls per event/draw: 48 calls. The eight personas exclude the twenty used in the three preceding stateful investigations; they may overlap other historical experiments and are neither registered-voter weighted nor probability samples. The event narratives are hypothetical, not observations of actual events or voters.

For every cell, before collection the plan fixed single-call comparison as calls 1 versus 4, and the ensemble comparison as the average of calls 1–3 versus the average of calls 4–6. Calls within each bridge queue were seeded and shuffled, and each comparison uses the same event, persona states, model and prompt. All six calls must succeed for either paired comparison to be scored. The first call of each ensemble is also the single comparator, so these comparisons are paired, not independent samples. Distinct provider request IDs establish separate requests, not statistical independence of model errors.

The plan fixed 0.1 percentage points mean persona total variation as a provisional diagnostic flag for neutral movement and repeat variation. It is not a statistically calibrated acceptance criterion or release threshold. There were no incomplete cells. The audit program was written after collection; the measurements, grouping and flag were frozen in the plan beforehand.

## Results

| Frozen comparison | Single call | Three-call average |
| --- | ---: | ---: |
| Named cells: mean repeat difference | 0.248 pp | 0.147 pp |
| Named cells above 0.1 pp repeat flag | 2 / 4 | 2 / 4 |
| Neutral cells above 0.1 pp movement flag | 0 / 4 | 0 / 4 |
| Incomplete cells | 0 / 8 | 0 / 8 |

All four named cells showed lower repeat differences under the fixed three-call grouping. The two remaining flagged cells had ensemble repeat differences of 0.115 and 0.430 pp. The four neutral cells were identities apart from floating-point arithmetic. The sample contains only two named event contexts and two small, reused persona draws; the four cells are not independent electoral populations, and there is no confidence interval or evidence of generalization to other events, personas or model versions.

A post-hoc inspection of the raw transfers helps describe the instability without establishing its cause. Across the 16 named-event/persona contexts, seven used more than one nonzero source/destination pair across the six calls; four switched between an identity and a nonzero transfer; and eight used one nonzero pair with varying fractions. These counts can overlap. They concern model output variation for synthetic personas, not changes observed in real people.

The mean named-event movement also fell from 0.279 pp for the selected single calls to 0.211 pp for the averages. Averaging can dampen disagreement and bias; less variation is not proof of better accuracy. Each ensemble requires three model calls, has higher latency and cost, and would become unavailable if any member failed under this contract. No empirical voter outcome is available to determine whether the damping improves predictions.

## Operational and provenance audit

All 48 provider attempts succeeded on their first try; all 48 raw transfers were captured privately and reconciled with request/response IDs, prompt and user hashes, the frozen event and persona roster, and the reported model and code. Six calls within each cell had matching user and prompt hashes and six distinct response IDs. The audit independently reconstructed every transfer, then recomputed both ensemble averages. No invalid response, baseline change, negative share, `other` change, or sum discrepancy was observed in the recorded arithmetic. The 42 recorded Node response-side file hashes matched the workspace and reproduced the frozen fingerprint. The plan's Python collector, bridge, helper and ensemble hashes matched both at preflight and after collection. These are local integrity checks and timestamps, not independently authenticated receipts.

The configured and resolved model identifier was `gpt-6-luna`, not an independently established immutable snapshot. The provider reported 136,608 input and 9,544 output tokens, 146,152 total; monetary cost was not established. The four processes were capped at 60 attempts including retries and 480 seconds each; no retry or timeout occurred, so this run does not measure live behavior on those failures. The cap is not a spending limit. The [machine-readable audit](../../data/trajectories/simplex-stability-study-2026-12-17.json) contains all cell diagnostics without persona records.

The [private results](../../data/trajectories/private-response-controls/simplex-stability-hmn7l1xx/run/results.json), raw captures, attempt logs and plan are Git-ignored within a mode-0700 directory; record files are mode 0600. Plan SHA-256: `f13720d466399af69a32f1d4ddb76257436328399ddeff0158e84b6e2c9cfd43`; results SHA-256: `06cd8018984ee056bfb872f9475093ae7ce72717183d03b07b308173ea018ce8`.

## Next decision

Retain the ensemble as an exploratory option, not a production default: it reduced observed repeat variation here but did not clear both flagged named cells or demonstrate accuracy. A larger prospective comparison on further held-out contexts should quantify stability and failure/latency cost and compare against held-out exposure-linked voter responses and simple baselines. Registered-voter weighting, reach, baseline/turnout, compatible poll evaluation and uncertainty remain separate release requirements.
