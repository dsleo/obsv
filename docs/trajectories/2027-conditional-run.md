# 2027 conditional path simulation

**Policy update:** New runs use `fr-2027-conditional-v4`: proportional withdrawal transfers, aggregate mean impacts, strict feasibility, and exact reviewed actor/target bindings. The archived v1 paths and the separate v3 projection experiment are historical and must not be interpreted as v4 results.

**Opinion-state mode:** `scenario:run-2027` still uses aggregate precomputed deltas by default. Its opt-in `--stateful-panel` mode supports a frozen, INSEE-poststratified synthetic persona panel, explicit reviewed exposure plans or labeled `none` / `half` / `full` reach sensitivity scenarios, current-state OBSV callbacks through a local TypeScript bridge, and per-event state traces. A reach case is fixed for the path; its exposed weighted subset is selected reproducibly for each occurrence. The reach scenarios make the pipeline runnable for sensitivity analysis; they are not measured exposure or production evidence. Campaign readiness remains blocked on validated exposure evidence, response quality and release review. See [Stateful OBSV responses on campaign paths](stateful-obsv-persona-panel.md) for setup, implementation status and remaining blockers. Do not label aggregate-delta outputs as state-conditioned persona-panel runs.

The runner uses the 12 candidate working roster and the registered voter baseline in the impact library. It simulates 17 weeks from 21 December 2026 through the first round scenario date of 18 April 2027. The date remains subject to the electoral convocation decree. The scope ends at the first round.

## Inputs and assumptions

- The [poll inputs](../../data/trajectories/impact-library/registered-baseline-2027-polls-v1.json) contain the source links, field dates and turnout conversion assumptions. The roster is a working poll roster.
- The [75 scenarios](../../data/trajectories/impact-library/impact-stimuli-2027-v1.json) are hypothetical examples. They lack reviewed actor/target bindings, so their nonzero-level cells are unavailable in v4. Zero-intensity identity controls remain explicit assumptions rather than evidence of no voter effect.
- [The 2027 policy](../../scripts/trajectories/policy_2027.py) uses provisional 2017 annotation rates and mixes, with either fixed parameters or a posterior draw held for a path. Debate opportunities occur in four scenario weeks. Candidate selection gives some weight to current shares. The intensity weights are scenario assumptions. All retained candidates start active, so new candidacy and primary events are unavailable.
- The current policy uses the proportional default for all withdrawals. The archived v1 run instead assigned 41% to an endorsed target, a scenario assumption based on the [2017 Jadot example](../../data/trajectories/historical/jadot-withdrawal-transition.json), whose denominator does not justify generalizing that row.
- The current policy leaves incompatible roster impacts unavailable and rejects infeasible updates. The archived v1 run instead conditioned paired vectors on the remaining choices and scaled updates to keep shares feasible. The unmodeled other group remains fixed for ordinary events under the separately declared represented-population assumption.
- Legal events in a generated path are hypothetical and do not allege real conduct by a named person.

## Agent-assisted scenario templates

The [agent-assisted scenario tuning file](../../data/trajectories/impact-library/agent-tuning-2026-12-16/hypothetical-scenario-tuning-v1.json) contains 25 hypothetical event cores with three public-awareness bands each. It is an input for tuning role assignment, structured details, intensity labels, and event-sequence handling. Candidate role slots must be instantiated for a supplied scenario before replay. The template is not yet a runtime precompute and contains no opinion-change vector. Future paths can therefore be generated and inspected now; ordinary opinion changes remain an explicit unavailable input until a compatible response scenario is supplied.

The current coupled command can generate the working-roster path while retaining missing effects visibly:

```sh
npm run scenario:run-2027 -- --paths 1 --seed 2027 \
  --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json \
  --allow-unavailable --output /tmp/fr-2027-event-path-run
```

The checked [example run](../../data/trajectories/runs/fr-2027-incomplete-diagnostic-2026-12-16/summary.json) generated 44 events and applied no nonzero ordinary response. It is useful for event generation, state transitions, and run-record mechanics.

A later [occurrence-specific response pilot](context-specific-impact-pilot-2026-12-16.md) applied one nonzero synthetic response to the exact generated debate context; 31 other impacts remained unavailable. The pilot also documents how to collect and bind further occurrence-specific responses.

## Explicit analyst sensitivity on a fixed path

The sensitivity runner makes named-event, named-choice assumptions usable without promoting anonymous synthetic responses into candidate-specific effects. It freezes the generated event path and replays the same baseline and structural rows against a zero-persuasion comparator. Assumptions are registered-voter share deltas, not transfer matrices or estimates. They must conserve mass, leave inactive candidates untouched and remain feasible throughout the path; infeasible updates fail rather than being scaled.

```sh
npm run scenario:sensitivity-2027 -- \
  --path data/trajectories/runs/fr-2027-incomplete-diagnostic-2026-12-16/path-2027.json.gz \
  --output /tmp/2027-sensitivity-template.json
```

