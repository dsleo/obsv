"""Build and validate an occurrence-level catalog from the saved obsv grid.

The catalog preserves each source story's paired global aggregate contrast.
It remains available for exact-identity replay and explicit reviewed overrides.
Generated paths use ontology type/intensity response cells instead.
"""
from __future__ import annotations

import argparse
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GRID = ROOT / "data/trajectories/obsv-impact-grid-exploratory.json"
DEFAULT_CATALOG = ROOT / "data/trajectories/obsv-impact-catalog-v1.json"
CATALOG_VERSION = "obsv-occurrence-impact-catalog-v1"


def build_catalog(grid: Mapping[str, Any], *, source_sha256: str) -> dict[str, Any]:
    if grid.get("schemaVersion") != 2 or grid.get("status") != "exploratory_not_calibrated":
        raise ValueError("unsupported obsv grid; expected exploratory schema version 2")
    cells = grid.get("cells")
    if not isinstance(cells, Mapping) or not cells:
        raise ValueError("obsv grid must contain cells")

    cases: list[dict[str, Any]] = []
    seen_case_ids: set[str] = set()
    choice_universes: set[tuple[str, ...]] = set()
    for category, cell in sorted(cells.items()):
        if not isinstance(cell, Mapping):
            raise ValueError(f"invalid obsv cell {category!r}")
        candidates = cell.get("candidateIds")
        sources = cell.get("sourceEvents")
        vectors = cell.get("occurrenceImpactVectors")
        if not isinstance(candidates, list) or not isinstance(sources, list) or not isinstance(vectors, list):
            raise ValueError(f"obsv cell {category!r} is missing occurrence-level source data")
        candidate_ids = tuple(sorted(str(item) for item in candidates))
        if len(set(candidate_ids)) != len(candidate_ids) or "abstention" not in candidate_ids:
            raise ValueError(f"invalid candidate universe in category {category!r}")
        choice_universes.add(candidate_ids)
        source_by_occurrence: dict[str, Mapping[str, Any]] = {}
        for source in sources:
            if not isinstance(source, Mapping):
                raise ValueError(f"invalid source event in category {category!r}")
            occurrence_id = source.get("occurrenceId")
            if not isinstance(occurrence_id, str) or not occurrence_id:
                raise ValueError(f"source event in {category!r} has no occurrenceId")
            if occurrence_id in source_by_occurrence:
                raise ValueError(f"duplicate source occurrence {occurrence_id!r}")
            source_by_occurrence[occurrence_id] = source
        vector_by_occurrence: dict[str, Mapping[str, Any]] = {}
        for vector in vectors:
            if not isinstance(vector, Mapping):
                raise ValueError(f"invalid occurrence vector in category {category!r}")
            occurrence_id = vector.get("occurrenceId")
            delta = vector.get("delta")
            if not isinstance(occurrence_id, str) or not isinstance(delta, Mapping):
                raise ValueError(f"malformed occurrence vector in category {category!r}")
            if occurrence_id in vector_by_occurrence:
                raise ValueError(f"duplicate impact vector {occurrence_id!r}")
            vector_by_occurrence[occurrence_id] = delta
        if set(source_by_occurrence) != set(vector_by_occurrence):
            raise ValueError(f"source events and vectors do not align in category {category!r}")

        for occurrence_id, source in sorted(source_by_occurrence.items()):
            delta_raw = vector_by_occurrence[occurrence_id]
            if set(delta_raw) != set(candidate_ids):
                raise ValueError(f"impact vector choice universe differs for {occurrence_id!r}")
            delta = {choice: float(delta_raw[choice]) for choice in candidate_ids}
            if any(not math.isfinite(value) for value in delta.values()):
                raise ValueError(f"non-finite impact vector for {occurrence_id!r}")
            if abs(math.fsum(delta.values())) > 1e-8:
                raise ValueError(f"impact vector does not conserve mass for {occurrence_id!r}")
            case_id = occurrence_id
            if case_id in seen_case_ids:
                raise ValueError(f"duplicate case ID across categories: {case_id!r}")
            seen_case_ids.add(case_id)
            cases.append({
                "caseId": case_id,
                "eventId": str(source.get("eventId", "")),
                "sourceOccurrenceId": occurrence_id,
                "storyId": str(source.get("storyId", "")),
                "rawCategory": str(category),
                "title": str(source.get("title", "")),
                "occurredAt": source.get("occurredAt"),
                "model": source.get("model"),
                "methodVersion": source.get("methodVersion"),
                "evidenceGrade": str(source.get("evidenceGrade", "unvalidated_llm_directional_hypothesis")),
                "matchedCount": int(source.get("matchedCount", 0)),
                "sampledCount": int(source.get("sampledCount", 0)),
                "choiceIds": list(candidate_ids),
                "delta": delta,
            })
    if len(choice_universes) != 1:
        raise ValueError("the current runtime catalog requires one consistent choice universe")
    source = grid.get("source", {})
    cutoff = source.get("snapshotGeneratedAt") if isinstance(source, Mapping) else None
    if not isinstance(cutoff, str):
        raise ValueError("grid must declare source.snapshotGeneratedAt")
    _parse_timestamp(cutoff, "source.snapshotGeneratedAt")
    version_material = json.dumps({
        "sourceArtifactSha256": source_sha256,
        "caseIds": [case["caseId"] for case in cases],
        "catalogVersion": CATALOG_VERSION,
    }, sort_keys=True, separators=(",", ":")).encode()
    version = f"{CATALOG_VERSION}-{sha256(version_material).hexdigest()[:16]}"
    return {
        "schemaVersion": 1,
        "catalogVersion": version,
        "status": "exploratory_occurrence_cases_not_calibrated",
        "matchPolicy": "exact_identity_or_explicit_reviewed_override_only",
        "source": {
            "artifact": DEFAULT_GRID.name,
            "artifactSha256": source_sha256,
            "dataCutoff": cutoff,
            "sourceRowProxyCount": grid.get("identity", {}).get("sourceRowProxyCount"),
            "codedOccurrenceCount": grid.get("identity", {}).get("codedOccurrenceCount"),
        },
        "choiceIds": list(next(iter(choice_universes))),
        "caseCount": len(cases),
        "cases": cases,
    }


def build_from_file(path: Path = DEFAULT_GRID) -> dict[str, Any]:
    raw = path.read_bytes()
    return build_catalog(json.loads(raw), source_sha256=sha256(raw).hexdigest())


def _parse_timestamp(value: str, label: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} must be an ISO timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{label} must include a timezone")
    return parsed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", type=Path, default=DEFAULT_GRID)
    parser.add_argument("--output", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--check", action="store_true", help="fail if the checked-in catalog is stale")
    args = parser.parse_args()
    catalog = build_from_file(args.grid)
    if args.check:
        existing = json.loads(args.output.read_text(encoding="utf-8"))
        if existing != catalog:
            raise SystemExit("obsv occurrence catalog is stale; rebuild it with scenario:impact-catalog")
        print(json.dumps({"status": "current", "catalogVersion": catalog["catalogVersion"],
                          "caseCount": catalog["caseCount"], "dataCutoff": catalog["source"]["dataCutoff"]}, indent=2))
        return
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "built", "path": str(args.output),
                      "catalogVersion": catalog["catalogVersion"],
                      "caseCount": catalog["caseCount"], "dataCutoff": catalog["source"]["dataCutoff"]}, indent=2))


if __name__ == "__main__":
    main()
