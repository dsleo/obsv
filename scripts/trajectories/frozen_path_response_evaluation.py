"""Compare saved responses against zero persuasion on one immutable event path."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.trajectories.opinion_baseline import OpinionBaseline
from scripts.trajectories.opinion_scenario import _adapted_event_from_dict, compare_scenarios
from scripts.trajectories.scenario_sensitivity_2027 import load_path


def evaluate(path: Path) -> dict:
    record, path_hash = load_path(path)
    raw = record["baseline"]
    baseline = OpinionBaseline(raw["shares"], tuple(raw["activeCandidates"]), tuple(raw["inactiveCandidates"]), raw["choiceUniverseVersion"], raw["metadata"])
    events = tuple(_adapted_event_from_dict(row) for row in record["eventPath"])
    comparison = compare_scenarios(
        baseline, events, weeks=len(record["weekly"]),
        event_impacts=record["scenarioInputs"]["eventImpacts"],
        structural_rows=record["scenarioInputs"]["structuralRows"],
        attention_decay=record["attentionDecay"], generator_provenance=record["generatorProvenance"],
        path_id=record["pathId"], impact_source_version="frozen-record-replay",
        scenario_metadata={"sourcePathSha256": path_hash},
    )
    selected = comparison["selectedScenario"]
    unavailable = sum(row["response"]["status"] == "impact_unavailable" for row in selected["eventTrace"])
    return {"schemaVersion": 1, "status": "incomplete_fixed_path_diagnostic" if unavailable else "complete_fixed_path_diagnostic",
            "releaseReady": False, "sourcePathSha256": path_hash, "eventCount": len(events),
            "unavailableImpactCount": unavailable,
            "claimBoundary": "Fixed event path with synthetic responses; unavailable effects remain missing. This is not a forecast or causal estimate.",
            "comparison": comparison}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.path)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(result["status"], "unavailable:", result["unavailableImpactCount"])


if __name__ == "__main__":
    main()
