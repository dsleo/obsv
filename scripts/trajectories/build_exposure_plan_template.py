"""Create an intentionally incomplete exposure-plan worksheet for a frozen panel."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.ontology import EventType, STRUCTURAL_EVENT_TYPES


def build_template(panel_path: Path) -> dict[str, object]:
    raw = panel_path.read_bytes()
    panel = json.loads(raw)
    if panel.get("schemaVersion") != 1 or not panel.get("states"):
        raise ValueError("panel must be a version 1 artifact with persona states")
    persona_ids = list(panel["states"])
    levels = ("zero", "ordinary", "high", "extreme")
    policies = []
    for event_type in sorted(event.value for event in EventType if event.value not in STRUCTURAL_EVENT_TYPES):
        for intensity in levels:
            policies.append({
                "eventType": event_type,
                "intensity": intensity,
                "exposureByPersona": {persona_id: None for persona_id in persona_ids},
                "eventPrompt": {
                    "titleTemplate": "À renseigner — {eventType} ({intensity})",
                    "descriptionTemplate": "À renseigner avec un scénario/contextualisation revu; acteurs={actors}; cibles={targets}; détails={details}; semaine={weekIndex}.",
                },
                "basis": "À renseigner avec une justification substantielle de l’exposition et du scénario.",
                "sourceReference": "À renseigner avec une référence vérifiable ou une référence de scénario analyste.",
                "reviewer": "À renseigner",
                "reviewedAt": None,
            })
    return {
        "schemaVersion": 1,
        "status": "draft",
        "panelSha256": sha256(raw).hexdigest(),
        "choiceUniverseVersion": panel["choiceUniverseVersion"],
        "reviewer": "À renseigner",
        "reviewedAt": None,
        "policies": policies,
        "instructions": "Replace every null exposure with a reviewed value in [0,1], complete each event prompt and basis, and set status=reviewed only after review. Missing is not zero.",
    }


def build_sensitivity_plan(panel_path: Path) -> dict[str, object]:
    """Build usable reach sensitivity cases without pretending reach was measured."""
    raw = panel_path.read_bytes()
    panel = json.loads(raw)
    if panel.get("schemaVersion") != 1 or not panel.get("states"):
        raise ValueError("panel must be a version 1 artifact with persona states")
    policies = []
    for event_type in sorted(event.value for event in EventType if event.value not in STRUCTURAL_EVENT_TYPES):
        for intensity in ("zero", "ordinary", "high", "extreme"):
            policies.append({
                "eventType": event_type,
                "intensity": intensity,
                "eventPrompt": {
                    "titleTemplate": "Simulation de campagne présidentielle : {eventType} (intensité de scénario {intensity})",
                    "descriptionTemplate": (
                        "Événement hypothétique généré pour une simulation, sans portée médiatique ni audience observée. "
                        "Ne déduisez aucun détail absent des champs ci-dessous. Acteurs={actors}; cibles={targets}; "
                        "détails structurés={details}; semaine de scénario={weekIndex}."
                    ),
                },
                "basis": (
                    "Taux de portée non mesuré. Les cas none/half/full sont des points de sensibilité, "
                    "identiques entre types d'événement faute de données individuelles d'audience."
                ),
                "sourceReference": "analyst_defined_reach_sensitivity_grid; no observed audience data",
            })
    return {
        "schemaVersion": 1,
        "status": "scenario_assumption",
        "evidenceGrade": "unmeasured_reach_sensitivity_assumption",
        "panelSha256": sha256(raw).hexdigest(),
        "choiceUniverseVersion": panel["choiceUniverseVersion"],
        "selectionSeed": "event-exposure-sensitivity-v1",
        "reachScenarios": {"none": 0.0, "half": 0.5, "full": 1.0},
        "reachInterpretation": "Share of panel weight assigned to event exposure in this sensitivity run; not an estimate of actual campaign reach.",
        "policies": policies,
        "instructions": "Run separate none, half and full scenarios with the same path seeds. The half case uses a deterministic weighted sample; full and none are bounds. No case is an empirical reach estimate.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sensitivity", action="store_true", help="write usable none/half/full sensitivity cases, not an evidence-reviewed reach plan")
    args = parser.parse_args()
    value = build_sensitivity_plan(args.panel) if args.sensitivity else build_template(args.panel)
    args.output.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    label = "scenario reach-sensitivity plan" if args.sensitivity else "draft evidence-review worksheet"
    print(f"Wrote {label} with {len(value['policies'])} event/intensity cells: {args.output}")


if __name__ == "__main__":
    main()
