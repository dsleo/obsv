"""Out-of-sample check of the impact gain fitted on the 2022 backtest.

Model: observed = gain * predicted, least squares through the origin, pooled over
all (event, candidate) cells of the scored events.

Outputs leave-one-event-out MSE for the fitted gain, 1.0 and 0.5, the LOO gain
distribution, an event-bootstrap 90% interval, and the same checks without the
Ukraine invasion event.

Usage: python3 scripts/trajectories/gain_loo_2022.py
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUMMARY = ROOT / "data/trajectories/historical/backtest-2022-v4/summary.json"
OUT = ROOT / "data/trajectories/historical/backtest-2022-v4/gain-loo.json"
UKRAINE_DATE = "2022-02-24"
BOOT_REPS = 2000
SEED = 2022


def load_events():
    events = json.load(open(SUMMARY, encoding="utf-8"))["events"]
    scored = [e for e in events if e.get("status") == "scored" and e.get("observed")]
    return [
        {
            "date": e["date"],
            "cells": [
                (e["predictedFullReach"][c], o)
                for c, o in e["observed"].items()
                if c in e["predictedFullReach"]
            ],
        }
        for e in scored
    ]


def fit_gain(events):
    num = sum(p * o for ev in events for p, o in ev["cells"])
    den = sum(p * p for ev in events for p, o in ev["cells"])
    return num / den


def mse(gain, events):
    errs = [(gain * p - o) ** 2 for ev in events for p, o in ev["cells"]]
    return sum(errs) / len(errs)


def pct(values, q):
    s = sorted(values)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def loo(events):
    """Each held-out event is predicted with a gain fitted on the other events."""
    gains, sq_fit, sq_one, sq_half = [], [], [], []
    for i, held in enumerate(events):
        rest = events[:i] + events[i + 1:]
        g = fit_gain(rest)
        gains.append(g)
        for p, o in held["cells"]:
            sq_fit.append((g * p - o) ** 2)
            sq_one.append((p - o) ** 2)
            sq_half.append((0.5 * p - o) ** 2)
    n = len(sq_fit)
    return gains, {
        "fitted": sum(sq_fit) / n,
        "gain_1.0": sum(sq_one) / n,
        "gain_0.5": sum(sq_half) / n,
    }


def bootstrap(events):
    rng = random.Random(SEED)
    gains = []
    for _ in range(BOOT_REPS):
        sample = [events[rng.randrange(len(events))] for _ in events]
        gains.append(fit_gain(sample))
    return gains


def summarise(events):
    full = fit_gain(events)
    loo_gains, loo_mse = loo(events)
    boot = bootstrap(events)
    return {
        "events": len(events),
        "cells": sum(len(ev["cells"]) for ev in events),
        "fitted_gain": round(full, 4),
        "in_sample_mse": {
            "fitted": round(mse(full, events), 4),
            "gain_1.0": round(mse(1.0, events), 4),
            "gain_0.5": round(mse(0.5, events), 4),
        },
        "loo_mse": {k: round(v, 4) for k, v in loo_mse.items()},
        "loo_gain": {
            "median": round(pct(loo_gains, 0.5), 4),
            "p5": round(pct(loo_gains, 0.05), 4),
            "p95": round(pct(loo_gains, 0.95), 4),
            "min": round(min(loo_gains), 4),
            "max": round(max(loo_gains), 4),
        },
        "bootstrap_gain_90": [round(pct(boot, 0.05), 4), round(pct(boot, 0.95), 4)],
        "bootstrap_median": round(pct(boot, 0.5), 4),
    }


def main():
    events = load_events()
    result = {
        "source": str(SUMMARY.relative_to(ROOT)),
        "model": "observed = gain * predicted, least squares through origin, pooled cells",
        "all_events": summarise(events),
        "excluding_ukraine": summarise(
            [ev for ev in events if ev["date"] != UKRAINE_DATE]
        ),
        "loo_gains_all": [round(g, 4) for g in loo(events)[0]],
    }
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "loo_gains_all"}, indent=2))


def self_check():
    events = load_events()
    assert len(events) == 39, len(events)
    assert sum(len(ev["cells"]) for ev in events) == 468
    g = fit_gain(events)
    # Must match the fit recorded in summary.json ("all" slopeObservedOnPredicted 0.5129).
    assert abs(g - 0.5129) < 0.001, g
    assert abs(mse(1.0, events) - 0.368) < 0.002, mse(1.0, events)
    print("self-check ok: gain %.4f" % g)


if __name__ == "__main__":
    if "--check" in sys.argv:
        self_check()
    else:
        self_check()
        main()
