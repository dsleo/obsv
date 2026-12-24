# Trajectory run index

This index identifies the run outputs linked from the current reviewer materials. Each output directory is immutable and includes its summary and per-path records.

## Current reviewer examples

- [`historical-incidence-input-bridge-2026-12-17-v2`](historical-incidence-input-bridge-2026-12-17-v2/summary.json) reconciles all 33 actor proposal keys and 485 panel days against the canonical gate; it supersedes the v1 report's incorrect zero proposal count.

- [`fr-2027-context-pilot-applied-2026-12-16-v4`](fr-2027-context-pilot-applied-2026-12-16-v4/summary.json) applies one occurrence-specific synthetic debate response; 31 impacts remain unavailable. See the [pilot protocol](../../../docs/trajectories/context-specific-impact-pilot-2026-12-16.md).
- [`france-wcep-listing-benchmark-2026-12-16-v2`](france-wcep-listing-benchmark-2026-12-16-v2/summary.json) gates four complete source-listing windows and reports three chronological test campaigns. It predicts WCEP listings, not all campaign events, and the windows have been inspected.

- [`fr-2027-assumption-example-2026-12-16`](fr-2027-assumption-example-2026-12-16/comparison.json) is a same-path sensitivity with one arbitrary analyst assumption and an explicit zero assumption for otherwise unavailable events. It is not a forecast or measured opinion effect.
- [`france-cross-campaign-annotation-diagnostic-2026-12-16`](france-cross-campaign-annotation-diagnostic-2026-12-16/summary.json) compares collected annotations from an earlier campaign to an already-inspected later campaign. It is not a complete-incidence or pristine held-out score.

- [`france-2017-path-experiment-2026-12-16-v3`](france-2017-path-experiment-2026-12-16-v3/summary.json) is the current 20-path run using the canonical provisional 2017 parameter profile. It compares with the same 49 annotations used for fitting.
- [`france-2017-agent-path-sensitivity-2026-12-16-v2`](france-2017-agent-path-sensitivity-2026-12-16-v2/summary.json) is the current 20-path sensitivity using 47 agent-eligible proposals and excluding the two Bayrou joint-announcement rows.
- [`fr-2027-incomplete-diagnostic-2026-12-16`](fr-2027-incomplete-diagnostic-2026-12-16/summary.json) is the one-path 2027 event and state mechanics diagnostic. It records unavailable ordinary impacts explicitly.

## Earlier runs

The directories `france-2017-path-experiment-2026-12-16`, `france-2017-path-experiment-2026-12-16-v2`, and `france-2017-agent-path-sensitivity-2026-12-16` are earlier iterations of the same examples. They remain for provenance. Use the `v3` canonical run and `v2` agent sensitivity as the current references.

[`fr-2027-conditional-v1`](fr-2027-conditional-v1/summary.json) is a frozen earlier implementation run. It does not represent the current v4 runtime contract.
