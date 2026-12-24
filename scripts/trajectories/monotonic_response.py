"""Optional bounded isotonic adjustment of matched synthetic response magnitudes.

The magnitude is total variation of the weighted mean delta. Each level keeps
its estimated direction and its paired controls. Bounds keep every adjusted
persona distribution on the probability simplex. No direction is invented for
a zero aggregate response.
"""
from __future__ import annotations

from copy import deepcopy
from itertools import product
import math
from typing import Any, Sequence
from scripts.trajectories.impact_context import context_key

LEVELS = ("ordinary", "high", "extreme")


def _bounded_isotonic(values: Sequence[float], upper: Sequence[float]) -> list[float]:
    """Least squares nondecreasing fit with individual upper bounds (three levels)."""
    if len(values) != 3 or len(upper) != 3:
        raise ValueError("expected three intensity levels")
    best: list[float] | None = None
    loss = math.inf
    # Every isotonic optimum consists of contiguous constant blocks.
    for cuts in product((False, True), repeat=2):
        ends = [i + 1 for i, cut in enumerate(cuts) if cut] + [3]
        fitted: list[float] = []
        start = 0
        for end in ends:
            mean = sum(values[start:end]) / (end - start)
            value = max(0.0, min(mean, min(upper[start:end])))
            fitted.extend([value] * (end - start))
            start = end
        if any(a > b + 1e-14 for a, b in zip(fitted, fitted[1:])):
            continue
        error = sum((a - b) ** 2 for a, b in zip(values, fitted))
        if error < loss:
            best, loss = fitted, error
    if best is None:
        raise ValueError("no feasible monotonic fit")
    return best


def _magnitude(delta: dict[str, float]) -> float:
    return sum(abs(value) for value in delta.values()) / 2


def add_matched_control_diagnostics(cases: list[dict[str, Any]], choices: Sequence[str], tolerance: float) -> None:
    """Check fixed inputs and report model-generated control drift across matched levels."""
    groups: dict[str, dict[str, dict[str, Any]]] = {}
    for case in cases:
        if case.get("responseStatus") == "precomputed" and case.get("comparisonGroup"):
            level = case.get("intensity")
            group = groups.setdefault(case["comparisonGroup"], {})
            if level in group:
                raise ValueError("duplicate matched intensity")
            group[level] = case
    for name, levels in groups.items():
        if set(levels) != set(LEVELS):
            raise ValueError(f"incomplete matched intensity group {name}")
        rows = [levels[level] for level in LEVELS]
        if len({(r.get("matchedStimulusCore"), r.get("intensityDimension"),
                 r.get("stimulusEffectiveDate"), context_key(r.get("contextBinding"))) for r in rows}) != 1:
            raise ValueError(f"unmatched stimulus metadata in {name}")
        segment_sets = [{s["segmentId"]: s for s in r.get("segmentEstimates", [])} for r in rows]
        if any(set(s) != set(segment_sets[0]) for s in segment_sets[1:]):
            raise ValueError(f"segment definitions differ across {name}")
        scopes = [rows] + [[s[key] for s in segment_sets] for key in sorted(segment_sets[0])]
        for scope in scopes:
            pairs = [{p["sampleUnitId"]: p for p in r["pairedContrasts"]} for r in scope]
            if any(set(p) != set(pairs[0]) for p in pairs[1:]):
                raise ValueError(f"persona samples differ across {name}")
            for level_index, row in enumerate(scope):
                drift, baseline_drift = [], []
                for unit, pair in pairs[level_index].items():
                    reference = pairs[0][unit]
                    if pair["weight"] != reference["weight"] or pair["seed"] != reference["seed"]:
                        raise ValueError(f"persona weights or seeds differ across {name}")
                    base, ref_base = pair.get("inputBaseline"), reference.get("inputBaseline")
                    if (base is None) != (ref_base is None):
                        raise ValueError(f"missing input baseline in {name}")
                    if base is not None and any(abs(base[k] - ref_base[k]) > tolerance for k in choices):
                        raise ValueError(f"input baseline differs across {name}/{unit}")
                    drift.append(sum(abs(pair["controlVector"][k] - reference["controlVector"][k]) for k in choices) / 2)
                    if base is not None:
                        baseline_drift.append(sum(abs(pair["controlVector"][k] - base[k]) for k in choices) / 2)
                row["matchedControlDiagnostics"] = {
                    "referenceIntensity": "ordinary",
                    "meanControlTVFromOrdinary": sum(drift) / len(drift),
                    "maxControlTVFromOrdinary": max(drift),
                    "maxControlTVFromInputBaseline": max(baseline_drift) if baseline_drift else None,
                    "interpretation": "Model-generated no-event controls can drift across calls.",
                }


