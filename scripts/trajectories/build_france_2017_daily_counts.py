"""Build descriptive daily and weekly lower-bound counts for France 2017.

This compiles accepted annotations under an explicit counting policy. It does
not infer zero-event days or create complete historical observation totals.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
import csv
import hashlib
import json
from pathlib import Path

from scripts.trajectories.historical_selection import select_occurrences

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/trajectories/historical/events"
BENCH = OUT / "benchmark"
ANN = OUT / "annotations"
POLICY_PATH = BENCH / "counting-policy-france-2017-20-week.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def safe_type(event_type: str) -> str:
    return event_type.replace(":", "_").replace("-", "_")


def main(*, events=None, benchmark=None) -> None:
    events = events or OUT
    benchmark = benchmark or BENCH
    policy_path = events / "benchmark/counting-policy-france-2017-20-week.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    start = date.fromisoformat(policy["window"]["start"])
    end = date.fromisoformat(policy["window"]["end"])
    campaign_id = policy["window"]["campaignId"]
    occurrences = select_occurrences(events, campaign_id, start, end)
    triage = read_jsonl(events / "benchmark/wcep-2017-20-week-canonical-crosswalk.jsonl")
    clusters = read_jsonl(events / "gdelt-candidate-actor-clusters-2017-window.jsonl")
    count_types: set[str] = set()
    occurrence_by_day: dict[str, list[dict]] = defaultdict(list)
    for row in occurrences:
        event_type = row["mapping"]["eventType"]
        generation_mode = row["mapping"]["generationMode"]
        bucket = "campaign" if generation_mode == "campaign_dependent" else (
            "context" if event_type.startswith("context:") else "planned_sequence"
        )
        count_types.add(f"{bucket}__{safe_type(event_type)}")
        occurrence_by_day[row["occurred"]["startDate"]].append(row)

    listing_rows = Counter(row["listingDate"] for row in triage)
    linked_listing_rows = Counter(row["listingDate"] for row in triage if row["canonicalOccurrenceIds"])
    cluster_rows = Counter(row["eventDate"] for row in clusters)
    dates = [start + timedelta(days=index) for index in range((end - start).days + 1)]

    daily_path = benchmark / "france-2017-20-week-daily-canonical-counts.csv"
    type_columns = sorted(count_types)
    base_columns = [
        "date", "week_index", "week_start", "phase",
        "campaign_dependent_lower_bound", "context_lower_bound", "planned_sequence_other_lower_bound",
        "canonical_total_lower_bound", "complete_observed_total",
        "wcep_france_summary_rows_listed", "wcep_rows_linked_to_canonical_occurrence",
        "gdelt_actor_cluster_candidates", "multi_day_occurrences_assigned_to_start_day",
        "coverage_status", "rate_fit_eligible", "crps_eligible",
    ]
    with daily_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=base_columns + type_columns)
        writer.writeheader()
        for day in dates:
            stamp = day.isoformat()
            rows = occurrence_by_day.get(stamp, [])
            totals = Counter()
            type_counts = Counter()
            intervals = 0
            for row in rows:
                event_type = row["mapping"]["eventType"]
                mode = row["mapping"]["generationMode"]
                bucket = "campaign" if mode == "campaign_dependent" else (
                    "context" if event_type.startswith("context:") else "planned_sequence"
                )
                totals[bucket] += 1
                type_counts[f"{bucket}__{safe_type(event_type)}"] += 1
                intervals += row["occurred"]["precision"] == "day_interval"
            week_index = (day - start).days // 7
            week_start = start + timedelta(days=7 * week_index)
            phase = "nomination" if stamp < "2017-02-01" else "first_round"
            record = {
                "date": stamp, "week_index": week_index, "week_start": week_start.isoformat(), "phase": phase,
                "campaign_dependent_lower_bound": totals["campaign"],
                "context_lower_bound": totals["context"],
                "planned_sequence_other_lower_bound": totals["planned_sequence"],
                "canonical_total_lower_bound": len(rows),
                "complete_observed_total": "",
                "wcep_france_summary_rows_listed": listing_rows[stamp],
                "wcep_rows_linked_to_canonical_occurrence": linked_listing_rows[stamp],
                "gdelt_actor_cluster_candidates": cluster_rows[stamp],
                "multi_day_occurrences_assigned_to_start_day": intervals,
                "coverage_status": "curated_lower_bound_incomplete_not_a_verified_zero",
                "rate_fit_eligible": "false", "crps_eligible": "false",
            }
            record.update({column: type_counts[column] for column in type_columns})
            writer.writerow(record)

    weekly_path = benchmark / "france-2017-20-week-weekly-canonical-counts.csv"
    weekly_rows = []
    for week_index in range(20):
        week_start = start + timedelta(days=7 * week_index)
        week_end = min(week_start + timedelta(days=6), end)
        week_occurrences = [row for row in occurrences if week_start.isoformat() <= row["occurred"]["startDate"] <= week_end.isoformat()]
        modes = Counter()
        type_counts = Counter()
        for row in week_occurrences:
            event_type = row["mapping"]["eventType"]
            mode = row["mapping"]["generationMode"]
            bucket = "campaign" if mode == "campaign_dependent" else (
                "context" if event_type.startswith("context:") else "planned_sequence"
            )
            modes[bucket] += 1
            type_counts[f"{bucket}__{safe_type(event_type)}"] += 1
        week_record = {
            "week_index": week_index, "week_start": week_start.isoformat(), "week_end": week_end.isoformat(),
            "day_count": (week_end - week_start).days + 1,
            "campaign_dependent_lower_bound": modes["campaign"], "context_lower_bound": modes["context"],
            "planned_sequence_other_lower_bound": modes["planned_sequence"],
            "canonical_total_lower_bound": len(week_occurrences), "complete_observed_total": "",
            "coverage_status": "curated_lower_bound_incomplete_not_a_verified_zero",
            "rate_fit_eligible": "false", "crps_eligible": "false",
        }
        week_record.update({column: type_counts[column] for column in type_columns})
        weekly_rows.append(week_record)
    with weekly_path.open("w", encoding="utf-8", newline="") as handle:
        columns = ["week_index", "week_start", "week_end", "day_count", "campaign_dependent_lower_bound",
                   "context_lower_bound", "planned_sequence_other_lower_bound", "canonical_total_lower_bound",
                   "complete_observed_total", "coverage_status", "rate_fit_eligible", "crps_eligible"] + type_columns
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(weekly_rows)

    type_totals = Counter(row["mapping"]["eventType"] for row in occurrences)
    mode_totals = Counter(row["mapping"]["generationMode"] for row in occurrences)
    manifest = {
        "schemaVersion": 1,
        "datasetId": "fr-presidential-2017-20w-dated-canonical-counts",
        "status": "descriptive_lower_bound_not_complete_observed_counts",
        "policyId": policy["policyId"],
        "policyFile": policy_path.name,
        "window": {"start": start.isoformat(), "end": end.isoformat(), "inclusiveDays": len(dates), "weeks": 20, "timezone": "Europe/Paris"},
        "canonicalOccurrenceCount": len(occurrences),
        "selectedOccurrenceIds": [r["occurrenceId"] for r in occurrences],
        "intervalAssignments": [{"occurrenceId": r["occurrenceId"],
            "startWeek": (date.fromisoformat(r["occurred"]["startDate"]) - start).days // 7,
            "endWeek": (date.fromisoformat(r["occurred"]["endDate"]) - start).days // 7,
            "assignedDate": r["occurred"]["startDate"],
            "interpretation": "Start-day counting convention; onset uncertainty versus duration not independently adjudicated"}
            for r in occurrences if r["occurred"]["startDate"] != r["occurred"]["endDate"]],
        "byGenerationMode": dict(mode_totals),
        "byEventType": dict(sorted(type_totals.items())),
        "datesWithOneOrMoreCanonicalOccurrences": sum(bool(occurrence_by_day.get(day.isoformat())) for day in dates),
        "datesWithNoAcceptedCanonicalAnnotation": sum(not occurrence_by_day.get(day.isoformat()) for day in dates),
        "wcepSummaryRows": len(triage),
        "wcepRowsLinkedToCanonicalOccurrences": sum(bool(row["canonicalOccurrenceIds"]) for row in triage),
        "wcepContextCandidatesRemaining": sum(row["disposition"] == "unresolved_context_occurrence_candidate" for row in triage),
        "gdeltCandidateActorRows": 2155,
        "gdeltMetadataClusters": len(clusters),
        "gdeltClustersAddedToCanonicalCounts": 0,
        "completeObservedTotalsPresent": 0,
        "rateFitEligible": False,
        "crpsEligible": False,
        "files": {
            daily_path.name: {"sha256": sha256(daily_path), "bytes": daily_path.stat().st_size},
            weekly_path.name: {"sha256": sha256(weekly_path), "bytes": weekly_path.stat().st_size},
        },
        "limitations": [
            "Counts include only source-checked, currently accepted canonical annotations; they are lower bounds, not a census.",
            "Blank complete_observed_total and false eligibility flags prevent curated counts from being mistaken for observed totals or a CRPS target.",
            "Zero lower bound means no currently accepted annotation on that date, not that no event occurred.",
            "WCEP listing rows and GDELT actor clusters are discovery diagnostics, not additive event counts.",
            "Independent annotation review is still pending for every occurrence.",
        ],
    }
    manifest_path = benchmark / "france-2017-20-week-daily-canonical-counts.manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"dailyFile": daily_path.name, "weeklyFile": weekly_path.name,
                      "canonicalOccurrenceCount": len(occurrences), "byGenerationMode": dict(mode_totals),
                      "datesWithEvents": manifest["datesWithOneOrMoreCanonicalOccurrences"],
                      "completeObservedTotalsPresent": manifest["completeObservedTotalsPresent"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
