# Synthetic transfer and response mechanics sensitivity

This is an offline toy, not a 2022 backtest or provider response study. It uses 100 equal-weight fictional personas starting with equal candidate shares and 20% abstention, 50% seeded event exposure, historical event dates, and a hand-written response that transfers 0, 0.01 or 0.03 of each exposed persona's abstention per event to the first roster candidate. On 1 February it applies no hypothetical withdrawal, routes the fifth roster candidate's support to abstention, or routes it to the first candidate. The toy exercises path-dependent mechanics, not actual candidate behavior; no event semantic content is used by the toy response. The MSE values are diagnostic outputs and have no calibration interpretation.

Reproduce with `python3 -m scripts.trajectories.synthetic_transfer_sensitivity --output /tmp/toy-transfer-summary.json`. A provider-backed or empirically grounded transfer and response sensitivity remains outstanding.