def apply_monotonic_responses(cases: list[dict[str, Any]], choices: Sequence[str], tolerance: float) -> None:
    groups: dict[str, dict[str, dict[str, Any]]] = {}
    for case in cases:
        if case.get("responseStatus") != "precomputed" or case.get("intensity") == "zero":
            continue
        group = case.get("comparisonGroup")
        if not group or not case.get("intensityDimension") or not case.get("matchedStimulusCore"):
            raise ValueError(f"monotonic adjustment requires matched stimulus metadata: {case['caseId']}")
        level = case.get("intensity")
        if level not in LEVELS or level in groups.setdefault(group, {}):
            raise ValueError(f"invalid or duplicate intensity in {group}")
        groups[group][level] = case

    for group, levels in groups.items():
        if set(levels) != set(LEVELS):
            raise ValueError(f"incomplete matched intensity group {group}")
        rows = [levels[level] for level in LEVELS]
        identity = {(row["matchedStimulusCore"], row["intensityDimension"],
                     row.get("stimulusEffectiveDate"), row.get("eventType"), row.get("family"), context_key(row.get("contextBinding")))
                    for row in rows}
        if len(identity) != 1:
            raise ValueError(f"unmatched stimulus core, date or dimension in {group}")
        signatures = []
        raw, upper = [], []
        for row in rows:
            if row.get("matrix") is not None:
                raise ValueError("cannot adjust a response with a derived transition matrix")
            pairs = row["pairedContrasts"]
            signatures.append(sorted((p["sampleUnitId"], p["weight"], p["seed"]) for p in pairs))
            magnitude = _magnitude(row["meanDelta"])
            raw.append(magnitude)
            max_scale = math.inf
            for pair in pairs:
                for choice in choices:
                    control = pair["controlVector"][choice]
                    delta = pair["delta"][choice]
                    if delta > tolerance:
                        max_scale = min(max_scale, (1 - control) / delta)
                    elif delta < -tolerance:
                        max_scale = min(max_scale, control / -delta)
            # Zero magnitude has no aggregate direction to scale.
            upper.append(0.0 if magnitude <= tolerance else magnitude * max_scale)
        if any(sig != signatures[0] for sig in signatures[1:]):
            raise ValueError(f"persona IDs, weights and seeds must match across {group}")
        fitted = _bounded_isotonic(raw, upper)
        for index, row in enumerate(rows):
            scale = fitted[index] / raw[index] if raw[index] > tolerance else 1.0
            row["rawMeanDelta"] = deepcopy(row["meanDelta"])
            row["rawPairedContrasts"] = deepcopy(row["pairedContrasts"])
            row["rawLowerDelta"] = deepcopy(row["lowerDelta"])
            row["rawUpperDelta"] = deepcopy(row["upperDelta"])
            row["monotonicAdjustment"] = {
                "method": "bounded_isotonic_total_variation",
                "comparisonGroup": group,
                "rawMagnitude": raw[index],
                "constrainedMagnitude": fitted[index],
                "scale": scale,
                "rawGroupMagnitudes": raw,
                "constrainedGroupMagnitudes": fitted,
                "feasibleMagnitudeUpperBound": upper[index] if math.isfinite(upper[index]) else None,
            }
            row["meanDelta"] = {key: value * scale for key, value in row["meanDelta"].items()}
            row["lowerDelta"] = {key: value * scale for key, value in row["lowerDelta"].items()}
            row["upperDelta"] = {key: value * scale for key, value in row["upperDelta"].items()}
            for pair in row["pairedContrasts"]:
                proposed = {key: pair["controlVector"][key] + pair["delta"][key] * scale for key in choices}
                if any(value < -tolerance or value > 1 + tolerance for value in proposed.values()):
                    raise ValueError(f"adjusted vector outside simplex in {group}")
                pair["eventVector"] = {key: min(1.0, max(0.0, value)) for key, value in proposed.items()}
                pair["delta"] = {key: pair["eventVector"][key] - pair["controlVector"][key] for key in choices}
