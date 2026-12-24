# Synthetic 2022 gain-0.5 campaign

Retrospective stateful replay of 44 historical events with a 200-person synthetic panel, gain 0.5, full assumed exposure and no withdrawals. The starting panel is calibrated once to the last compatible pre-event poll. No poll resets occur. All 2,200 provider attempts succeeded. Cache-only replay produced 44 hits and exactly matched event traces and poll scores.

Across 290 polls the replay MSE is 5.295 versus 5.770 for the unchanged starting poll and 0.893 for the most recent earlier-date poll. Against the 2022 first round, candidate MSE is 15.169 versus 3.568 for the latest poll; both produce the actual top two. Poll dates do not establish publication or fieldwork availability; the provider may know historical outcomes. This is a synthetic retrospective comparison, not a prospective or causal validation.

The audit, input hashes, scores and response cache are stored alongside this note. Exact cache replay requires matching code and environment fingerprints. Gain 0.5 was selected from retrospective isolated-event analysis; it is not an independent campaign calibration.
