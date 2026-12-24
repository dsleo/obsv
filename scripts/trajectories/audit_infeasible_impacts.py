"""Describe rejected impacts without altering their estimated response vectors."""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.scenario_sensitivity_2027 import load_path


def audit(path: Path) -> dict:
    load_path(path)  # Verify the opinion replay before inspecting coupled trace details.
    raw = path.read_bytes()
    payload = json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)
    selected = payload["selected"]
    findings = []
    for row in selected["eventTrace"]:
        response = row.get("response", {})
        transition = response.get("transition", {})
        if transition.get("label") != "infeasible_precomputed_impact_rejected":
            continue
        before = transition["sharesBefore"]
        projected = transition["rejectedProjectedDelta"]
        scale = transition["representedPopulationScale"]
        applied = {key: projected[key] * scale for key in before}
        limits = {key: before[key] / -value if value < 0 else (1 - before[key]) / value
                  for key, value in applied.items() if value != 0}
        limiting = min(limits, key=limits.get)
        findings.append({
            "occurrenceId": row["occurrenceId"], "eventType": row["eventType"],
            "weekIndex": row["weekIndex"], "caseId": response.get("caseId"),
            "rejectionReason": transition["rejectionReason"],
            "limitingChoice": limiting, "shareBefore": before[limiting],
            "proposedDeltaAfterRepresentedPopulationScaling": applied[limiting],
            "proposedShare": before[limiting] + applied[limiting],
            "maximumAlgebraicUniformScale": min(1.0, limits[limiting]),
            "scaleInterpretation": "Arithmetic diagnostic only; not an estimated effect or a justified adjustment.",
        })
    return {"schemaVersion": 1, "pathSha256": sha256(path.read_bytes()).hexdigest(),
            "status": "rejected_impacts_diagnosed", "findings": findings,
            "claimBoundary": "Aggregate paired contrasts do not identify choice-conditioned transition probabilities. Feasibility limits do not establish how a response changes with the current share distribution. Rejected effects remain unavailable."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.path)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(f"Audited {len(result['findings'])} rejected impacts: {args.output}")


if __name__ == "__main__":
    main()
