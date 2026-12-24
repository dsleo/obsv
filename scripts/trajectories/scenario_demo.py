"""Run a reproducible conditional opinion scenario over the frozen event demo."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.event_demo import PARAMETER_PROFILE_PATH, PATH_ID, run_demo
from scripts.trajectories.event_threads import ThreadedCampaignState
from scripts.trajectories.ontology import CampaignState
from scripts.trajectories.opinion_baseline import from_registered_shares
from scripts.trajectories.opinion_scenario import (
    compare_scenarios, reconstruct_generated_demo_path, replay_run_record,
)
from scripts.trajectories.obsv_runtime import load_catalog, load_match_manifest, lookup_event_impacts


def run_scenario_demo(
    *,
    seed: int = 7,
    weeks: int = 4,
    parameter_mode: str = "point",
    event_id: str | None = None,
    impact_matches_path: str | Path | None = None,
) -> dict[str, object]:
    """Generate a fictional path; apply only explicitly matched occurrence cases."""
    catalog, catalog_hash = load_catalog()
    statement_case = next(case for case in catalog["cases"] if case["rawCategory"] == "statement")
    statement_cell_choices = statement_case["choiceIds"]
    candidate_ids = tuple(choice for choice in statement_cell_choices if choice != "abstention")
    initial_candidates = {candidate: "active" for candidate in candidate_ids}
    generated = run_demo(
        seed=seed, weeks=weeks, parameter_mode=parameter_mode,
        initial_candidates=initial_candidates,
    )
    initial_state = ThreadedCampaignState(CampaignState.initial(initial_candidates))
    candidate_shares = {candidate: 0.85 / len(candidate_ids) for candidate in candidate_ids}
    candidate_shares.update({"abstention": 0.05, "other": 0.10})
    baseline = from_registered_shares(
        candidate_shares,
        active_candidates=candidate_ids,
        choice_universe_version="obsv-legacy-candidate-universe-demo-v1",
        as_of="2026-12-10",
        provenance={
            "kind": "synthetic_scenario_fixture",
            "description": "Synthetic equal-share baseline over the legacy obsv candidate universe; not a poll or forecast input",
        },
    )
    path = reconstruct_generated_demo_path(
        initial_state, generated,
    )
    if event_id is not None and not any(event.occurrence_id == event_id for event in path):
        raise ValueError(f"unknown event_id in generated path: {event_id}")
    matches = {}
    mapping_hash = None
    if impact_matches_path is not None:
        matches, mapping_hash = load_match_manifest(impact_matches_path, catalog)
    impact_inputs = lookup_event_impacts(
        path, tuple(baseline.shares), matches=matches, catalog=catalog,
        catalog_sha256=catalog_hash, mapping_sha256=mapping_hash,
    )
    if event_id is not None:
        impact_inputs = {
            key: value if key == event_id else {
                "status": "impact_not_selected",
                "eventType": next(item.event_type for item in path if item.occurrence_id == key),
                "reason": "focused scenario selected a different occurrence",
            }
            for key, value in impact_inputs.items()
        }
    scenario_metadata: dict[str, object] = {
        "claimBoundary": "conditional scenario using explicitly matched exploratory occurrence-level obsv contrasts; unmatched events remain unavailable; not measured voter transitions or an election forecast",
        "impactSource": catalog["catalogVersion"],
        "impactCatalogSha256": catalog_hash,
        "impactMatchManifestSha256": mapping_hash,
        "focusedOccurrenceId": event_id,
    }
    generator_path = Path(__file__).with_name("event_demo.py")
    provenance = {
        "generator": "scripts.trajectories.event_demo.run_demo",
        "generatorVersion": "weekly-campaign-generator-current",
        "generatorCodeSha256": sha256(generator_path.read_bytes()).hexdigest(),
        "parameterInputSha256": sha256(PARAMETER_PROFILE_PATH.read_bytes()).hexdigest(),
        "parameterMode": generated["parameterMode"],
        "seed": generated["seed"],
        "pathId": generated["pathId"],
        "weeks": generated["weeks"],
        "parameters": generated["parameters"],
        "estimand": generated["estimand"],
        "generatorStatus": generated["status"],
        "scenarioMode": "generated_demo_path",
        "calendar": {
            "weekIndexOrigin": 0,
            "eventIntervals": "weekly generator intervals; exact calendar dates unknown",
            "exactEventDatesFabricated": False,
        },
        "eventParameterSource": generated["parameters"],
        "generatorInputSource": "data/trajectories/historical/events/benchmark/france-2017-20-week-fitted-parameters.json",
        "impactPresetVersion": catalog["catalogVersion"],
    }
    comparison = compare_scenarios(
        baseline, path, weeks=weeks, event_impacts=impact_inputs,
        generator_provenance=provenance,
        path_id=PATH_ID,
        impact_source_version=str(catalog["catalogVersion"]),
        scenario_metadata=scenario_metadata,
    )
    response_statuses = [
        str(row["response"]["status"])
        for row in comparison["selectedScenario"]["eventTrace"]
    ]
    impact_coverage = {
        "eventCount": len(response_statuses),
        "selectedImpactCount": sum(status in {
            "selected_obsv_case", "selected_obsv_mean", "selected_hierarchical_impact",
        } for status in response_statuses),
        "unavailableImpactCount": response_statuses.count("impact_unavailable"),
        "structuralOnlyCount": response_statuses.count("structural_transfer_only"),
        "rosterOnlyCount": response_statuses.count("roster_transition_only"),
        "claimBoundary": "coverage is path-specific; unavailable impacts are not zero effects",
    }
    return {
        "schemaVersion": 1,
        "status": "conditional_scenario_simulation_not_forecast",
        "impactCoverage": impact_coverage,
        "pathGeneratorTrace": generated,
        "comparison": comparison,
        "selectedResponse": {
            "occurrenceId": event_id,
            "status": next((row["response"]["status"] for row in comparison["selectedScenario"]["eventTrace"]
                            if row["occurrenceId"] == event_id), None) if event_id else "automatic_event_path_lookup",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--weeks", type=int, default=4)
    parser.add_argument("--parameter-mode", choices=("point", "posterior"), default="point")
    parser.add_argument("--event-id", help="Focus lookup on one generated occurrence; otherwise process all events")
    parser.add_argument("--impact-matches", type=Path,
                        help="Reviewed JSON mapping from generated path occurrence IDs to catalog cases")
    parser.add_argument("--output", type=Path, help="Write the full run record to this path")
    parser.add_argument("--replay-record", type=Path,
                        help="Replay and verify a saved selectedScenario or zeroPersuasionScenario run record")
    args = parser.parse_args()
    if args.replay_record:
        record = json.loads(args.replay_record.read_text(encoding="utf-8"))
        if "selectedScenario" in record:
            record = record["selectedScenario"]
        elif "comparison" in record and "selectedScenario" in record["comparison"]:
            record = record["comparison"]["selectedScenario"]
        replayed = replay_run_record(record)
        print(json.dumps({"status": "replay_verified", "recordHash": replayed["recordHash"],
                          "weeks": len(replayed["weekly"]), "pathHash": replayed["pathHash"]}, indent=2))
        return
    result = run_scenario_demo(
        seed=args.seed,
        weeks=args.weeks,
        parameter_mode=args.parameter_mode,
        event_id=args.event_id,
        impact_matches_path=args.impact_matches,
    )
    payload = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
        print(f"Wrote conditional scenario run: {args.output}")
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
