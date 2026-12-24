"""Prepare and replay explicit analyst assumptions on one frozen 2027 path."""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
from typing import Mapping

from scripts.trajectories.opinion_baseline import OpinionBaseline
from scripts.trajectories.opinion_scenario import _adapted_event_from_dict, compare_scenarios, replay_run_record


def load_path(path: Path):
    raw = path.read_bytes()
    payload = json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)
    if not isinstance(payload, Mapping) or not isinstance(payload.get("selected"), Mapping):
        raise ValueError("input must be a coupled selected/zero path record")
    selected = payload["selected"]
    if selected.get("generatorProvenance", {}).get("scenarioMode") != "coupled_2027_conditional":
        raise ValueError("input must be a 2027 conditional generated path")
    replay = replay_run_record(selected["opinionReplayRecord"])
    if replay["eventPath"] != selected.get("eventPath") or replay["baseline"] != selected.get("baseline"):
        raise ValueError("coupled path and validated opinion replay do not agree")
    return replay, sha256(raw).hexdigest()


def template_for_path(record, path_hash):
    events = [event for event in record["eventPath"]
              if not set(event["activeRosterBefore"]) ^ set(event["activeRosterAfter"])
              and event.get("impactIntensity") != "zero"]
    return {"schemaVersion": 1, "kind": "2027_fixed_path_analyst_assumptions", "sourcePathSha256": path_hash,
            "choiceUniverseVersion": record["choiceUniverseVersion"],
            "claimBoundary": "Hypothetical analyst assumptions; not measured effects or forecasts.",
            "assumeUnlistedZero": False,
            "instructions": "Add selected occurrence IDs to assumptions; each delta must contain all choices, sum to zero and use registered-voter share fractions.",
            "choices": list(record["baseline"]["shares"]),
            "availableEvents": [{key: event.get(key) for key in ("occurrenceId", "weekIndex", "eventType", "actors", "targets", "details", "impactIntensity", "activeRosterAfter")} for event in events],
            "assumptions": []}


def apply_assumptions(record, path_hash, config):
    if (config.get("schemaVersion") != 1 or config.get("kind") != "2027_fixed_path_analyst_assumptions"
            or config.get("sourcePathSha256") != path_hash
            or config.get("choiceUniverseVersion") != record["choiceUniverseVersion"]):
        raise ValueError("assumption file must match this frozen path and choice universe")
    if type(config.get("assumeUnlistedZero")) is not bool or not isinstance(config.get("assumptions"), list):
        raise ValueError("assumeUnlistedZero must be boolean and assumptions must be a list")
    events = tuple(_adapted_event_from_dict(item) for item in record["eventPath"])
    by_id = {event.occurrence_id: event for event in events}
    impacts = {key: dict(value) for key, value in record["scenarioInputs"]["eventImpacts"].items()}
    seen = set()
    for row in config["assumptions"]:
        if not isinstance(row, Mapping) or not isinstance(row.get("occurrenceId"), str):
            raise ValueError("each assumption needs an occurrenceId")
        occurrence = row["occurrenceId"]
        if occurrence in seen or occurrence not in by_id:
            raise ValueError("assumption occurrence IDs must be unique and belong to this path")
        seen.add(occurrence)
        event = by_id[occurrence]
        if set(event.active_before) != set(event.active_after) or event.impact_intensity == "zero":
            raise ValueError("structural and zero-intensity events cannot receive an assumed ordinary impact")
        basis, delta = row.get("basis"), row.get("delta")
        if not isinstance(basis, str) or len(basis.strip()) < 20 or not isinstance(delta, Mapping):
            raise ValueError("each assumption requires a substantive basis and a complete delta")
        impacts[occurrence] = {"status": "assumed_aggregate_impact", "eventType": event.event_type,
                               "basis": basis, "evidenceGrade": "analyst_scenario_assumption", "delta": dict(delta)}
    if not seen:
        raise ValueError("at least one explicit event assumption is required")
    if config["assumeUnlistedZero"]:
        for event in events:
            current = impacts[event.occurrence_id]
            if current.get("status") == "impact_unavailable" and event.occurrence_id not in seen:
                impacts[event.occurrence_id] = {"status": "assumed_aggregate_impact", "eventType": event.event_type,
                    "basis": "Analyst explicitly assumes zero for unspecified events in this scenario.",
                    "evidenceGrade": "analyst_scenario_assumption", "delta": {key: 0.0 for key in record["baseline"]["shares"]}}
    raw = record["baseline"]
    baseline = OpinionBaseline(raw["shares"], tuple(raw["activeCandidates"]), tuple(raw["inactiveCandidates"]), raw["choiceUniverseVersion"], raw["metadata"])
    result = compare_scenarios(baseline, events, weeks=len(record["weekly"]), event_impacts=impacts,
        structural_rows=record["scenarioInputs"]["structuralRows"], attention_decay=record["attentionDecay"],
        generator_provenance=record["generatorProvenance"], path_id=record["pathId"],
        impact_source_version="analyst-assumptions-v1",
        scenario_metadata={"kind": "analyst_assumption_sensitivity", "sourcePathSha256": path_hash,
                           "claimBoundary": "Hypothetical assumptions, not measured effects or election predictions."})
    unavailable = sum(item["response"]["status"] == "impact_unavailable" for item in result["selectedScenario"]["eventTrace"])
    return {"schemaVersion": 1, "status": "incomplete_assumption_sensitivity" if unavailable else "assumption_sensitivity",
            "releaseReady": False, "sourcePathSha256": path_hash, "explicitAssumptionCount": len(seen),
            "assumeUnlistedZero": config["assumeUnlistedZero"], "unavailableImpactCount": unavailable,
            "claimBoundary": "Hypothetical analyst assumptions, not measured effects or election forecasts.", "comparison": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--assumptions", type=Path, help="completed assumption file; omit to prepare a blank template")
    parser.add_argument("--output", type=Path, required=True, help="new JSON file; never overwritten")
    args = parser.parse_args()
    record, path_hash = load_path(args.path)
    result = apply_assumptions(record, path_hash, json.loads(args.assumptions.read_text(encoding="utf-8"))) if args.assumptions else template_for_path(record, path_hash)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
