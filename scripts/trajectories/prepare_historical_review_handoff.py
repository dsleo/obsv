"""Prepare blank independent-review worklists from the existing frozen inputs.

This never creates accepted observations, marks zeros, or modifies annotations.
The handoff is an input inventory, not evidence that a source frame is complete.
"""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
INPUTS = ("source-panel.json", "campaigns.json", "evaluation-policy.json", "annotations/occurrences.json",
          "benchmark/counting-policy-presidential-20-week-v2.json", "benchmark/risk-register.jsonl",
          "completion/daily-observation-panel-reconciled.jsonl")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def prepare(events, destination):
    events, destination = Path(events), Path(destination)
    panel = [json.loads(line) for line in (events / INPUTS[-1]).read_text().splitlines() if line.strip()]
    keys = [(r["campaignId"], r["date"]) for r in panel]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate campaign/day in reconciled panel")
    sources = json.loads((events / "source-panel.json").read_text())["sources"]
    domains = [s["domain"] for s in sources]
    if not domains or len(set(domains)) != len(domains):
        raise ValueError("Source frame contains missing or duplicate domains")
    occurrences = json.loads((events / "annotations/occurrences.json").read_text())["occurrences"]
    risk = [json.loads(line) for line in (events / "benchmark/risk-register.jsonl").read_text().splitlines() if line.strip()]
    destination.mkdir(parents=True, exist_ok=False)
    day_rows = [{"campaignId": c, "date": d} for c, d in sorted(keys)]
    write_csv(destination / "blind-day-worklist.csv", ["campaignId", "date", "coderId", "reviewStatus", "observedCount", "searchComplete", "notes"], day_rows)
    journal_rows = [{"campaignId": c, "date": d, "declaredDomain": domain} for c, d in sorted(keys) for domain in domains]
    write_csv(destination / "blank-source-search-journal.csv", ["campaignId", "date", "declaredDomain", "coderId", "actualDomainOrAlias", "queryAndArchive", "searchTime", "paginationAndStopping", "receiptIds", "accessOrFailure", "notes"], journal_rows)
    occurrence_rows = [{"campaignId": r["campaignId"], "occurrenceId": r["occurrenceId"]} for r in occurrences]
    write_csv(destination / "post-blind-occurrence-adjudication.csv", ["campaignId", "occurrenceId", "independentReviewerId", "decision", "evidenceReceiptIds", "disagreementAndRationale", "firstKnownAt", "firstKnownEvidence"], occurrence_rows)
    risk_rows = [{"campaignId": r["campaignId"], "actorId": r["actorId"]} for r in risk]
    write_csv(destination / "actor-risk-review-worklist.csv", ["campaignId", "actorId", "reviewerId", "independentReviewerId", "statusHistoryEvidenceReceipts", "eligibleTypeEvidenceReceipts", "notes"], risk_rows)
    outputs = {p.name: digest(p) for p in sorted(destination.glob("*.csv"))}
    manifest = {"schemaVersion": 1, "status": "blank_worklists_not_reviewed_evidence", "builderSha256": digest(Path(__file__)), "inputs": {name: digest(events / name) for name in INPUTS},
                "counts": {"campaignDays": len(day_rows), "declaredDomains": len(domains), "sourceSearchRows": len(journal_rows), "postBlindOccurrences": len(occurrence_rows), "riskKeys": len(risk_rows)},
                "outputs": outputs, "limitations": ["No search, receipt, count, zero, reviewer decision or accepted evidence is asserted.",
                    "The source panel is proposed and coverage unverified; its snapshot does not constitute a settled or complete source frame.",
                    "Do not expose the occurrence adjudication worklist to blinded coders before their independent passes.",
                    "Copies for independent coders must remain separate until both passes are complete."]}
    (destination / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(EVENTS, args.output), indent=2))


if __name__ == "__main__":
    main()
