"""Compare the frozen count models on a WCEP-defined weekly target.

The target is the number of WCEP France-candidate summary records listed in
each 20-week election window. One WCEP summary row is one target unit and its
portal listing date determines the week. This is deliberately not represented
as a census of real-world event occurrences.
"""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics

from scripts.trajectories.historical_count_fit import _cdf_crps, _predictive_pmf
from scripts.trajectories.historical_events import DEFAULT_OUT
from scripts.trajectories.historical_multiwindow_comparison import read_lines
from scripts.trajectories.historical_window_completion import windows
from scripts.trajectories.sparse_count_model import MODEL_FEATURES, fit_count_model, weekly_features


def build_series(events: Path) -> tuple[list[dict], dict]:
    election_windows = [w for w in windows(events) if w["regime"] == "election"]
    definitions = {w["id"]: w for w in election_windows}
    source_path = events / "benchmark/france-presidential-wcep-reconciliation.jsonl"
    source_rows = read_lines(source_path)
    series = []
    per_window = {}
    for window in election_windows:
        start = date.fromisoformat(window["start"])
        weekly = [0] * 20
        rows = [r for r in source_rows if r["campaignId"] == window["id"]]
        ids = [r["sourceRecordId"] for r in rows]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Duplicate WCEP summary ID in {window['id']}")
        for row in rows:
            listed = date.fromisoformat(row["date"])
            offset = (listed - start).days
            if not 0 <= offset < 140:
                raise ValueError(f"WCEP row falls outside frozen window: {row['sourceRecordId']}")
            weekly[offset // 7] += 1
        series.append({**window, "counts": weekly})
        per_window[window["id"]] = {
            "window": {"start": window["start"], "end": window["end"], "weeks": 20},
            "summaryRecordCount": len(rows),
            "weeklyCounts": weekly,
            "datesWithOneOrMoreSummaries": sum(n > 0 for n in weekly),
            "wcepListingDates": sorted(r["date"] for r in rows),
            "sourceRecordIds": sorted(ids),
        }
    dataset = {
        "schemaVersion": 1,
        "datasetId": "france-presidential-wcep-france-candidate-summary-counts-v1",
        "status": "source_defined_listing_counts_not_real_world_incidence",
        "target": "Count of WCEP France-candidate summary records listed per week.",
        "unit": "One row in the existing WCEP France-candidate reconciliation queue.",
        "dateConvention": "Use the WCEP daily page/listing date; do not substitute the occurrence or publisher date.",
        "selectionConvention": "Use all source records already selected into france-presidential-wcep-reconciliation.jsonl, including rows later excluded or marked uncertain under the occurrence policy. This measures the candidate-listing stream before event-scope adjudication.",
        "windows": per_window,
        "input": {
            "path": str(source_path.relative_to(events)),
            "sha256": sha256(source_path.read_bytes()).hexdigest(),
            "recordCount": len(source_rows),
        },
        "limitations": [
            "WCEP is an editorially selected current-events record, not an exhaustive news or occurrence census.",
            "The France-candidate extraction is a discovery filter; a row can be a false match, update, compound summary, or out-of-scope item.",
            "A week with zero selected WCEP summaries means no candidate row was listed by this extraction, not that no event occurred.",
            "Scores evaluate the WCEP listing process and cannot be described as real-world event-incidence skill.",
        ],
    }
    return series, dataset


def _scores(campaigns: list[dict]) -> list[dict]:
    results = []
    campaigns = sorted(campaigns, key=lambda row: row["start"])
    for index, heldout in enumerate(campaigns):
        training = campaigns[:index]
        if not training:
            continue
        targets, features, all_counts = [], [], []
        for campaign in training:
            own = campaign["counts"]
            other = [0] * 20  # Single WCEP summary stream; no second stream exists.
            targets.extend(own[1:])
            all_counts.extend(own)
            features.extend(weekly_features(own, other, week) for week in range(1, 20))
        matched_baseline = {
            "shape": sum(targets) + .5,
            "rate": len(targets),
            "eventCount": sum(targets),
            "weekExposure": len(targets),
            "posteriorMeanPerWeek": (sum(targets) + .5) / len(targets),
        }
        all_prefix_baseline = {
            "shape": sum(all_counts) + .5,
            "rate": len(all_counts),
            "eventCount": sum(all_counts),
            "weekExposure": len(all_counts),
            "posteriorMeanPerWeek": (sum(all_counts) + .5) / len(all_counts),
        }
        fits = {model: fit_count_model(targets, features, model=model) for model in MODEL_FEATURES}
        score_rows = {model: [] for model in (*MODEL_FEATURES, "baseline_all_prefix")}
        trace = []
        own = heldout["counts"]
        other = [0] * 20
        for week in range(1, 20):
            predictors = weekly_features(own, other, week)
            forecasts = {}
            for model in score_rows:
                pmf = (_predictive_pmf(sum(all_counts) + .5, len(all_counts), limit=512)
                       if model == "baseline_all_prefix" else fits[model].predictive_pmf(predictors))
                observed = own[week]
                value = {
                    "crps": _cdf_crps(pmf, observed),
                    "negativeLogScore": -math.log(max(pmf[observed], 1e-300)),
                    "zeroBrier": (pmf[0] - int(observed == 0)) ** 2,
                }
                score_rows[model].append(value)
                forecasts[model] = {"probabilityZero": pmf[0], "predictiveMean": sum(i*p for i,p in enumerate(pmf)), "scores": value}
            trace.append({"weekIndex": week, "observedWcepSummaryCount": own[week], "features": predictors, "forecasts": forecasts})
        results.append({
            "heldOutCampaign": heldout["id"],
            "trainingCampaigns": [r["id"] for r in training],
            "scoredWeeks": 19,
            "baselinePosteriorParameters": {
                "matchedBaseline": matched_baseline,
                "allPrefixBaseline": all_prefix_baseline,
            },
            "scores": {model: {key: statistics.mean(r[key] for r in values) for key in values[0]}
                       for model, values in score_rows.items()},
            "weekly": trace,
        })
    return results


def build(events: Path = DEFAULT_OUT) -> dict:
    events = Path(events)
    completion = events / "completion"
    campaigns, dataset = build_series(events)
    dataset_path = completion / "wcep-only-weekly-summary-counts.json"
    dataset_path.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n")
    all_counts = [count for campaign in campaigns for count in campaign["counts"]]
    total_summaries = sum(all_counts)
    baseline_parameters = {
        "schemaVersion": 1,
        "parameterSetId": "wcep-france-candidate-summary-poisson-baseline-v1",
        "status": "provisional_source_process_calibration_not_real_world_event_rate",
        "target": dataset["target"],
        "countModel": "N_week | lambda_WCEP ~ Poisson(lambda_WCEP)",
        "prior": {
            "family": "Jeffreys rate prior",
            "density": "p(lambda_WCEP) proportional to lambda_WCEP^(-1/2)",
            "equivalentGammaShape": 0.5,
            "equivalentGammaRate": 0.0,
            "note": "Improper prior; the posterior is proper after observing the WCEP listing counts.",
        },
        "posterior": {
            "family": "Gamma",
            "parameterization": "shape-rate",
            "shape": total_summaries + 0.5,
            "rate": len(all_counts),
            "meanSummariesPerWeek": (total_summaries + 0.5) / len(all_counts),
            "variance": (total_summaries + 0.5) / len(all_counts) ** 2,
            "maximumLikelihoodRatePerWeek": total_summaries / len(all_counts),
        },
        "oneWeekPosteriorPredictive": {
            "family": "Negative Binomial (Gamma-Poisson mixture)",
            "shape": total_summaries + 0.5,
            "successProbability": len(all_counts) / (len(all_counts) + 1),
            "mean": (total_summaries + 0.5) / len(all_counts),
        },
        "observations": {
            "candidateSummaryCount": total_summaries,
            "weeklyExposure": len(all_counts),
            "campaignWindows": {c["id"]: {"summaryCount": sum(c["counts"]), "weeks": len(c["counts"])} for c in campaigns},
            "inputDataset": str(dataset_path.relative_to(events)),
        },
        "limitations": [
            "The rate is for WCEP France-candidate summary listings, not all real-world events.",
            "It pools four election campaigns and does not model campaign-to-campaign variation.",
            "The 2017 window was used during development; this is a provisional operating parameter, not a validated general rate.",
        ],
    }
    parameter_path = completion / "wcep-only-baseline-parameters.json"
    parameter_path.write_text(json.dumps(baseline_parameters, indent=2, ensure_ascii=False) + "\n")
    comparisons = _scores(campaigns)
    report = {
        "schemaVersion": 1,
        "status": "completed_wcep_listing_target_comparison",
        "historicallyValidated": False,
        "asOfForecastValidated": False,
        "target": "Weekly WCEP France-candidate summary-record counts; the listing process is the estimand.",
        "recommendedDefault": "baseline_pending_cross_campaign_replication",
        "qualifiedCampaigns": [r["id"] for r in campaigns],
        "comparisons": comparisons,
        "fullDataBaselineParameters": str(parameter_path.relative_to(events)),
        "protocol": {
            "models": list(MODEL_FEATURES) + ["baseline_all_prefix"],
            "parameterFit": "Earlier election windows only; week zero excluded from fit targets.",
            "heldOutHistory": "Earlier WCEP weeks within held-out window supply recent-count features.",
            "dateConvention": "WCEP listing date.",
            "windowSplit": "Expanding campaign chronology; no future campaign data used for earlier fits.",
            "scope": "One total WCEP candidate-summary stream; previous-other-stream feature is structurally zero.",
            "scoring": "Discrete weekly CRPS, negative log predictive probability and Brier score for zero; lower is better.",
        },
        "limitations": [
            "This is not the former two-stream typed-arrival Option 1 evaluation; it is its one-stream WCEP-summary-count adaptation.",
            "The 2007 window is training only; score-bearing held-out windows are 2012, 2017 and 2022.",
            "WCEP editorial selection and the France-candidate filter can change over time and omit real events.",
            "The 2017 development window is not a pristine holdout; this remains exploratory source-process validation.",
        ],
        "inputDataset": str(dataset_path.relative_to(events)),
        "codeSHA256": sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    output = completion / "wcep-only-option1-comparison.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    print(json.dumps({
        "status": report["status"],
        "summaryCounts": {key: value["summaryRecordCount"] for key, value in dataset["windows"].items()},
        "heldOutCampaigns": [r["heldOutCampaign"] for r in comparisons],
        "CRPS": {r["heldOutCampaign"]: {m: round(v["crps"], 4) for m,v in r["scores"].items()} for r in comparisons},
    }, indent=2))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    build(args.events)


if __name__ == "__main__":
    main()
