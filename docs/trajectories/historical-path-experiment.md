# France 2017 exploratory path experiment

Generate reproducible 20-week event paths using the current France 2017 annotation-proxy parameter profile, then compare their emitted event counts with the same 49 in-window annotations used to fit that profile.

```sh
npm run data:simulate-france-2017-paths -- \
  --paths 100 \
  --seed 2027 \
  --parameter-mode posterior \
  --output data/trajectories/runs/france-2017-path-experiment-<run-id>
```

The output directory must be new. A [20-path canonical-profile run](../../data/trajectories/runs/france-2017-path-experiment-2026-12-16-v3/summary.json) and a [20-path agent-proposal sensitivity](../../data/trajectories/runs/france-2017-agent-path-sensitivity-2026-12-16-v2/summary.json) are already available. It contains one full JSON event trace per seed and a `summary.json` with the profile, annotation, source, and path hashes; total, stream, and per-type comparisons; and observed annotation counts. Each emitted event record can be reconstructed from its path trace, parameter profile, and seed. `--parameter-mode point` uses fitted point parameters for a fixed-parameter comparison. The default posterior mode samples rate and type parameters once per path.

For an agent-coded proposal sensitivity, pass `--parameter-source agent-proposals` and choose a new output directory:

```sh
npm run data:simulate-france-2017-paths -- \
  --paths 100 \
  --seed 4200 \
  --parameter-source agent-proposals \
  --output data/trajectories/runs/france-2017-agent-path-sensitivity-<run-id>
```

This mode uses the 47 `exploratoryReplayEligible` proposal rows inside the 2017 window to recompute campaign-dependent and planned-arrival counts and type mixes. It retains the existing Gamma rate prior and per-type Dirichlet concentrations, as well as the existing legal-transition profile. The two excluded rows are Bayrou's joint-announcement records. The summary records the proposal artifact hash, the excluded occurrence IDs, and `rateFitEligible: false`. This is an agent-tuned, in-sample sensitivity using the same rows for tuning and comparison. It does not update the canonical fitted profile or annotations.

The command evaluates event generation mechanics and parameter tuning. The default compares paths with the same incomplete annotations used for fitting, and the agent-proposal mode compares to the same 47 proposal rows used for its sensitivity fit. Both are in-sample and produce no held-out score. The canonical 49 occurrences and the 47 agent-eligible proposals are incomplete lower-bound sets, not complete censuses. Generated paths use fictional demo actors and do not simulate candidate-specific opinion changes. The command does not change benchmark readiness or analytical release gates.
