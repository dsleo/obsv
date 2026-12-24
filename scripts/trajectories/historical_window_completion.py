"""Prepare six historical review windows and gate cross-campaign evaluation.

Discovery receipts and source-checked facts never turn an uncovered day into a
complete zero. Independent acceptance must enter through the existing canonical
review contract and a separately completed daily observation panel.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date, timedelta
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from scripts.trajectories.historical_events import DEFAULT_OUT, parse_month
from scripts.trajectories.historical_source_acquisition import read_lines
from scripts.trajectories.historical_selection import select_occurrences

FRENCH_MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
ENGLISH_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
FR_DATE = re.compile(r"\b([0-3]?\d)(?:er)?\s+(" + "|".join(FRENCH_MONTHS) + r")(?:\s+(\d{4}))?\b", re.I)
EN_DATE = re.compile(r"\b(" + "|".join(ENGLISH_MONTHS) + r")\s+([0-3]?\d)(?:,?\s+(\d{4}))?\b", re.I)
EN_DAY_DATE = re.compile(r"\b([0-3]?\d)\s+(" + "|".join(ENGLISH_MONTHS) + r")(?:\s+(\d{4}))?\b", re.I)


def windows(events=DEFAULT_OUT):
    result = []
    for row in json.loads((events / "campaigns.json").read_text())["campaigns"]:
        if row["id"] in {f"fr-presidential-{year}" for year in (2007, 2012, 2017, 2022)}:
            end = date.fromisoformat(row["firstRound"]) - timedelta(days=1)
            result.append({"id": row["id"], "regime": "election", "start": (end - timedelta(days=139)).isoformat(), "end": end.isoformat()})
    for row in json.loads((events / "benchmark/france-non-election-windows.json").read_text())["campaigns"]:
        result.append({**row, "regime": "non_election"})
    return result


def possible_dates(text, window, *, annual_page=False):
    """Discovery anchors only: inferred years are explicitly not verified onsets."""
    end = date.fromisoformat(window["end"])
    start = date.fromisoformat(window["start"])
    found = []
    tokens = [(m.group(0), int(m[1]), FRENCH_MONTHS.index(m[2].lower()) + 1, m[3]) for m in FR_DATE.finditer(text)]
    tokens += [(m.group(0), int(m[2]), [s.lower() for s in ENGLISH_MONTHS].index(m[1].lower()) + 1, m[3]) for m in EN_DATE.finditer(text)]
    tokens += [(m.group(0), int(m[1]), [s.lower() for s in ENGLISH_MONTHS].index(m[2].lower()) + 1, m[3]) for m in EN_DAY_DATE.finditer(text)]
    for raw, day, month, year in tokens:
        years = [int(year)] if year else ([end.year] if annual_page else sorted({start.year, end.year}))
        for candidate_year in years:
            try:
                candidate = date(candidate_year, month, day)
            except ValueError:
                continue
            if start <= candidate <= end:
                found.append({"mention": raw, "possibleDate": candidate.isoformat(),
                    "basis": "explicit_date_mention_not_onset_verified" if year else "inferred_document_or_window_year_requires_review"})
    return found


def discover_secondary(events, definitions):
    path = events / "completion/secondary-sources/evidence-passages.jsonl.gz"
    if not path.exists():
        return []
    by_id = {w["id"]: w for w in definitions}
    candidates = []
    with gzip.open(path, "rt") as stream:
        for line in stream:
            row = json.loads(line)
            for window_id in row["campaignIds"]:
                if window_id not in by_id:
                    continue
                anchors = possible_dates(row["text"], by_id[window_id], annual_page="-year-" in row["sourceDocumentId"])
                if anchors:
                    candidates.append({"windowId": window_id, "sourceRecordId": row["passageId"],
                        "sourceDocumentId": row["sourceDocumentId"], "pageUrl": row["pageUrl"],
                        "pageRevisionId": row["pageRevisionId"], "section": row["section"],
                        "text": row["text"], "sourceUrls": row["citedPublisherUrls"],
                        "dateDiscoveryAnchors": anchors, "status": "discovery_passage_not_atomic_occurrence",
                        "reviewStatus": "unreviewed", "independentStatus": "pending", "rateFitEligible": False,
                        "license": row["license"], "dateWarning": "Mentions may describe historical comparisons, schedules or several events; never aggregate these anchors as event counts"})
    return sorted(candidates, key=lambda r: (r["windowId"], r["sourceRecordId"]))


def archive_days(events):
    """Reparse hash-matched cached WCEP pages; container coverage only."""
    indexed = defaultdict(list)
    for base in (events, events / "benchmark/non-election-wcep"):
        manifest = json.loads((base / "manifest.json").read_text())
        for receipt in manifest["sources"]:
            path = base / receipt["file"]
            if not path.exists() or sha256(path.read_bytes()).hexdigest() != receipt["sha256"]:
                raise ValueError(f"Missing or altered discovery archive: {path}")
            _, days = parse_month(json.loads(path.read_text()))
            proof = {"kind": "wcep_discovery_container_not_complete_news_coverage",
                     "rawFile": str(path.relative_to(events)), "sha256": receipt["sha256"],
                     "pageRevisionId": receipt["pageRevisionId"], "requestUrl": receipt["requestUrl"]}
            for stamp in days:
                indexed[stamp].append(proof)
    return indexed


def wcep_queue(events):
    rows = read_lines(events / "benchmark/france-presidential-wcep-reconciliation.jsonl")
    rows += [{**r, "campaignId": r["windowId"]} for r in read_lines(events / "benchmark/non-election-wcep/provisional-ontology-triage.jsonl")]
    supplemental = json.loads((events / "benchmark/france-presidential-wcep-reconciliation.json").read_text())["supplementalGlobalContextExactLink"]
    with gzip.open(events / "global-context.jsonl.gz", "rt") as stream:
        extra = next(json.loads(line) for line in stream if json.loads(line)["sourceRecordId"] == supplemental["sourceRecordId"])
    rows.append({**extra, "campaignId": "fr-presidential-2022",
                 "canonicalOccurrenceIds": supplemental["canonicalOccurrenceIds"],
                 "disposition": "linked_to_existing_canonical_occurrence"})
    keys = [(r["campaignId"], r["sourceRecordId"]) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate window/source discovery record")
    return rows


def write_lines(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows))


def validated_window_rows(events, window, panel):
    """Retain count-review gates and require source-frame search completion."""
    start, end = date.fromisoformat(window["start"]), date.fromisoformat(window["end"])
    rows = select_occurrences(events, window["id"], start, end, mode="validated_counts", panel=panel)
    policy_id = json.loads((events / "benchmark/counting-policy-presidential-20-week-v2.json").read_text())["policyId"]
    domains = {r["domain"] for r in json.loads((events / "source-panel.json").read_text())["sources"]}
    for day in panel:
        if day["campaignId"] == window["id"] and start.isoformat() <= day["date"] <= end.isoformat():
            if (day.get("policyId") != policy_id or day.get("sourceFrameVerified") is not True
                or day.get("searchStoppingRuleSatisfied") is not True
                or set(day.get("sourcesChecked", [])) != domains
                or day.get("unverifiedSourceDomains", domains)):
                raise ValueError(f"Declared source frame/search stopping rule not verified: {day['date']}")
    return rows


def write_review_templates(out, definitions, containers, policy_id):
    directory = out / "independent-review"
    directory.mkdir(exist_ok=True)
    fields = ["campaignId", "date", "weekIndex", "policyId", "wcepContainerAcquired",
              "coderId", "sourcesChecked", "sourceReceipts", "sourceFrameVerified",
              "searchStoppingRuleSatisfied", "completeObservedTotal", "reviewedZero",
              "secondCoderId", "independentStatus", "adjudicationNotes"]
    for window in definitions:
        path = directory / (window["id"] + "-day-coding.csv")
        if path.exists():
            continue  # Never overwrite a reviewer working on an existing sheet.
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for index in range(140):
                stamp = (date.fromisoformat(window["start"]) + timedelta(days=index)).isoformat()
                writer.writerow({"campaignId": window["id"], "date": stamp, "weekIndex": index // 7,
                    "policyId": policy_id, "wcepContainerAcquired": str(bool(containers.get(stamp))).lower(),
                    "independentStatus": "pending"})


def build(events=DEFAULT_OUT):
    events = Path(events)
    out = events / "completion"
    out.mkdir(exist_ok=True)
    definitions = windows(events)
    panel_domains = [r["domain"] for r in json.loads((events / "source-panel.json").read_text())["sources"]]
    policy_path = events / "benchmark/counting-policy-presidential-20-week-v2.json"
    policy = json.loads(policy_path.read_text())
    protocol = events / "benchmark/observation-protocol-v2.json"
    # This snapshot documents the existing standard; it does not certify that
    # the proposed historical outlet aliases or their archives are available.
    frozen = {"schemaVersion": 1, "frozenOn": "2026-12-10", "status": "existing_policy_snapshot_coverage_not_certified",
        "policyId": policy["policyId"], "countingPolicySHA256": sha256(policy_path.read_bytes()).hexdigest(),
        "observationProtocolSHA256": sha256(protocol.read_bytes()).hexdigest(),
        "sourcePanelSHA256": sha256((events / "source-panel.json").read_bytes()).hexdigest(),
        "domains": panel_domains, "windows": definitions,
        "historicalDomainAliases": "Unresolved; an absent modern outlet/domain is not a verified historical zero",
        "independentReviewRequirement": "Retained, with actual distinct reviewers; same-model reinspection is not independent acceptance",
        "option2": "deferred"}
    (out / "policy-snapshot.json").write_text(json.dumps(frozen, indent=2) + "\n")
    secondary = discover_secondary(events, definitions)
    write_lines(out / "secondary-discovery-candidates.jsonl", secondary)
    additional = defaultdict(set)
    for row in secondary:
        for url in row["sourceUrls"]:
            if not url.startswith(("http://", "https://")) or "portal.issn.org" in url:
                continue
            additional[url].add(row["sourceRecordId"])
    write_lines(out / "additional-source-targets.jsonl", [{"url": url, "sourceRecordIds": sorted(ids)} for url, ids in sorted(additional.items())])
    access_path = out / "source-acquisition-receipts.jsonl"
    access = read_lines(access_path) if access_path.exists() else []
    access_by_source = defaultdict(list)
    for receipt in access:
        for sid in receipt["sourceRecordIds"]:
            access_by_source[sid].append(receipt)
    inspections_path = out / "first-pass-source-reviews.jsonl"
    inspections = read_lines(inspections_path) if inspections_path.exists() else []
    inspection_index = {row["sourceRecordId"]: row for row in inspections}
    if len(inspection_index) != len(inspections):
        raise ValueError("Duplicate first-pass source review")
    receipts_index = {row["receiptId"]: row for row in access}
    for review in inspections:
        for rid in review["receiptIds"]:
            receipt = receipts_index[rid]
            raw_path = events / receipt["rawFile"]
            if sha256(raw_path.read_bytes()).hexdigest() != receipt["bodySHA256"]:
                raise ValueError("Inspected publisher content hash changed")
    corrections_path = out / "first-pass-scope-corrections.jsonl"
    corrections = read_lines(corrections_path) if corrections_path.exists() else []
    correction_index = {row["sourceRecordId"]: row for row in corrections}
    if len(correction_index) != len(corrections):
        raise ValueError("Duplicate scope/date correction")
    queue = []
    for row in wcep_queue(events):
        checked = inspection_index.get(row["sourceRecordId"])
        queue.append({**row, "firstPassSourceReview": checked,
            "firstPassScopeCorrection": correction_index.get(row["sourceRecordId"]),
            "publisherAcquisitionReceipts": [{k: receipt.get(k) for k in ("receiptId", "requestedUrl", "accessStatus", "bodySHA256")}
                for receipt in access_by_source[row["sourceRecordId"]]],
            "independentStatus": "pending", "rateFitEligible": False,
            "warning": "Old summary triage is not accepted occurrence coding; see source-review corrections and unresolved dates"})
    write_lines(out / "source-review-queue.jsonl", queue)
    containers = archive_days(events)
    write_review_templates(out, definitions, containers, policy["policyId"])
    # Human-reviewed daily observations, if supplied, are a distinct input. The
    # builder never overwrites that file or fills its unknown counts with zeros.
    reviewed_path = out / "reviewed-daily-panel.jsonl"
    reviewed = read_lines(reviewed_path) if reviewed_path.exists() else []
    reviewed_index = {(r["campaignId"], r["date"]): r for r in reviewed}
    if len(reviewed_index) != len(reviewed):
        raise ValueError("Duplicate completed-review daily-panel key")
    panel, reports = [], []
    for window in definitions:
        start, end = date.fromisoformat(window["start"]), date.fromisoformat(window["end"])
        canonical = select_occurrences(events, window["id"], start, end, supported_only=False)
        subset = [row for row in queue if row["campaignId"] == window["id"]]
        for index in range(140):
            stamp = (start + timedelta(days=index)).isoformat()
            item = {"campaignId": window["id"], "date": stamp, "weekIndex": index // 7,
                "policyId": policy["policyId"], "panelComplete": False, "completeObservedTotal": None,
                "reviewedZero": None, "coderId": None, "secondCoderId": None, "independentStatus": "pending",
                "sourceReceipts": [], "discoveryReceipts": containers.get(stamp, []),
                "sourceFrameVerified": False, "searchStoppingRuleSatisfied": False, "sourcesChecked": [],
                "unverifiedSourceDomains": panel_domains,
                "canonicalAnnotationLowerBound": sum(r["occurred"]["startDate"] == stamp for r in canonical),
                "wcepSummaryRows": sum(r["date"] == stamp for r in subset)}
            if (window["id"], stamp) in reviewed_index:
                item.update(reviewed_index[(window["id"], stamp)])
            panel.append(item)
        try:
            validated_window_rows(events, window, reviewed)
            gate, reason = True, None
        except ValueError as error:
            gate, reason = False, str(error)
        reports.append({**window, "canonicalRows": len(canonical),
            "supportedCanonicalRows": sum(r["mapping"]["status"] == "supported" for r in canonical),
            "ontologyGapRows": sum(r["mapping"]["status"] == "ontology_gap" for r in canonical),
            "wcepSummaryRows": len(subset),
            "secondaryDiscoveryPassages": sum(r["windowId"] == window["id"] for r in secondary),
            "publisherBodiesInspected": sum(r["sourceRecordId"] in inspection_index for r in subset),
            "daysWithHashVerifiedWcepContainer": sum(bool(containers.get((start + timedelta(days=i)).isoformat())) for i in range(140)),
            "countReady": gate, "countGateFailure": reason,
            "independentlyCompleteDays": sum(r.get("panelComplete") is True and r.get("independentStatus") == "accepted" for r in reviewed if r["campaignId"] == window["id"]),
            "unverifiedSourceDomainDays": sum(len(r.get("unverifiedSourceDomains", panel_domains)) for r in panel if r["campaignId"] == window["id"]),
            "asOfReady": False, "availabilityBasis": "No missing first-known times inferred from listing or retrieval dates"})
    write_lines(out / "daily-observation-panel.jsonl", panel)
    summary = {"schemaVersion": 1, "status": "collection_expanded_validation_incomplete", "option2": "deferred",
        "windows": reports, "totalDays": len(panel), "sourceReviewQueueRows": len(queue),
        "sourceCheckedRows": len(inspections), "explicitScopeDateAtomicityCorrections": len(corrections),
        "secondaryDiscoveryPassages": len(secondary),
        "sourceAccessSummary": json.loads((out / "source-acquisition-summary.json").read_text()) if access else None,
        "completeValidatedWindows": sum(r["countReady"] for r in reports),
        "nextRequiredEvidence": ["Complete and reconciled searches of the declared historical source frame",
            "Independent count coding/adjudication with actual reviewer provenance",
            "Resolved occurrence identity, onset and ontology mappings", "As-of publication/availability evidence for forecast claims"],
        "claims": "Acquisition, source checks and review packets only; no source rows promoted to a complete incidence target"}
    (out / "window-readiness.json").write_text(json.dumps(summary, indent=2) + "\n")
    paths = [p for p in out.rglob("*") if p.is_file() and "raw" not in p.relative_to(out).parts and p.name != "completion-manifest.json"]
    (out / "completion-manifest.json").write_text(json.dumps({"schemaVersion": 1,
        "codeSHA256": {name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ("historical_window_completion.py", "historical_source_acquisition.py", "historical_enrichment.py", "historical_multiwindow_comparison.py", "wcep_option1_comparison.py", "reconcile_daily_observation_panel.py", "reconcile_blind_review_passes.py")},
        "inputs": {name: sha256((events / name).read_bytes()).hexdigest() for name in (
            "campaigns.json", "source-panel.json", "manifest.json", "global-context.jsonl.gz",
            "annotations/actors.json", "annotations/occurrences.json",
            "benchmark/france-non-election-windows.json", "benchmark/observation-protocol-v2.json",
            "benchmark/counting-policy-presidential-20-week-v2.json",
            "benchmark/france-presidential-wcep-reconciliation.json",
            "benchmark/france-presidential-wcep-reconciliation.jsonl",
            "benchmark/non-election-wcep/manifest.json", "benchmark/non-election-wcep/provisional-ontology-triage.jsonl")},
        "artifacts": {str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)},
        "rawCache": "Original publisher and Wikipedia acquisition bodies retained locally under ignored raw/ paths; hashes do not replace independent review"}, indent=2) + "\n")
    print(json.dumps({k: summary[k] for k in ("status", "totalDays", "sourceReviewQueueRows", "sourceCheckedRows", "secondaryDiscoveryPassages", "completeValidatedWindows", "option2")}, indent=2))
    return summary


def check(events=DEFAULT_OUT):
    events = Path(events)
    out = events / "completion"
    manifest = json.loads((out / "completion-manifest.json").read_text())
    for group, base in (("codeSHA256", Path(__file__).parent), ("inputs", events), ("artifacts", out)):
        for name, expected in manifest[group].items():
            if sha256((base / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f"Stale completion {group}: {name}")
    print(json.dumps({"status": "completion_artifact_hashes_current_not_data_validation",
                      "artifactsChecked": len(manifest["artifacts"]), "option2": "deferred"}, indent=2))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    check(args.events) if args.check else build(args.events)


if __name__ == "__main__":
    main()
