"""Uncertainty-preserving lookup grid built from paired obsv response vectors.

Each input row is one joint paired event-minus-control candidate-shift vector
for a sample unit (a canonical phrasing or distinct global event response).
Marginal candidate intervals are never expanded into fake joint samples.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Mapping, Sequence


@dataclass(frozen=True, slots=True)
class ImpactObservation:
    template_id: str
    sample_id: str
    delta: Mapping[str, float]

    def __post_init__(self) -> None:
        if not self.template_id or not self.sample_id:
            raise ValueError("template and sample ids must be non-empty")
        if not self.delta:
            raise ValueError("paired impact vector cannot be empty")


@dataclass(frozen=True, slots=True)
class ImpactCell:
    sample_count: int
    mean_delta: Mapping[str, float]
    lower_delta: Mapping[str, float]
    upper_delta: Mapping[str, float]
    bootstrap_deltas: tuple[Mapping[str, float], ...]


@dataclass(frozen=True, slots=True)
class ImpactGrid:
    schema_version: int
    confidence_level: float
    cells: Mapping[str, ImpactCell]

    def to_dict(self) -> dict[str, object]:
        return {
            "schemaVersion": self.schema_version,
            "confidenceLevel": self.confidence_level,
            "uncertaintyUnit": "sample-unit cluster bootstrap",
            "cells": {
                template: {
                    "sampleCount": cell.sample_count,
                    "meanDelta": dict(cell.mean_delta),
                    "lowerDelta": dict(cell.lower_delta),
                    "upperDelta": dict(cell.upper_delta),
                    "bootstrapDeltas": [dict(row) for row in cell.bootstrap_deltas],
                }
                for template, cell in self.cells.items()
            },
        }


def build_impact_grid(
    observations: Sequence[ImpactObservation],
    *,
    bootstrap_replicates: int = 1000,
    seed: int = 0,
    confidence_level: float = 0.90,
    simplex_tolerance: float = 1e-8,
) -> ImpactGrid:
    """Average over sample units and bootstrap their joint shift vectors.

    Candidate components are never bootstrapped independently. This preserves
    the zero-sum vector. The caller must choose meaningful independent sample
    units and report what variation they represent.
    """
    if not observations:
        raise ValueError("at least one paired observation is required")
    if bootstrap_replicates < 2:
        raise ValueError("at least two bootstrap replicates are required")
    if not math.isfinite(confidence_level) or not 0 < confidence_level < 1:
        raise ValueError("confidence_level must be finite and between 0 and 1")
    if not math.isfinite(simplex_tolerance) or simplex_tolerance < 0:
        raise ValueError("simplex_tolerance must be finite and non-negative")

    by_template: dict[str, list[ImpactObservation]] = {}
    seen: set[tuple[str, str]] = set()
    for row in observations:
        key = (row.template_id, row.sample_id)
        if key in seen:
            raise ValueError(f"duplicate paired observation: {key}")
        seen.add(key)
        if any(not math.isfinite(float(value)) for value in row.delta.values()):
            raise ValueError(f"non-finite shift in {key}")
        if abs(sum(row.delta.values())) > simplex_tolerance:
            raise ValueError(f"paired shift must sum to zero: {key}")
        by_template.setdefault(row.template_id, []).append(row)

    rng = random.Random(seed)
    cells: dict[str, ImpactCell] = {}
    tail = (1 - confidence_level) / 2
    for template_id, rows in sorted(by_template.items()):
        candidates = set(rows[0].delta)
        if any(set(row.delta) != candidates for row in rows):
            raise ValueError(f"candidate universe differs within template {template_id!r}")
        sample_vectors = {row.sample_id: row.delta for row in rows}
        sample_ids = sorted(sample_vectors)
        mean_delta = _mean_vectors([sample_vectors[s] for s in sample_ids], candidates)
        bootstrap: list[dict[str, float]] = []
        for _ in range(bootstrap_replicates):
            sample = [sample_vectors[rng.choice(sample_ids)] for _ in sample_ids]
            bootstrap.append(_mean_vectors(sample, candidates))
        lower = {candidate: _quantile([row[candidate] for row in bootstrap], tail)
                 for candidate in candidates}
        upper = {candidate: _quantile([row[candidate] for row in bootstrap], 1 - tail)
                 for candidate in candidates}
        cells[template_id] = ImpactCell(
            sample_count=len(sample_ids),
            mean_delta=mean_delta, lower_delta=lower, upper_delta=upper,
            bootstrap_deltas=tuple(bootstrap),
        )
    return ImpactGrid(1, confidence_level, cells)


def _mean_vectors(vectors: Sequence[Mapping[str, float]], candidates: set[str]) -> dict[str, float]:
    return {candidate: sum(vector[candidate] for vector in vectors) / len(vectors)
            for candidate in sorted(candidates)}


def _quantile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction
