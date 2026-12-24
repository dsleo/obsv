# External review handoff: trajectory prototype

This handoff is for review of an **exploratory research implementation**, not approval of a forecast, election probabilities or causal voter effects. Start with the [reviewer guide](reviewer-start-here.md) for a reading order, runnable path commands, artifact map, and current limits. The working tree must be committed or otherwise shared before an external reviewer can inspect the complete branch. Analytical historical and opinion validation remain separate from exploratory path simulation.

## Current runtime contract

- The 2027 runner is `fr-2027-conditional-v4`; it requires an explicitly selected precompute. The generator assigns declared scenario intensity weights, not empirically estimated probabilities. Withdrawals use the separate proportional structural row.
- The impact adapter resolves exact event type/intensity and, for ordinary, high and extreme levels, a reviewed exact binding of actors, targets, structured event details, week, date and thread. A null date or thread remains unknown. Explicitly precomputed family cells may be used only with the same binding. Zero-level cells are exact constructed identity controls. No title similarity, anonymous candidate movement or generic category mean is silently transferred to an actor. Missing context is `impact_unavailable`, not evidence of no effect.
- The coupled runner uses the stored weighted aggregate mean. A single persona response cannot be applied as a population draw; roster projection and feasibility scaling are rejected. The separate represented-population factor assumes the source's unmodeled `other` group is unaffected and is recorded explicitly. Infeasible aggregate updates are rejected.
- `contextCases` allow multiple separately collected event-context cases for a type and intensity. Each requires explicit reviewed context and source provenance; reviewers must verify that the vignette actually supports the binding. Full event details include unique identifiers, so this conservative rule will often leave newly generated events unavailable. The validator cannot establish that a synthetic response represents real voters, that a review was independent, or that its timestamp is authentic. Evaluation requires context review before baseline fieldwork.
- All available 2027 nonzero-level cells are currently anonymous, including the newer matched libraries. Their `runtimeReady` flags describe inventory coverage only. They are **not actor/target-ready**; strict 2027 runs stop on missing context. `--allow-unavailable` writes only explicitly labelled incomplete-coverage diagnostics. It does not convert unavailable effects into measured zero effects. Both matched libraries remain `releaseReady: false`.
- The runner requires an audit bound to the selected paired batch and recomputes its contents before generating paths. The matched audit describes the raw batch, not the monotonic-adjusted output. The optional isotonic constraint applies to aggregate response magnitude; it does not make each individual response monotonic or validate the response.

## Verification and reproducibility

From the repository root:

```sh
npm run test:trajectories
npm run test:response-controls
npx tsc --noEmit
python3 -m scripts.trajectories.historical_benchmark --check
python3 -m scripts.trajectories.calibrate_france_2017 --check
python3 -m scripts.trajectories.verify_gdelt_2017
npm run scenario:impact-generate-batch -- --dry-run --stimuli data/trajectories/impact-library/impact-stimuli-2027-matched-v2.json
```

A diagnostic run, which remains incomplete because no reviewed context cells exist, can be made in a new directory:

```sh
npm run scenario:run-2027 -- --paths 1 --seed 2027 \
  --impact-library data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json \
  --allow-unavailable --output /tmp/fr-2027-review-diagnostic
```

The same command without `--allow-unavailable` should fail closed and leave an `INCOMPLETE.json` marker. Select the monotonic file explicitly to inspect that artifact. Outputs and the frozen input libraries are not overwritten. The historical [v1 paths](../../data/trajectories/runs/fr-2027-conditional-v1/summary.json) and v3 projection experiment are preserved as historical artifacts and do not demonstrate v4 readiness.

In the checked raw v4 one-path diagnostic, 44 events comprised 38 unavailable ordinary impacts, three zero-intensity identity controls, and three structural transitions. No nonzero-intensity impact was applied. The audit was verified against the raw source batch. These counts establish behavior for that seed only, not event incidence or likely campaign outcomes.

Both matched artifacts were also rebuilt from the frozen batch with the current builder into temporary files using 10 bootstrap replicates as a mechanics check. All 112 cases were present and their global mean deltas matched the corresponding frozen raw or monotonic artifact exactly. The temporary rebuilds use different bootstrap settings and current implementation hashes, so this is not a byte-for-byte reproduction of the frozen artifacts or a validation of their intervals. The frozen artifacts retain the source hashes recorded at their original build; the builder has since changed to enforce contextual compatibility.

## Current exploratory simulation workflow

The [16 December agent-assisted tuning workpack](reviewer-workpack-2026-12-16.md) organizes provisional event coding, actor-state assumptions, source framing, and hypothetical scenario contexts for pipeline development. The [historical path command](historical-path-experiment.md) generates repeatable 20-week paths from the 2017 annotation-proxy profile. The [20-path experiment](../../data/trajectories/runs/france-2017-path-experiment-2026-12-16-v3/summary.json) compares those paths in-sample with the same 49 annotations used for fitting. A [2027 run diagnostic](../../data/trajectories/runs/fr-2027-incomplete-diagnostic-2026-12-16/summary.json) demonstrates the current candidate-roster path generator and exposes unavailable event impacts. These are sufficient for mechanics and tuning work. They do not update the canonical accepted layer or turn hypothetical responses into measured effects.

## Scientific limits requiring external evidence

- The 75 matched modeled cells came from one convenience sample per scope and hypothetical, largely anonymous vignettes. Controls reveal variation across calls and actor/target contexts. Before analytical use, predeclare acceptance measures, obtain independently repeated controls across vignettes and samples, review actor/target-specific inputs, and assess sensitivity to intensity and structural assumptions. The current controls do not establish representativeness or causality.
- Analytical historical incidence claims remain blocked: source coverage of the 485 target campaign days is incomplete, actor/type exposure and first-known-time evidence are incomplete. This does not block exploratory simulation. The agent-assisted event and actor proposals are available for tuning, with unknown periods kept explicit. Reconstructed GDELT archive hashes do not recover original acquisition receipts or prove complete news coverage.
- No compatible prospective held-out poll pair is available. The [polling preflight](../../data/trajectories/prospective-poll-validation-template.json) is a blocked template, not authenticated timestamps or a score. A validated poll observation model for sampling uncertainty, house effects and overlap, plus whole-election holdouts, is still needed. Poll changes do not identify individual event effects.

Raw response-control prompts and persona records are local, access-restricted and Git-ignored; aggregate reports and frozen precomputes are included separately. If an external reviewer needs the private records, share them through an appropriate agreed channel rather than committing them. Reviewers should treat the code, data coverage, privacy handling and scientific claims as separate questions.
