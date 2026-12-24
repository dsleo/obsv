"""Gate and evaluate the owner-accepted WCEP listing target, not event incidence."""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.historical_benchmark import check_bundle
from scripts.trajectories.historical_events import DEFAULT_OUT
from scripts.trajectories.wcep_option1_comparison import build_series, _scores
from scripts.trajectories.historical_source_acquisition import read_lines


def window_gate(window, manifest_row, source_rows, reconciled_rows):
    start, end = date.fromisoformat(window["start"]), date.fromisoformat(window["end"])
    raw_missing = manifest_row.get("missingContainerDays")
    manifest_valid = (manifest_row.get("id") == window["id"] and isinstance(raw_missing, list)
                      and isinstance(manifest_row.get("start"), str) and isinstance(manifest_row.get("end"), str)
                      and manifest_row["start"] <= window["start"] and manifest_row["end"] >= window["end"])
    missing = [day for day in (raw_missing if isinstance(raw_missing, list) else []) if start <= date.fromisoformat(day) <= end]
    source_matches = [(row["sourceRecordId"], row["date"]) for row in source_rows
                      if window["id"] in row.get("campaignIds", []) and start.isoformat() <= row.get("date", "") <= end.isoformat()]
    expected = set(source_matches)
    actual_rows = [row for row in reconciled_rows if row.get("campaignId") == window["id"]]
    actual = {(row["sourceRecordId"], row["date"]) for row in actual_rows}
    blockers = []
    if (end - start).days != 139 or not manifest_valid or missing:
        blockers.append("daily_listing_containers_incomplete")
    if len(expected) != len(source_matches) or len(actual) != len(actual_rows) or actual != expected:
        blockers.append("reconciliation_does_not_match_source_selection")
    return {"campaignId": window["id"], "status": "ready" if not blockers else "blocked",
            "missingContainerDays": missing, "sourceListingCount": len(expected), "blockers": blockers}


def build(events=DEFAULT_OUT):
    events = Path(events)
    check_bundle(events)
    campaigns, dataset = build_series(events)
    manifest = json.loads((events / "manifest.json").read_text(encoding="utf-8"))
    manifests = {row["id"]: row for row in manifest["campaigns"]}
    source = read_lines(events / "france-candidates.jsonl")
    reconciled = read_lines(events / "benchmark/france-presidential-wcep-reconciliation.jsonl")
    gates = [window_gate(row, manifests[row["id"]], source, reconciled) for row in campaigns]
    eligible = [row for row, gate in zip(campaigns, gates) if gate["status"] == "ready"]
    results = _scores(eligible) if len(eligible) >= 2 else []
    return {"schemaVersion": 1,
            "status": "listing_target_evaluated" if results else "blocked_insufficient_complete_listing_windows",
            "target": dataset["target"], "incidenceReady": False, "asOfForecastValidated": False,
            "claimBoundary": "Scores describe selected WCEP listing counts, not real-world event incidence. Campaign windows were previously inspected; this is retrospective and not a pristine holdout.",
            "ownerAcceptance": "Existing source and exposure systems accepted; no new independent review of them is required.",
            "zeroInterpretation": "No selected listing in the archived extraction; not a verified event-free week.",
            "windowGates": gates, "comparisons": results,
            "inputSha256": {str(path.relative_to(events)): sha256(path.read_bytes()).hexdigest() for path in
                            (events / "manifest.json", events / "france-candidates.jsonl",
                             events / "benchmark/france-presidential-wcep-reconciliation.jsonl")},
            "methodSha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in
                             (Path(__file__), Path(__file__).with_name("wcep_option1_comparison.py"),
                              Path(__file__).with_name("sparse_count_model.py"))}}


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
    if not report["comparisons"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
