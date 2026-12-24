# 2027 v1 online sensitivity smoke grid

Eight stateful cases completed: seeds 2027 and 2028, gain 0.5, retention 0.5 and 1.0, and assumed reach 0% and 100%. Each uses a two-week rolling start on 5 April 2027 and three generated events. A rolling start resets prior campaign state, so this is a bounded integration check, not a full-campaign sensitivity estimate. All eight cases reported zero unavailable responses; 0% reach requires no ordinary provider responses. The event-path hashes match across the four cases for each seed.

The final grid made 251 successful provider attempts, with 776,841 recorded tokens and no audited provider-call failures. An earlier grid attempt was stopped after 47 attempts when cache and inactive-choice safeguards were strengthened; it is not included in the final grid. Retention 0.5 versus 1.0 produced identical final shares for seed 2027 and different shares for seed 2028; this small example cannot calibrate retention or estimate model uncertainty.

`sweep.json` contains each case, coverage, final shares and across-seed ranges. The provider caches, nonsecret cache identity and path records are separately packaged in [`../fr-2027-v1-grid-v4-bundle.tar.gz`](../fr-2027-v1-grid-v4-bundle.tar.gz), SHA-256 `f0fc4b41a05bc86fbbab29971ab6aec745d7f3807adb535362c1f4e933ec4545`. Local audit paths were made repository-relative and affected record hashes recomputed before distribution; event paths and simulated shares are unchanged. The archive contains synthetic model outputs and provider audit metadata; the cache identity includes configuration-file hashes, not their contents. Verify its externally recorded hash and internal manifest before extraction:

```sh
shasum -a 256 data/trajectories/runs/fr-2027-v1-grid-v4-bundle.tar.gz
python3 -m scripts.trajectories.bundle_v1_grid --verify data/trajectories/runs/fr-2027-v1-grid-v4-bundle.tar.gz
```

To regenerate the bundle from this workspace, run:

```sh
python3 -m scripts.trajectories.bundle_v1_grid --grid data/trajectories/runs/fr-2027-v1-online-grid-v2 --cache data/trajectories/runs/fr-2027-v1-grid-v2-cache --context data/trajectories/runs/fr-2027-v1-grid-v2-cache-context.json --output NEW_BUNDLE.tar.gz
```

Exact cache hits depend on matching bridge code, persona index, roster, event, state and environment fingerprints. These are assumption sensitivities, not a forecast or confidence interval. The dated working poll baseline is not updated by the live event feed.

After verifying and extracting the bundle into `BUNDLE_DIR`, the following replays the first full-reach case with no provider calls. It fails on cache misses unless incomplete diagnostics are explicitly allowed. The canonical inputs must first be installed as described in the [v1 guide](../../../docs/trajectories/v1.md).

```sh
python3 -m scripts.trajectories.run_2027 --paths 1 --seed 2027 --fixed-event-path --stateful-panel \
  --impact-library data/trajectories/impact-library/precomputed-impact-matched-monotonic-v2.json \
  --baseline data/trajectories/impact-library/registered-baseline-2027-v1.json \
  --panel data/trajectories/persona-panel/explorer-panel-200-v1.json \
  --exposure-plan data/trajectories/persona-panel/explorer-exposure-200-v1.json \
  --impact-gain 0.5 --persuasion-weekly-retention 0.5 --exposure-scenario full \
  --start-date 2027-04-05 --obsv-cache-only --obsv-response-format simplex-transfer \
  --obsv-cache-dir BUNDLE_DIR/cache --obsv-cache-context BUNDLE_DIR/cache-context.json --output NEW_OUTPUT
```

Portable cache-only mode validates the local bridge and prompt source fingerprint against the recorded cache identity, and uses the archived persona-index digest rather than requiring the 1.8 GB provider persona index, Node dependencies or credentials. A cache miss fails closed. New provider calls still require the real index, Node dependencies and credentials. This procedure was checked against the bundled case: event paths and weekly shares matched exactly, with zero unavailable responses and no provider audit file or provider calls. The local special WebKit binary was not used for browser checks; CI remains responsible for WebKit.

The grid was generated before the online cache identity was extended to include the generated chart-data hash. The portable recorded context intentionally preserves its original cache keys; fresh online runs use the stronger identity and will not silently reuse the older entries.

The same bundle is also available as the [v1.0.0 release asset](https://github.com/dsleo/obsv/releases/download/v1.0.0/fr-2027-v1-grid-v4-bundle.tar.gz).
