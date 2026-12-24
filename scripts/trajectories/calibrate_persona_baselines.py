"""Calibrate synthetic persona distributions to a frozen population target.

Iterative proportional fitting preserves baseline odds ratios where positive.
It is a scenario assumption, not an empirically validated response model.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence


def calibrate(baselines: Sequence[Mapping[str, float]], weights: Sequence[float],
              target: Mapping[str, float], *, tolerance: float = 1e-10,
              max_iterations: int = 10000) -> dict:
    if not baselines or len(baselines) != len(weights) or not target:
        raise ValueError("nonempty baselines, matching weights and target are required")
    if not math.isfinite(tolerance) or tolerance <= 0 or type(max_iterations) is not int or max_iterations < 1:
        raise ValueError("invalid convergence settings")
    keys = list(target)
    def numeric(v):
        return type(v) in (int, float) and math.isfinite(v) and v >= 0
    if any(not numeric(v) for v in target.values()) or abs(math.fsum(target.values()) - 1) > tolerance:
        raise ValueError("target must be a nonnegative probability distribution")
    if any(not numeric(w) for w in weights) or math.fsum(weights) <= 0:
        raise ValueError("weights must be nonnegative and have positive total")
    clean_weights = [w / math.fsum(weights) for w in weights]
    if any(set(row) != set(keys) or any(not numeric(v) for v in row.values())
           or abs(math.fsum(row.values()) - 1) > tolerance for row in baselines):
        raise ValueError("every baseline must be a probability distribution on the target choices")
    rows = [{key: float(row[key]) if target[key] > 0 else 0.0 for key in keys} for row in baselines]
    if any(math.fsum(row.values()) == 0 for row in rows):
        raise ValueError("a persona has no support on positive target choices")
    if any(target[k] > 0 and math.fsum(w * row[k] for w, row in zip(clean_weights, rows)) == 0 for k in keys):
        raise ValueError("positive target choice has no persona support")
    for iteration in range(1, max_iterations + 1):
        for row in rows:
            total = math.fsum(row.values())
            for k in keys:
                row[k] /= total
        means = {k: math.fsum(w * row[k] for w, row in zip(clean_weights, rows)) for k in keys}
        error = max(abs(means[k] - target[k]) for k in keys)
        if error <= tolerance:
            return {"baselines": rows, "weights": clean_weights, "achieved": means,
                    "target": dict(target), "maxAbsoluteResidual": error,
                    "iterations": iteration, "method": "iterative_proportional_fitting",
                    "claimBoundary": "Synthetic calibration assumption; not a validated voter response."}
        for k in keys:
            if target[k] and means[k] == 0:
                raise ValueError("positive target lost numerical support")
            factor = target[k] / means[k] if target[k] else 0
            for row in rows:
                row[k] *= factor
    raise ValueError("calibration did not converge; inspect support and target feasibility")
