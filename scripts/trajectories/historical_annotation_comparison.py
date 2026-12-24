"""Compare earlier-campaign annotation counts with a later campaign's annotations.

This diagnostic integrates existing owner-accepted annotation inputs without
asserting complete news coverage or calling inspected campaigns pristine holdouts.
"""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.historical_events import DEFAULT_OUT
from scripts.trajectories.historical_multiwindow_comparison import canonical_weekly, compare_qualified_campaigns
from scripts.trajectories.historical_selection import select_occurrences
from scripts.trajectories.historical_window_completion import windows


def build(events=DEFAULT_OUT):
    events = Path(events)
    campaigns, excluded = [], []
    for window in windows(events):
        if window["regime"] != "election":
            continue
        start, end = date.fromisoformat(window["start"]), date.fromisoformat(window["end"])
        rows = select_occurrences(events, window["id"], start, end, mode="development")
        if not rows:
            excluded.append({"campaignId": window["id"], "reason": "no_supported_development_annotations"})
            continue
        streams = canonical_weekly(rows, start)
        campaigns.append({**window, "streams": streams, "annotationCount": len(rows),
                          "streamAnnotationCounts": {key: sum(values) for key, values in streams.items()},
                          "excludedFollowupCount": len(rows) - sum(sum(values) for values in streams.values()),
                          "occurrenceIds": [row["occurrenceId"] for row in rows]})
    comparisons = compare_qualified_campaigns(campaigns)
    exposure_path = events / "completion/agent-tuning-2026-12-16/actor-state-exposure-proposals.json"
    exposure = json.loads(exposure_path.read_text(encoding="utf-8"))
    if exposure.get("schemaVersion") != 1 or not isinstance(exposure.get("actorKeys"), list):
        raise ValueError("unsupported actor exposure proposal artifact")
    exposure_rows = exposure["actorKeys"]
    identities = [(row["campaignId"], row["actorId"]) for row in exposure_rows]
    if len(identities) != len(set(identities)):
        raise ValueError("duplicate actor/campaign exposure proposal")
    actor_coverage = {}
    for campaign in campaigns:
        rows = [row for row in exposure_rows if row["campaignId"] == campaign["id"]]
        actor_coverage[campaign["id"]] = {
            "actorRows": len(rows),
            "knownStatusPersonDays": sum(row["statusIntervalCoverageDays"] for row in rows),
            "unknownStatusPersonDays": sum(row["unknownStatusDays"] for row in rows),
            "fullCampaignExposureIsNotInferred": True,
        }
    source_paths = [events / "annotations/occurrences.json", events / "annotations/actors.json",
                    events / "campaigns.json", events / "benchmark/france-non-election-windows.json", exposure_path]
    return {"schemaVersion": 1,
            "status": "exploratory_cross_campaign_annotation_comparison" if comparisons else "blocked_insufficient_annotated_campaigns",
            "historicallyValidated": False, "asOfForecastValidated": False,
            "claimBoundary": "Predicts selected collected annotations, not complete event incidence. Campaigns were previously inspected; this is not a pristine holdout.",
            "zeroInterpretation": "Zero means no selected annotation, not a verified event-free week.",
            "observationPolicy": "Owner accepts existing coverage and exposure systems; incomplete annotations are retained as a distinct descriptive series, not complete counts.",
            "campaigns": [{key: value for key, value in campaign.items() if key != "streams"} for campaign in campaigns],
            "actorStatusCoverage": actor_coverage,
            "excludedCampaigns": excluded, "crossCampaignComparisons": comparisons,
            "protocol": {"split": "Fit each model on earlier annotated campaigns only; use past weeks of the test campaign for lagged features.",
                         "target": "weekly selected annotation counts, separated into campaign-dependent and planned-arrival streams",
                         "independence": "Both campaigns have been inspected; scores describe implementation behavior and do not support prospective model selection.",
                         "unavailableData": "Missing source coverage and actor exposure are not imputed or used to claim event incidence."},
            "inputSha256": {str(path.relative_to(events)): sha256(path.read_bytes()).hexdigest() for path in source_paths},
            "implementationSha256": {path.name: sha256(path.read_bytes()).hexdigest() for path in
                                     (Path(__file__), Path(__file__).with_name("historical_multiwindow_comparison.py"),
                                      Path(__file__).with_name("historical_selection.py"), Path(__file__).with_name("sparse_count_model.py"))}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build(args.events)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(f"{report['status']}: {args.output}")


if __name__ == "__main__":
    main()
