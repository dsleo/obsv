# Synthetic 2022 stateful provider replay

One retrospective run, 44 event responses, 200 synthetic personas, full reach, no withdrawals, impact gain 1 and no fading. It starts at the last compatible pre-event poll and carries the persona state forward without resetting to polls. All 2,213 audited provider attempts succeeded, under a 3,000-attempt budget. A separate cache-only replay produced 44 hits and identical event traces and poll scores. The response cache is stored in `response-cache/` alongside these artifacts.

```sh
python3 -m scripts.trajectories.replay_2022_stateful --mode online --max-attempts 3000 --deadline-seconds 1800 --audit-path NEW_AUDIT --cache-dir CACHE --output NEW_OUTPUT
python3 -m scripts.trajectories.compare_replay_baselines NEW_OUTPUT
python3 -m scripts.trajectories.score_2022_endpoint NEW_OUTPUT
python3 -m scripts.trajectories.replay_2022_stateful --mode cache-only --cache-dir data/trajectories/runs/france-2022-stateful-provider-full-2026-12-19/response-cache --output NEW_CACHE_OUTPUT
```

The provider run started before the optional gain flag was introduced and applied full responses, equivalent to the current gain 1. This is a retrospective synthetic comparison, not a forecast or causal validation. Poll fieldwork and publication times are unknown; the provider may know historical outcomes. Exposure and withdrawal defaults are assumptions. The comparison's bootstrap covers poll-date variability only. Cache reproduction requires the original cache and matching execution environment; regeneration can differ.