For each chosen event, add an `assumptions` entry with its exact `occurrenceId`, a substantive `basis`, and a full `delta` mapping. Values are fractions of registered voters: `0.0001` is 0.01 percentage point. Preserve the path and choice-universe hashes. By default unspecified unavailable events remain unavailable and the result is marked incomplete. Setting `assumeUnlistedZero` to `true` explicitly assumes zero for them in that scenario; it does not establish zero effects. Structural events retain their separate withdrawal rows. A zero-intensity event cannot receive a nonzero assumed impact.

```sh
npm run scenario:sensitivity-2027 -- \
  --path data/trajectories/runs/fr-2027-incomplete-diagnostic-2026-12-16/path-2027.json.gz \
  --assumptions /tmp/2027-sensitivity-template.json --output /tmp/2027-sensitivity-comparison.json
```

A [worked example](../../data/trajectories/runs/fr-2027-assumption-example-2026-12-16/comparison.json) uses an arbitrary 0.01-point gain for the actor of one hypothetical proposal, taken from abstention, and explicitly assumes zero for all other unavailable impacts. It is an illustration, not an assertion about the person or voters. Its [input](../../data/trajectories/runs/fr-2027-assumption-example-2026-12-16/assumptions.json) and selected/zero replay records preserve all assumptions. Assumption-based paths are not eligible for the held-out synthetic-response evaluator.

## Campaign input preflight

Run the preflight before using a frozen baseline and impact artifact:

```sh
npm run scenario:preflight-2027 -- \
  --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json \
  --diagnostic data/trajectories/runs/fr-2027-incomplete-diagnostic-2026-12-16/summary.json \
  --output /tmp/2027-preflight.json
```

It verifies choice-universe compatibility and the batch audit, records hashes, flags baseline fieldwork older than the configurable `--max-age-days` (default 30), and reports coverage from a matching diagnostic summary. It does not independently replay that summary. `releaseReady` remains false.

For a rolling scenario, provide `--baseline` and an aligned Monday `--start-date` to both the preflight and `scenario:run-2027`. The start must lie from 21 December 2026 through the assumed first round, 18 April 2027. The horizon is shortened, scheduled debate opportunities retain their original campaign-week positions, and inputs dated after the selected start are rejected. This is a hypothetical calendar, not confirmation of the official election date. Rolling starts initialize candidate statuses from the supplied baseline and **reset prior legal threads**; they do not reconstruct events, pending cases or withdrawals before the new start. They also retain the provisional original event-rate policy. Use them only when those limitations are acceptable and record the selected inputs and start date.

## Run

After generating the paired batch and precompute as described in the [impact library guide](../../data/trajectories/impact-library/README.md), run

```sh
npm run scenario:audit-2027-impacts -- --batch data/trajectories/impact-library/paired-opinion-batch-v1.json --output /tmp/impact-audit-2027-review.json
npm run scenario:run-2027 -- --paths 20 --seed 2027 --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json --output /tmp/fr-2027-conditional-review
```

Each compressed record contains a selected path and a zero persuasion comparator with common seeds. The paths can diverge as candidate selection depends on current shares. The summary contains registered voter shares, path differences, and coverage broken down by event type, response status and intensity. The runner requires an explicit library, refuses missing or incompatible impact coverage, rejects infeasible updates, and refuses to overwrite an existing output directory. A failed run leaves an `INCOMPLETE.json` marker. The current anonymous libraries will stop in strict mode. To inspect mechanics only, add `--allow-unavailable`; the resulting summary is labelled `incomplete_impact_coverage_diagnostic` and unavailable impacts must not be interpreted as zero effects.

These paths describe the chosen assumptions. Their percentiles do not establish election probabilities. Synthetic responses, the historic incidence proxy and the transfer assumptions have no demonstrated predictive or causal validity.

## Results of the first run

The [20 path summary](../../data/trajectories/runs/fr-2027-conditional-v1/summary.json) records 692 events, 645 selected impact responses, 47 structural transitions and no unavailable impacts. Nineteen paired paths shared the same event sequence.

The [impact audit](../../data/trajectories/impact-library/impact-audit-2027-v1.json) found 74 of 75 modeled cells identical to control. Only one event across the 20 selected paths used a nonzero response. That response came from an anonymous high intensity charge scenario and moved named candidate shares without identifying an actor. It provides no evidence of an effect for those candidates. The generated paths are useful for checking the mechanics and structural assumptions. They provide little information about persuasion.

The batch's A/A checks use identical copied control vectors. They check identity handling and do not measure independent model repeatability. Two additional exploratory calls with explicitly named hypothetical actors produced one nonzero response and one identity response. These calls are excluded from the library.

Analytical use requires a better design for event actors and targets, independent model repeatability checks, and evidence about how responses relate to actual voters. The current library has `runtimeReady: true` and `releaseReady: false`.

## Further work

See [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md) for the intensity breakdown, independent controls and the plan to validate responses before analytical release.
