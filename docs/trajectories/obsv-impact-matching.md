# Matching scenario events to precomputed impacts

## Runtime rule

New generated and supplied path events carry an impact intensity: `zero`, `ordinary`, `high`, or `extreme`. The adapter uses an explicit event-level override first, then a validated response overlay, then the documented `ordinary` default. The intensity and its basis are saved in the event path and replay record. This default is a scenario convention, not a sampled probability or a claim that ordinary events are most likely.

For an ordinary event, runtime lookup is deterministic:

1. If a reviewed legacy match is explicitly supplied, or the path occurrence exactly identifies an old source event, the exact source vector may be used for compatible legacy replay.
2. Otherwise, look up an explicitly selected library's exact ontology `eventType × impactIntensity` cell. For ordinary, high and extreme levels, it must also carry a reviewed `contextBinding` whose ordered actor and target IDs and full structured event details exactly match the event. Anonymous responses are unavailable rather than transferred to named people.
3. If that cell is absent or unavailable, use a `family × intensity` cell only when it was explicitly precomputed and has the same compatible reviewed context.
4. If neither exists, record `impact_unavailable`. The runtime does not infer a response from category, title similarity, actor overlap, or an assumed family average.

The selected response is a population aggregate delta, not a prior-choice transition matrix. Candidate withdrawals, endorsement-withdrawals, and disqualifications continue to use their separate structural transfer mechanism.

Zero-intensity controls are separately constructed identities: their mean and every paired vector must have exactly zero delta. They take precedence over a legacy impact override; if the identity cell is missing, the impact is unavailable. They are scenario controls, not evidence that a real event has no effect. The coupled runner applies the stored weighted aggregate mean and rejects a single-persona draw or roster projection. It does not interpret bootstrap uncertainty as uncertainty about real voters.

Future paired batches may contain `contextCases` alongside the original inventory. Each case declares `eventType`, `intensity`, a unique `caseId`, full paired samples and source provenance, plus `contextBinding` with `matchPolicy: "exact_event_context"`, ordered `actors` and `targets` arrays, an exact `eventDetails` object, `weekIndex`, `eventDate` and `subjectId`, a reviewer, a timezone-aware `reviewedAt`, and a substantive rationale. The date and thread may be explicitly null when unknown; null does not supply missing timing evidence. Event details include identifiers as well as descriptive fields, so new generated events will generally need their own compatible precompute. The review must confirm the response vignette itself supports that context; attaching a binding to an anonymous response does not create that evidence. The current anonymous libraries contain no such bindings. A retrospective reviewer or label does not make synthetic responses empirical.

## Current coverage

The 112-cell design inventory remains illustrative. The [2027 precompute](../../data/trajectories/impact-library/precomputed-impact-v2.json) covers the inventory through 75 modeled cells, 25 identity controls and 12 structural cells. The [audit](../../data/trajectories/impact-library/impact-audit-2027-v1.json) found 74 of the 75 modeled cells identical to control. Coverage does not establish an effect. See [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md).

`build_impact_precompute.py` turns a frozen paired batch into the immutable v2 artifact. A paired batch must use the exact frozen choice universe and registered-voter share basis, declare model/prompt/input/code versions, sampling units, seeds, weights and cutoff, and pass an A/A identity check. It records full paired vectors and bootstrap intervals. Aggregate deltas are available even when no transition matrix can be derived. A matrix is optional diagnostics here; ordinary impacts never require or consume one. See the [impact library notes](../../data/trajectories/impact-library/README.md).

The batch and resulting artifact represent synthetic scenario inputs from the configured response engine. They are not voter measurements, causal effects, or event probabilities. Do not mark missing cells as precomputed or fill them with illustrative matrix assumptions.

## CLI and replay

```sh
npm run scenario:impact-coverage
npm run scenario:impact-catalog-check
python3 -m scripts.trajectories.build_impact_precompute --input path/to/frozen-paired-batch.json --output path/to/precomputed-impact-v2.json
npm run demo:scenario -- --seed 7 --weeks 4 --output /tmp/scenario.json
npm run demo:scenario -- --replay-record /tmp/scenario.json
```

A runtime lookup requires an artifact whose choice-universe version and complete choice IDs exactly match the baseline. Runs record the event type, intensity and basis, chosen hierarchy cell, artifact version/hash, aggregate delta, and evidence grade. An unavailable cell remains explicit and contributes no ordinary delta.
