"""Prepare a blind day-level coding sheet for independent France 2017 review."""
from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "data/trajectories/historical/events/benchmark/counting-policy-france-2017-20-week.json"
OUT = ROOT / "data/trajectories/historical/events/benchmark/independent-review"
START, END = date(2016, 12, 4), date(2017, 4, 22)
FIELDS = [
    "date", "week_index", "phase", "policy_id", "coder_id",
    "gdelt_daily_archive_acquired", "wcep_daily_container_parsed",
    "source_panel_archive_coverage_verified",
    "sources_checked", "search_log_or_archive_receipts",
    "candidate_occurrences", "qualifying_event_count", "reviewed_zero",
    "source_search_complete", "second_coder_id", "second_qualifying_event_count",
    "second_reviewed_zero", "agreement_status", "adjudication_notes",
]


def build() -> Path:
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    gdelt_manifest = json.loads((ROOT / "data/trajectories/historical/events/gdelt-events-fr-presidential-2017-window.manifest.json").read_text(encoding="utf-8"))
    wcep_manifest = json.loads((ROOT / "data/trajectories/historical/events/manifest.json").read_text(encoding="utf-8"))
    gdelt_dates = {row["file"][:8] for row in gdelt_manifest["archiveReceipts"]}
    wcep_campaign = next(row for row in wcep_manifest["campaigns"] if row["id"] == "fr-presidential-2017")
    wcep_missing = set(wcep_campaign["missingContainerDays"])
    path = OUT / "france-2017-day-review-sheet.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        day = START
        while day <= END:
            week = (day - START).days // 7
            phase = "nomination" if day < date(2017, 2, 1) else "first_round"
            writer.writerow({
                "date": day.isoformat(),
                "week_index": week,
                "phase": phase,
                "policy_id": policy["policyId"],
                "coder_id": "",
                "gdelt_daily_archive_acquired": str(day.strftime("%Y%m%d") in gdelt_dates).lower(),
                "wcep_daily_container_parsed": str(day.isoformat() not in wcep_missing).lower(),
                "source_panel_archive_coverage_verified": "false",
                "sources_checked": "",
                "search_log_or_archive_receipts": "",
                "candidate_occurrences": "",
                "qualifying_event_count": "",
                "reviewed_zero": "",
                "source_search_complete": "false",
                "second_coder_id": "",
                "second_qualifying_event_count": "",
                "second_reviewed_zero": "",
                "agreement_status": "pending",
                "adjudication_notes": "",
            })
            day += timedelta(days=1)
    return path


if __name__ == "__main__":
    print(build().relative_to(ROOT))

