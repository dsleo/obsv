"""Run the frozen count models only on coverage-qualified historical campaigns.

No fallback turns discovery summaries or unknown daily counts into training
targets. With no qualified campaigns, emit a blocked report with no new scores.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics

from scripts.trajectories.historical_count_fit import _cdf_crps, _predictive_pmf
from scripts.trajectories.historical_selection import CAMPAIGN_TYPES, PLANNED_TYPES
from scripts.trajectories.historical_source_acquisition import read_lines
from scripts.trajectories.historical_events import DEFAULT_OUT
from scripts.trajectories.historical_window_completion import windows, validated_window_rows
from scripts.trajectories.sparse_count_model import MODEL_FEATURES, fit_count_model, weekly_features


def canonical_weekly(rows, start):
    streams = {"campaign_dependent": [0] * 20, "planned_sequence_arrivals": [0] * 20}
    for row in rows:
        kind = row["mapping"]["eventType"]
        role = "campaign_dependent" if kind in CAMPAIGN_TYPES else "planned_sequence_arrivals" if kind in PLANNED_TYPES else None
        if role:
            week = (date.fromisoformat(row["occurred"]["startDate"]) - start).days // 7
            streams[role][week] += 1
    return streams


def compare_qualified_campaigns(campaigns):
    """Frozen coefficients fit earlier campaigns; test lags use past test weeks.

    This is retrospective next-week count prediction, not a fully unconditioned
    20-week rollout or an as-of forecast. No history crosses campaign boundaries.
    """
    results = []
    identifiers = set()
    intervals = []
    for campaign in campaigns:
        identifier = campaign.get("id")
        if not isinstance(identifier, str) or not identifier or identifier in identifiers:
            raise ValueError("campaign IDs must be unique nonempty strings")
        identifiers.add(identifier)
        try:
            start = date.fromisoformat(campaign["start"])
            end = date.fromisoformat(campaign["end"]) if "end" in campaign else start + timedelta(days=139)
            streams = campaign["streams"]
            if (end - start).days != 139 or any(not isinstance(streams[name], list) or len(streams[name]) != 20
                    or any(type(value) is not int or value < 0 or value >= 512 for value in streams[name])
                    for name in ("campaign_dependent", "planned_sequence_arrivals")):
                raise ValueError("campaigns require 20 weekly nonnegative counts within predictive support")
        except (KeyError, TypeError) as exc:
            raise ValueError("campaigns require a 140-day interval and both count streams") from exc
        intervals.append((start, end, identifier))
    intervals.sort()
    if any(right[0] <= left[1] for left, right in zip(intervals, intervals[1:])):
        raise ValueError("campaign intervals must not overlap")
    campaigns = sorted(campaigns, key=lambda row: row["start"])
    for index, heldout in enumerate(campaigns):
        training = campaigns[:index]
        if not training:
            continue
        for name, other in (("campaign_dependent", "planned_sequence_arrivals"),
                            ("planned_sequence_arrivals", "campaign_dependent")):
            targets, features, all_counts = [], [], []
            for campaign in training:
                own, alternate = campaign["streams"][name], campaign["streams"][other]
                targets.extend(own[1:])
                all_counts.extend(own)
                features.extend(weekly_features(own, alternate, week) for week in range(1, 20))
            fits = {model: fit_count_model(targets, features, model=model) for model in MODEL_FEATURES}
            scores = {model: [] for model in (*MODEL_FEATURES, "baseline_all_prefix")}
            trace = []
            own, alternate = heldout["streams"][name], heldout["streams"][other]
            for week in range(1, 20):
                predictors = weekly_features(own, alternate, week)
                forecasts = {}
                for model in scores:
                    pmf = (_predictive_pmf(sum(all_counts) + .5, len(all_counts), limit=512)
                           if model == "baseline_all_prefix" else fits[model].predictive_pmf(predictors))
                    value = {"crps": _cdf_crps(pmf, own[week]),
                             "negativeLogScore": -math.log(pmf[own[week]]),
                             "zeroBrier": (pmf[0] - int(own[week] == 0)) ** 2}
                    scores[model].append(value)
                    forecasts[model] = {"probabilityZero": pmf[0], "scores": value}
                trace.append({"weekIndex": week, "observed": own[week], "features": predictors, "forecasts": forecasts})
            results.append({"heldOutCampaign": heldout["id"], "trainingCampaigns": [r["id"] for r in training],
                "stream": name, "scoredWeeks": 19,
                "scores": {model: {key: statistics.mean(r[key] for r in values) for key in values[0]}
                           for model, values in scores.items()}, "weekly": trace})
    return results


def build(events=DEFAULT_OUT):
    events = Path(events)
    out = events / "completion"
    reviewed = out / "reviewed-daily-panel.jsonl"
    panel = read_lines(reviewed) if reviewed.exists() else []
    eligible, excluded = [], []
    definitions = windows(events)
    for window in definitions:
        start, end = date.fromisoformat(window["start"]), date.fromisoformat(window["end"])
        try:
            rows = validated_window_rows(events, window, panel)
        except ValueError as error:
            excluded.append({"windowId": window["id"], "reason": str(error)})
            continue
        if window["regime"] == "non_election":
            excluded.append({"windowId": window["id"], "reason": "Non-election context is a separate regime; not pooled with campaign action exposure"})
            continue
        eligible.append({**window, "streams": canonical_weekly(rows, start)})
    scores = compare_qualified_campaigns(eligible)
    report = {"schemaVersion": 1, "status": "completed_retrospective_count_comparison" if scores else "blocked_no_coverage_qualified_campaign_comparison",
        "historicallyValidated": False, "asOfForecastValidated": False, "option2": "deferred",
        "recommendedDefault": "baseline_provisional_operational_choice_not_model_selection",
        "qualifiedCampaigns": [r["id"] for r in eligible], "excludedWindows": excluded,
        "crossCampaignComparisons": scores,
        "protocol": {"models": list(MODEL_FEATURES) + ["baseline_all_prefix"],
            "parameterFit": "Earlier coverage-qualified election campaigns only; no test-campaign coefficient fitting",
            "history": "Past observed weeks of the test campaign; reset at every campaign boundary",
            "target": "Reviewed occurrence counts under the declared source frame, not article or summary counts",
            "weekZero": "Held-out week zero conditions history; forecast weeks 1 through 19",
            "selection": "No hyperparameter or model selection on held-out scores",
            "scope": "Retrospective raw arrival counts; final state-constrained emissions and as-of availability require separate evaluation"},
        "limitations": ["No score is produced from an uncovered week or a provisional source-summary series",
            "2017 has already been used for development; inspected windows are not pristine prospective holdouts",
            "A small number of elections limits claims even after coverage review"],
        "codeSHA256": sha256(Path(__file__).read_bytes()).hexdigest()}
    path = out / "option1-multiwindow-comparison.json"
    path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: report[key] for key in ("status", "qualifiedCampaigns", "excludedWindows", "option2")}, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    build(args.events)


if __name__ == "__main__":
    main()
