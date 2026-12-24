"""Summarize non-election GDELT windows as source-level activity diagnostics."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
import gzip
import json
from pathlib import Path
import random
from statistics import mean, pvariance

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
IDS = ("france-non-election-2018-20w", "france-non-election-2023-20w")


def summarize(dataset_id: str) -> dict:
    manifest_path = EVENTS / f"gdelt-events-{dataset_id}.manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    start = date.fromisoformat(manifest["window"]["start"])
    end = date.fromisoformat(manifest["window"]["end"])
    daily = Counter()
    roots, quads, match_basis = Counter(), Counter(), Counter()
    records = 0
    with gzip.open(EVENTS / manifest["output"]["file"], "rt", encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            day = row["eventDate"]
            daily[day] += 1
            roots[row.get("eventRootCode") or "unknown"] += 1
            quads[row.get("quadClass") or "unknown"] += 1
            match_basis[row.get("matchBasis") or "unknown"] += 1
            records += 1
    all_days = [start + timedelta(days=offset) for offset in range((end - start).days + 1)]
    missing_days = {value[:10].replace("-", "") for value in manifest.get("missingArchiveDays", [])}
    known_counts = [daily[day.isoformat()] for day in all_days
                    if day.strftime("%Y%m%d") not in missing_days]
    # One deterministic draw stream from the Gamma posterior for the filtered
    # GDELT record rate. This is a source-record rate, not an ontology fit.
    rng = random.Random(20261209 + records)
    rate_draws = sorted(rng.gammavariate(records + 0.5, 1 / 20) for _ in range(100_000))
    return {
        "datasetId": dataset_id,
        "status": "source-level_machine-coded_event_record_diagnostic_not_custom_ontology_fit",
        "window": manifest["window"],
        "recordCount": records,
        "archiveCoverage": {
            "complete": manifest.get("archiveCoverageComplete", True),
            "present": manifest.get("archiveFilesPresent", manifest.get("archiveFiles")),
            "expected": manifest.get("archiveFilesExpected", manifest.get("archiveFiles")),
            "missingDays": manifest.get("missingArchiveDays", []),
        },
        "dailyRecordCount": {
            "daysWithKnownArchiveCoverage": len(known_counts),
            "observedDaysWithAtLeastOneRecord": sum(value > 0 for value in known_counts),
            "filteredDatabaseZeroRecordDaysAmongKnownCoverage": sum(value == 0 for value in known_counts),
            "unknownDaysBecauseArchiveMissing": len(all_days) - len(known_counts),
            "meanPerKnownDay": mean(known_counts),
            "variancePerKnownDay": pvariance(known_counts),
            "varianceMeanRatio": pvariance(known_counts) / mean(known_counts) if mean(known_counts) else None,
            "maxPerKnownDay": max(known_counts),
        },
        "poissonPosteriorForGdeltRowsPerWeek": {
            "mean": (records + 0.5) / 20,
            "interval90Pct": [rate_draws[4_999], rate_draws[94_999]],
            "prior": "Gamma(shape=0.5, rate=0); 20-week exposure",
        },
        "eventRootCodeCounts": dict(sorted(roots.items())),
        "quadClassCounts": dict(sorted(quads.items())),
        "matchBasisCounts": dict(sorted(match_basis.items())),
        "limitations": manifest["limitations"],
    }


def summarize_wcep() -> list[dict]:
    base = EVENTS / "benchmark/non-election-wcep"
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (base / "france-candidates.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    results = []
    for window in manifest["campaigns"]:
        start, end = date.fromisoformat(window["start"]), date.fromisoformat(window["end"])
        subset = [row for row in rows if window["id"] in row.get("campaignIds", [])]
        daily = Counter(row["date"] for row in subset)
        counts = [daily[(start + timedelta(days=n)).isoformat()]
                  for n in range((end - start).days + 1)]
        count = len(subset)
        rng = random.Random(20261209 + count)
        rate_draws = sorted(rng.gammavariate(count + 0.5, 1 / 20) for _ in range(100_000))
        results.append({
            "windowId": window["id"],
            "start": window["start"], "end": window["end"], "weeks": 20,
            "wcepFranceSummaryRows": count,
            "distinctLinkedNewsUrls": len({url for row in subset for url in row.get("sourceUrls", [])}),
            "dailySummaryCounts": {
                "daysWithAtLeastOneFranceSummary": sum(n > 0 for n in counts),
                "daysWithoutFranceSummary": sum(n == 0 for n in counts),
                "meanRowsPerDay": mean(counts), "varianceRowsPerDay": pvariance(counts),
                "varianceMeanRatio": pvariance(counts) / mean(counts) if mean(counts) else None,
                "maxRowsPerDay": max(counts),
            },
            "gammaPosteriorSummaryRowsPerWeek": {
                "mean": (count + 0.5) / 20,
                "interval90Pct": [rate_draws[4_999], rate_draws[94_999]],
                "prior": "Gamma(shape=0.5, rate=0); 20-week exposure",
            },
            "status": "editorially_selected_wcep_summary_rate_not_confirmed_custom_event_rate",
        })
    return results


def build() -> dict:
    results = [summarize(dataset_id) for dataset_id in IDS]
    wcep = summarize_wcep()
    wcep_rates = [row["gammaPosteriorSummaryRowsPerWeek"]["mean"] for row in wcep]
    gdelt_rates = [row["poissonPosteriorForGdeltRowsPerWeek"]["mean"] for row in results]
    report = {
        "schemaVersion": 1,
        "datasetId": "france-non-election-gdelt-window-summary-v1",
        "note": "CAMEO event-root frequencies are not the project's context event-type distribution.",
        "windows": results,
        "wcepSummaryWindows": wcep,
        "crossWindowWcepSummaryRateSpread": {
            "posteriorMeansPerWeek": wcep_rates,
            "meanAcrossWindows": mean(wcep_rates),
            "sampleSdAcrossWindows": (pvariance(wcep_rates) * len(wcep_rates) / (len(wcep_rates) - 1)) ** 0.5
                                      if len(wcep_rates) > 1 else None,
            "interpretation": "Descriptive spread in WCEP-selected France summary arrivals; not true custom-ontology event-rate variation.",
        },
        "crossWindowSourceRateSpread": {
            "posteriorMeansPerWeek": gdelt_rates,
            "meanAcrossWindows": mean(gdelt_rates),
            "sampleSdAcrossWindows": (pvariance(gdelt_rates) * len(gdelt_rates) / (len(gdelt_rates) - 1)) ** 0.5
                                      if len(gdelt_rates) > 1 else None,
            "interpretation": "Descriptive GDELT France-filtered row-rate spread only; not a calibrated simulator parameter distribution.",
        },
    }
    target = EVENTS / "benchmark/france-non-election-gdelt-window-summary.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    report = build()
    print(json.dumps({row["datasetId"]: {
        "recordCount": row["recordCount"],
        "rateMeanPerWeek": row["poissonPosteriorForGdeltRowsPerWeek"]["mean"],
        "zeroRecordDays": row["dailyRecordCount"]["filteredDatabaseZeroRecordDaysAmongKnownCoverage"],
        "varianceMeanRatio": row["dailyRecordCount"]["varianceMeanRatio"],
    } for row in report["windows"]}, indent=2))
