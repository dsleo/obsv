"""Build a strict candidate-actor review queue from the 2017 GDELT window.

This is a discovery filter only. It does not declare that a coded row is an
electoral occurrence or accept a mapping into the campaign ontology.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import csv
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/trajectories/historical/events"
SOURCE = OUT / "gdelt-events-fr-presidential-2017-window.jsonl"
ACTORS = re.compile(
    r"\b(macron|fillon|hamon|jadot|le pen|m[eé]lenchon|bayrou|valls|hollande|"
    r"arthaud|asselineau|dupont.?aignan|lassalle|poutou|cheminade|juppe|"
    r"pecresse|ciotti|taubira|rivasi|rousseau)\b",
    re.I,
)


def suggestion(code: str) -> str:
    """Narrow CAMEO hints; every row still needs campaign-context review."""
    if code == "051":
        return "endorsement"
    if code.startswith("01"):
        return "statement"
    return ""


def clean_coarse_name_matches() -> tuple[int, str]:
    """Verify the frozen, already-cleaned source without modifying evidence."""
    manifest_path = OUT / "gdelt-events-fr-presidential-2017-window.manifest.json"
    source_manifest = json.loads(manifest_path.read_text())
    if source_manifest.get("window", {}).get("start") != "2016-12-04" or source_manifest.get("window", {}).get("end") != "2017-04-22":
        raise ValueError("2017 GDELT source manifest has a mismatched window; recover and verify provenance before rewriting data")
    expected_hash = source_manifest.get("output", {}).get("uncompressedSha256")
    digest = sha256()
    with SOURCE.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected_hash:
        raise ValueError("2017 GDELT source file does not match its reconstructed manifest")
    with SOURCE.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            if row.get("matchBasis") == "named_campaign_actor" and not any(
                ACTORS.search(row.get(field, "")) for field in ("actor1Name", "actor2Name")
            ):
                raise ValueError("Frozen source contains uncorrected name matches; do not rewrite it in place")
    return 0, expected_hash


def build() -> dict:
    removed_false_name_matches, _ = clean_coarse_name_matches()
    source_manifest = json.loads(
        (OUT / "gdelt-events-fr-presidential-2017-window.manifest.json").read_text()
    )
    queue_path = OUT / "gdelt-candidate-actor-review-2017-window.jsonl"
    csv_path = OUT / "gdelt-candidate-actor-review-2017-window.csv"
    temp_path = queue_path.with_suffix(queue_path.suffix + ".part")
    actors, codes, days = Counter(), Counter(), set()
    count = 0
    csv_fields = [
        "globalEventId", "eventDate", "candidateActorHits", "actor1Name",
        "actor1CountryCode", "actor2Name", "actor2CountryCode", "eventCode",
        "eventBaseCode", "eventRootCode", "quadClass", "numMentions",
        "numArticles", "avgTone", "actionGeoFullName", "sourceUrl",
        "sourceArchive", "ontologySuggestion", "reviewStatus",
    ]
    with temp_path.open("w", encoding="utf-8") as jsonl, csv_path.open(
        "w", encoding="utf-8-sig", newline=""
    ) as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=csv_fields)
        writer.writeheader()
        for line in SOURCE.open(encoding="utf-8"):
            row = json.loads(line)
            hits = sorted({
                match.group(0)
                for field in ("actor1Name", "actor2Name")
                for match in ACTORS.finditer(row.get(field, ""))
            }, key=str.casefold)
            if not hits:
                continue
            row["candidateActorHits"] = hits
            row["ontologySuggestion"] = suggestion(row["eventCode"])
            row["reviewStatus"] = "unreviewed"
            jsonl.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            writer.writerow({
                field: "; ".join(hits) if field == "candidateActorHits" else row.get(field, "")
                for field in csv_fields
            })
            count += 1
            days.add(row["eventDate"])
            codes[row["eventCode"]] += 1
            actors.update(hits)
    temp_path.replace(queue_path)
    digest = sha256(queue_path.read_bytes()).hexdigest()
    report = {
        "schemaVersion": 1,
        "datasetId": "gdelt-1.0-fr-presidential-2017-candidate-actor-review",
        "status": "unreviewed_candidate_actor_discovery_records",
        "campaign": "French presidential election 2017",
        "window": source_manifest["window"],
        "sourceDataset": SOURCE.name,
        "sourceDatasetSha256": source_manifest["output"]["uncompressedSha256"],
        "selection": "Exact word-boundary match against GDELT actor1Name/actor2Name; records may still be unrelated to the campaign and this misses candidate mentions not represented in actor fields.",
        "recordCount": count,
        "falseNamePrefilterRowsRemovedThisRun": removed_false_name_matches,
        "eventDateCoverageDays": len(days),
        "matchedActorMentions": dict(actors.most_common()),
        "eventCodeCounts": dict(codes.most_common()),
        "suggestions": {
            "051": "endorsement (direction and electoral relevance need review)",
            "event root 01": "statement (content and electoral relevance need review)",
            "other codes": "no automatic ontology suggestion",
        },
        "output": {
            "jsonl": queue_path.name,
            "jsonlSha256": digest,
            "csv": csv_path.name,
            "csvSha256": sha256(csv_path.read_bytes()).hexdigest(),
        },
        "limitations": [
            "Candidate-name actor matching is not a recall-complete search of article text.",
            "CAMEO rows can be duplicate reports, generic actor interactions, or parser errors rather than distinct campaign occurrences.",
            "Suggestions are triage hints, not accepted labels or count targets.",
        ],
    }
    (OUT / "gdelt-candidate-actor-review-2017-window.manifest.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    result = build()
    print(json.dumps({
        key: result[key]
        for key in ("recordCount", "eventDateCoverageDays", "matchedActorMentions", "eventCodeCounts", "output")
    }, ensure_ascii=False, indent=2))
