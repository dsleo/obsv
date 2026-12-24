"""Fading check on the 2022 backtest: observed same-pollster change in four post-event windows.

Primary sample: scored events with no other scored event in the following 56 days.
Sensitivity (confounded, for comparison only): all scored events.
Run from the repo root: python -m scripts.trajectories.fading_windows_2022
"""
from __future__ import annotations

import json
import random
from datetime import date
from pathlib import Path

from .backtest_2022_events import POLLS, ROSTER, observed

ROOT = Path(__file__).resolve().parents[2]
SUMMARY = ROOT / "data/trajectories/historical/backtest-2022-v4/summary.json"
OUTPUT = ROOT / "data/trajectories/historical/backtest-2022-v4/fading-windows.json"
WINDOWS = [("days2_8", 2, 8), ("days9_15", 9, 15), ("days16_29", 16, 29), ("days30_56", 30, 56)]
HORIZON = 56
BOOTSTRAP = 2000
EXPECTED_QUALIFYING = ["2022-04-05"]  # reproducibility check, set from the first run


def scored_events(summary):
    return [e for e in summary["events"] if e["status"] == "scored"]


def qualifying(events):
    dates = [date.fromisoformat(e["date"]) for e in events]
    return [e for i, e in enumerate(events)
            if not any(0 < (dates[j] - dates[i]).days <= HORIZON for j in range(len(events)) if j != i)]


def slope(cells):
    """Observed on predicted through the origin, pooled over events (same as backtest score())."""
    rows = [pair for event in cells for pair in event]
    denominator = sum(p * p for p, _ in rows)
    return sum(p * o for p, o in rows) / denominator if denominator else None


def interval(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    return [values[int(0.05 * len(values))], values[int(0.95 * len(values)) - 1]]


def analyse(events, polls):
    names = [name for name, _, _ in WINDOWS]
    per = {name: {} for name in names}
    for name, start, end in WINDOWS:
        for i, e in enumerate(events):
            obs = observed(polls, date.fromisoformat(e["date"]), after_from=start, after_to=end)
            if obs:
                per[name][i] = [(e["predictedFullReach"][c], obs["delta"][c]) for c in ROSTER]
    point = {name: slope(list(per[name].values())) for name in names}
    result = {"events": len(events), "windows": {}}
    boot = {name: [] for name in names}
    ratio = {name: [] for name in names[1:]}
    if len(events) >= 2:  # bootstrap resamples events; one event gives no interval
        rng = random.Random(2022)
        for _ in range(BOOTSTRAP):
            idx = [rng.randrange(len(events)) for _ in range(len(events))]
            draw = {name: slope([per[name][i] for i in idx if i in per[name]]) for name in names}
            for name in names:
                boot[name].append(draw[name])
            for name in names[1:]:
                if draw[name] is not None and draw["days2_8"]:
                    ratio[name].append(draw[name] / draw["days2_8"])
    for name in names:
        result["windows"][name] = {"eventsWithPolls": len(per[name]), "slope": point[name],
                                   "slope90": interval(boot[name])}
    result["retentionVsDays2_8"] = {
        name: {"ratio": point[name] / point["days2_8"] if point[name] is not None and point["days2_8"] else None,
               "ratio90": interval(ratio[name])}
        for name in names[1:]}
    return result


def build(summary, polls):
    events = scored_events(summary)
    clean = qualifying(events)
    return {
        "schemaVersion": 1, "status": "exploratory_fading_windows", "releaseReady": False,
        "rule": f"scored events with no other scored event in the following {HORIZON} days",
        "pollArchiveEnd": max(p["d"] for p in polls),
        "qualifyingEvents": [{"date": e["date"], "title": e["title"]} for e in clean],
        "primary": analyse(clean, polls),
        "sensitivityAllScoredConfounded": analyse(events, polls),
    }


if __name__ == "__main__":
    polls = json.loads(POLLS.read_text())["sondages"]
    summary = json.loads(SUMMARY.read_text())
    result = build(summary, polls)
    assert [e["date"] for e in result["qualifyingEvents"]] == EXPECTED_QUALIFYING, result["qualifyingEvents"]
    assert [e["date"] for e in qualifying(scored_events(summary))] == EXPECTED_QUALIFYING
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({"qualifying": result["qualifyingEvents"], "primary": result["primary"]}, ensure_ascii=False, indent=1))
