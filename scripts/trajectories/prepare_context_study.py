"""Freeze a reviewed event-specific synthetic-response study without model calls."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.ontology import STRUCTURAL_EVENT_TYPES
from scripts.trajectories.scenario_sensitivity_2027 import load_path


def prepare(path, occurrence_id, *, narrative, reviewer, rationale, as_of, target_choice,
            study_id, sample_size=12, repetitions=2, reviewed_at=None):
    record, path_hash = load_path(Path(path))
    matches = [event for event in record["eventPath"] if event["occurrenceId"] == occurrence_id]
    if len(matches) != 1:
        raise ValueError("occurrence must identify exactly one event in the path")
    event = matches[0]
    if event["eventType"] in STRUCTURAL_EVENT_TYPES or event.get("impactIntensity") not in {"ordinary", "high", "extreme"}:
        raise ValueError("choose a nonstructural, nonzero-intensity event")
    if not isinstance(narrative, str) or len(narrative.strip()) < 100:
        raise ValueError("reviewed hypothetical narrative must contain at least 100 characters")
    if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(rationale, str) or len(rationale.strip()) < 20:
        raise ValueError("a named reviewer and substantive context rationale are required")
    if not isinstance(study_id, str) or not study_id.strip() or type(sample_size) is not int or sample_size < 3 or type(repetitions) is not int or repetitions < 2:
        raise ValueError("study ID, at least three personas and two repetitions are required")
    date.fromisoformat(as_of)
    if target_choice not in set(record["baseline"]["shares"]) - {"other"}:
        raise ValueError("target choice must be in the response roster")
    stamp = reviewed_at or datetime.now(timezone.utc).isoformat()
    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("context review timestamp must include a timezone")
    binding = {"matchPolicy": "exact_event_context", "actors": event["actors"], "targets": event["targets"],
               "eventDetails": event["details"], "weekIndex": event["weekIndex"], "eventDate": event["eventDate"],
               "subjectId": event["subjectId"], "reviewer": reviewer, "reviewedAt": stamp, "rationale": rationale}
    context = {"eventType": event["eventType"], "intensity": event["impactIntensity"],
               "occurrenceId": occurrence_id, "contextBinding": binding, "pathSha256": path_hash}
    encoded = json.dumps({key: context[key] for key in ("eventType", "intensity", "occurrenceId", "contextBinding")},
                         ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {"schemaVersion": 1, "studyId": study_id, "asOf": as_of, "sampleSize": sample_size,
            "repetitions": repetitions, "concurrency": 2, "seed": sha256(study_id.encode()).hexdigest(),
            "acceptance": "Exploratory synthetic paired response; no real-voter inference or prespecified release threshold.",
            "controls": [{"id": "neutral-weather", "kind": "independent_aa", "title": "Bulletin météo fictif",
                          "description": "Une faible pluie est annoncée dans une région pendant une journée, sans perturbation ni lien avec les candidats ou la campagne. Cette annonce est entièrement hypothétique.", "targetChoice": None},
                         {"id": "context-event", "kind": "positive_control", "title": "Événement de campagne hypothétique",
                          "description": narrative.strip() + " Fiche structurée exacte : " + encoded,
                          "targetChoice": target_choice, "eventContext": context}]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--occurrence-id", required=True)
    parser.add_argument("--narrative-file", type=Path, required=True)
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--rationale", required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--target-choice", required=True)
    parser.add_argument("--study-id", required=True)
    parser.add_argument("--sample-size", type=int, default=12)
    parser.add_argument("--repetitions", type=int, default=2)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    study = prepare(args.path, args.occurrence_id, narrative=args.narrative_file.read_text(encoding="utf-8"),
                    reviewer=args.reviewer, rationale=args.rationale, as_of=args.as_of, target_choice=args.target_choice,
                    study_id=args.study_id, sample_size=args.sample_size, repetitions=args.repetitions)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(study, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(f"Frozen context study: {args.output}; no model calls made")


if __name__ == "__main__":
    main()
