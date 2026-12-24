"""Build an exploratory category grid from global candidateEffect means.

Identity grouping is shared with the event-rate adapter. Only
`contrasts.global_1` is used. Segment contrasts are excluded because they
are neither mutually exclusive nor weighted to a representative national sample.
Stored lo/hi intervals are marginal by candidate and cannot be sampled as a joint
candidate vector; uncertainty here is only between-occurrence-proxy variation in
the model-generated point vectors, not sampling or causal uncertainty.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.trajectories.impact_grid import ImpactObservation, build_impact_grid
from scripts.trajectories.occurrence_records import group_occurrences, identity_provenance


GLOBAL_CONTRAST_ID = "global_1"
EVIDENCE_GRADE = "unvalidated_llm_directional_hypothesis"


def build_exploratory_grid(
    snapshot: Mapping[str, Any],
    analyses: Sequence[Mapping[str, Any]],
    *,
    bootstrap_replicates: int = 1000,
    seed: int = 0,
    confidence_level: float = 0.90,
    simplex_tolerance: float = 1e-8,
    minimum_occurrences: int = 2,
) -> dict[str, Any]:
    """Aggregate global candidate-level means by existing snapshot category.

    Explicitly coded occurrence IDs are averaged first. Uncoded repeated story
    groups are quarantined; singleton source rows remain unaudited proxies. No
    marginal candidate interval is sampled independently. Categories with fewer
    than `minimum_occurrences` receive a point summary but no bootstrap interval.
    """
    if minimum_occurrences < 2:
        raise ValueError("minimum_occurrences must be at least 2")

    events = snapshot.get("events")
    if not isinstance(events, list):
        raise ValueError("snapshot must contain an events list")
    occurrences, identity_exclusions = group_occurrences(events)
    occurrence_by_event_id = {row["id"]: key for key, rows in occurrences.items() for row in rows}
    event_by_id = {row["id"]: row for rows in occurrences.values() for row in rows}
    excluded_identity_ids = {row_id for item in identity_exclusions for row_id in item["eventIds"]}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    impact_observations: list[ImpactObservation] = []
    grade_counts: Counter[str] = Counter()
    missing_global: list[str] = []
    unmatched_analysis_ids: list[str] = []
    segment_contrasts_ignored = 0
    contrast_count = 0

    for analysis in analyses:
        event_id = str(analysis.get("eventId", ""))
        event = event_by_id.get(event_id)
        if event is None:
            if event_id not in excluded_identity_ids:
                unmatched_analysis_ids.append(event_id)
            continue
        occurrence_id = occurrence_by_event_id[event_id]
        contrasts = analysis.get("contrasts")
        if not isinstance(contrasts, Mapping):
            continue
        segment_contrasts_ignored += sum(
            1 for key in contrasts if key != GLOBAL_CONTRAST_ID
        )
        contrast = contrasts.get(GLOBAL_CONTRAST_ID)
        if not isinstance(contrast, Mapping):
            missing_global.append(event_id)
            continue
        candidate_effect = contrast.get("candidateEffect")
        if not isinstance(candidate_effect, Mapping) or not candidate_effect:
            missing_global.append(event_id)
            continue
        category = str(event.get("category", "unknown"))
        if not category:
            category = "unknown"
        delta: dict[str, float] = {}
        for candidate, summary in candidate_effect.items():
            if not isinstance(summary, Mapping) or "mean" not in summary:
                raise ValueError(f"missing candidate-level mean for {event_id}/{candidate}")
            mean_value = float(summary["mean"])
            if not math.isfinite(mean_value):
                raise ValueError(f"non-finite candidate-level mean for {event_id}/{candidate}")
            delta[str(candidate)] = mean_value
        if "abstention" not in delta:
            raise ValueError(f"global candidateEffect omits abstention for {event_id}")
        if abs(sum(delta.values())) > simplex_tolerance:
            raise ValueError(f"global candidateEffect is not zero-sum for {event_id}")
        grade = str(contrast.get("evidenceGrade", "missing"))
        grade_counts[grade] += 1
        contrast_count += 1
        grouped[category].append({
            "eventId": event_id,
            "occurrenceId": occurrence_id,
            "storyId": str(event.get("storyId") or event_id),
            "analysisFile": analysis.get("_sourceFile"),
            "methodVersion": analysis.get("methodVersion"),
            "model": analysis.get("model"),
            "occurredAt": event.get("occurredAt"),
            "title": event.get("title"),
            "evidenceGrade": grade,
            "matchedCount": int(contrast.get("matchedCount", 0)),
            "sampledCount": int(contrast.get("sampledCount", 0)),
            "delta": delta,
        })
    occurrence_vectors_by_category: dict[str, dict[str, dict[str, float]]] = {}
    for category, rows in grouped.items():
        candidates = set(rows[0]["delta"])
        if any(set(row["delta"]) != candidates for row in rows):
            raise ValueError(f"candidate universe differs within category {category!r}")
        by_occurrence: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            by_occurrence[row["occurrenceId"]].append(row)
        occurrence_vectors = {
            occurrence_id: _mean_vectors([row["delta"] for row in occurrence_rows], candidates)
            for occurrence_id, occurrence_rows in by_occurrence.items()
        }
        occurrence_vectors_by_category[category] = occurrence_vectors
        impact_observations.extend(
            ImpactObservation(template_id=category, sample_id=occurrence_id, delta=vector)
            for occurrence_id, vector in occurrence_vectors.items()
        )

    impact_grid = build_impact_grid(
        impact_observations,
        bootstrap_replicates=bootstrap_replicates,
        seed=seed,
        confidence_level=confidence_level,
        simplex_tolerance=simplex_tolerance,
    ) if impact_observations else None
    cells: dict[str, dict[str, Any]] = {}
    for category, rows in sorted(grouped.items()):
        assert impact_grid is not None
        impact_cell = impact_grid.cells[category]
        occurrence_vectors = occurrence_vectors_by_category[category]
        occurrence_ids = sorted(occurrence_vectors)
        cell: dict[str, Any] = {
            "status": "exploratory" if len(occurrence_ids) >= minimum_occurrences else "sparse_single_occurrence",
            "sourceRowCount": len(rows),
            "occurrenceCount": len(occurrence_ids),
            "contrastCount": len(rows),
            "candidateIds": sorted(impact_cell.mean_delta),
            "meanDelta": dict(impact_cell.mean_delta),
            "occurrenceImpactVectors": [
                {"occurrenceId": occurrence_id, "delta": occurrence_vectors[occurrence_id]}
                for occurrence_id in occurrence_ids
            ],
            "evidenceGrades": dict(Counter(row["evidenceGrade"] for row in rows)),
            "matchedCountTotal": sum(row["matchedCount"] for row in rows),
            "sampledCountTotal": sum(row["sampledCount"] for row in rows),
            "sourceEvents": [
                {key: row[key] for key in (
                    "eventId", "occurrenceId", "storyId", "analysisFile", "methodVersion", "model", "occurredAt",
                    "title", "evidenceGrade", "matchedCount", "sampledCount"
                )}
                for row in rows
            ],
        }
        if len(occurrence_ids) >= minimum_occurrences:
            cell.update({
                "confidenceLevel": confidence_level,
                "uncertaintyUnit": "between-occurrence-proxy model-output variation",
                "lowerDelta": dict(impact_cell.lower_delta),
                "upperDelta": dict(impact_cell.upper_delta),
            })
        cells[category] = cell

    return {
        "schemaVersion": 2,
        "status": "exploratory_not_calibrated",
        "identity": identity_provenance(occurrences, identity_exclusions),
        "categoryKeyMeaning": "raw snapshot category; a mapping to canonical simulation ontology is still required",
        "source": {
            "snapshotGeneratedAt": snapshot.get("generatedAt"),
            "snapshotDataHash": snapshot.get("dataHash"),
            "globalContrastId": GLOBAL_CONTRAST_ID,
            "contrastCount": contrast_count,
            "segmentContrastsIgnored": segment_contrasts_ignored,
            "evidenceGrades": dict(grade_counts),
            "missingGlobalEventIds": sorted(set(missing_global)),
            "unmatchedAnalysisEventIds": sorted(set(unmatched_analysis_ids)),
            "retainedOccurrenceCount": len(occurrences),
            "occurrencesWithoutImpact": sorted(set(occurrences) - {
                key for vectors in occurrence_vectors_by_category.values() for key in vectors
            }),
        },
        "uncertaintyNote": (
            "Marginal lo/hi intervals are not sampled. Bootstrap intervals describe only between-occurrence-proxy variation "
            "in stored model-generated point vectors; they are not national sampling uncertainty, human response "
            "uncertainty, or causal event effects. Occurrence proxies are treated as exchangeable; temporal dependence is ignored. "
            "Segment contrasts and unresolved repeated story groups are excluded."
            " Missing analyses can make the impact subset selective even within a category."
        ),
        "excludedIdentityEventIds": sorted(excluded_identity_ids),
        "cells": cells,
    }


def build_from_files(snapshot_path: Path, analyses_dir: Path, **kwargs: Any) -> dict[str, Any]:
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    analyses = []
    for path in sorted(analyses_dir.glob("*.json")):
        analysis = json.loads(path.read_text(encoding="utf-8"))
        analysis["_sourceFile"] = path.name
        analyses.append(analysis)
    return build_exploratory_grid(snapshot, analyses, **kwargs)


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    result = build_from_files(
        root / "data/generated/snapshot.json",
        root / "data/generated/analyses",
    )
    output = root / "data/trajectories/obsv-impact-grid-exploratory.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output.relative_to(root)} ({len(result['cells'])} categories)")


def _mean_vectors(vectors: Sequence[Mapping[str, float]], candidates: set[str]) -> dict[str, float]:
    return {candidate: sum(vector[candidate] for vector in vectors) / len(vectors)
            for candidate in sorted(candidates)}


if __name__ == "__main__":
    main()
