# Experimental simplex-preserving response — 17 December 2026

**Result:** the experimental transfer representation eliminated simplex rejections in this small synthetic study, but its named-event responses exceeded the frozen repeat-variation flag in all four complete named-event cells. It is not validated for voter behavior and is not selected by the 2027 runner. `releaseReady` remains false.

## Representation

The model returns one `sourceChoice`, one `destinationChoice`, and a `transferFraction` in [0, 1] for each persona. The reducer transfers that fraction of the source's *current* mass to the destination. It preserves nonnegative shares and the input total up to floating-point precision, does not clip or normalize, and leaves `other` fixed. A zero fraction, identical source/destination, or zero source mass is an identity update. Invalid fractions, unrepresented choices, missing or duplicate personas, and invalid input states are rejected.

The no-event baseline is constructed directly from the supplied current state: the transfer model does **not** independently generate a no-event vector. This is different from the matched paired-vector comparator, whose raw no-event output is checked against the supplied state. The format can express at most one source-to-destination movement per persona and therefore cannot express general multi-way shifts. Valid arithmetic alone does not establish a credible magnitude, direction, exposure assumption or causal effect. It is available only through the explicit `--diagnostic-simplex` bridge mode and diagnostic API; the production 2027 runner continues to use its existing mode.

## Frozen study

The [private plan](../../data/trajectories/private-response-controls/simplex-comparison-elxpq34g/study.json) was frozen at 20:44:02 UTC before the first call. It used three newly written neutral hypothetical vignettes and two newly written named hypothetical campaign vignettes, two newly selected disjoint draws of four synthetic personas, and two independent calls per event, draw and method: **40 planned calls**. The draws excluded the twelve personas used in the two preceding stateful investigations; they are synthetic, not a population probability sample, and may overlap other historical experiments. The earlier contexts and these hypothetical scenarios are not real voter observations.

The matched-vector comparator and transfer method received byte-identical persona/event user payloads for all 20 matched comparisons. Their system prompts, output schemas and no-event construction differ by design; the comparison does not isolate a single prompt change. All matched-vector calls used control-first order. The study is a bounded exploratory comparison, not a general test of arm order, events, voters or models.

Before collection, neutral movement and same-cell repeat-variation flags were set at 0.1 percentage points of mean persona total variation in represented-choice space. These are provisional diagnostic flags, not release thresholds. Each cell contains one event, method and draw, with two calls and four personas. Missing/rejected calls are not scored as zero.

## Results

| Measure | Matched paired vector | One-transfer representation |
| --- | ---: | ---: |
| Accepted calls | 14 / 20 | 20 / 20 |
| Unavailable calls | 6 / 20 | 0 / 20 |
| Neutral cells above the 0.1 pp flag | 0 / 6 | 0 / 6 |
| Complete cells above the 0.1 pp repeat flag | 1 / 7 | 4 / 10 |
| Incomplete cells | 3 / 10 | 0 / 10 |

All six matched-vector rejections were named-event calls, because at least one event vector failed the existing sum-to-one check. Ten of its 80 raw persona event vectors had a sum residual above 1e-6; the largest absolute residual was 0.012. They were not normalized into accepted results. All 20 transfer calls passed the schema and reducer checks. Across the 80 returned transfer persona vectors, the smallest share was nonnegative, the largest difference between output and input total was approximately 2.3e-16, and `other` was unchanged. Fifty of 80 transfers were identities: all 48 neutral persona-calls and two named-event persona-calls.

All four transfer named-event cells exceeded the repeat flag, with mean persona total variation between repeated calls ranging from 0.118 to 0.610 pp in represented-choice space. The matched comparator had only one complete named-event cell, whose repeat difference was 0.200 pp; its remaining three named-event cells were incomplete. These are synthetic response differences, not national vote-share changes. Selection caused by matched-vector failures makes aggregate movement comparisons between the methods misleading. Neither a valid simplex nor zero neutral movement establishes real-world accuracy.

## Provenance and boundaries

All 40 provider attempts succeeded on their first try, within a pre-call cap of 52 attempts across four bridge processes and 360-second per-process deadlines. No provider retry or timeout occurred. All 40 raw structured outputs were privately captured; each response ID, prompt hash, actual request hash, event text and persona roster was checked against its attempt and frozen plan. All 20 comparable user-payload pairs matched byte for byte. The audit independently reconstructed accepted transfer outputs from raw transfer parameters and supplied states; the maximum reconstruction discrepancy across both methods was approximately 5.6e-17. All 42 recorded Node response-side file hashes matched the workspace and reproduced the frozen code fingerprint. Pre-call plan hashes also bind the Python collector, panel bridge, panel, index and previous study used to exclude personas. These are local integrity checks and timestamps, not independently authenticated receipts.

The configured and resolved model identifier was `gpt-6-luna`, not an independently established immutable snapshot. The provider reported 117,500 input and 33,017 output tokens, 150,517 total; actual monetary cost was not established. The attempt cap is not a spending limit. The [machine-readable audit](../../data/trajectories/simplex-representation-study-2026-12-17.json) includes individual cell diagnostics and failures without publishing persona records.

Private [results](../../data/trajectories/private-response-controls/simplex-comparison-elxpq34g/run/results.json), raw captures, attempt logs and plan are Git-ignored within a mode-0700 directory; record files are mode 0600. Plan SHA-256: `4bd3582507c973c7433b068d0e44c48b9fb3409d33cb8e8cc025ff53ab83f7c7`; results SHA-256: `8e3cdc567e18f7d75827825864a609c203872d176cb6e424a1c7d1dd91aa9e1c`. The audit program was written after collection; the measurements and flags were fixed in the plan beforehand.

## Next decision

Keep the representation experimental and the release gate closed. The next controlled study should investigate repeat instability and the one-transfer expressiveness constraint on further held-out events and persona draws, with preregistered rules and retained failures. Any claim that one method predicts actual opinion changes still requires independent exposure-linked before/after voter observations and baselines; reach, population weighting, compatible poll evaluation and uncertainty remain separate gaps.
