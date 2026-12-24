"""Summarize synthetic paired responses without interpreting them as voter evidence."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path


def audit_batch(batch):
    rows = []
    levels = Counter()
    for case in [*batch["cases"], *batch.get("familyCases", []), *batch.get("contextCases", [])]:
        samples = case.get("samples", [])
        if not samples or not case.get("stimulus"):
            continue
        deltas = [{c: sample["eventVector"][c] - sample["controlVector"][c]
                   for c in sample["controlVector"]} for sample in samples]
        magnitudes = [math.fsum(abs(v) for v in delta.values()) / 2 for delta in deltas]
        weights = [float(sample.get("weight", 1)) for sample in samples]
        if any(not math.isfinite(weight) or weight <= 0 for weight in weights):
            raise ValueError(f"case {case['caseId']} has invalid sample weights")
        total_weight = math.fsum(weights)
        mean = {c: math.fsum(weight * delta[c] for weight, delta in zip(weights, deltas, strict=True)) / total_weight for c in deltas[0]}
        magnitude = math.fsum(abs(v) for v in mean.values()) / 2
        nonzero = sum(value > 1e-8 for value in magnitudes)
        levels["modeledCells"] += 1
        levels["nonzeroMeanCells" if magnitude > 1e-8 else "identityMeanCells"] += 1
        levels["nonzeroPairedUnits"] += nonzero
        levels["pairedUnits"] += len(samples)
        rows.append({"caseId": case["caseId"], "pairedUnits": len(samples),
                     "nonzeroPairedUnits": nonzero, "meanMovedShare": magnitude,
                     "largestAbsoluteMeanDelta": max(abs(v) for v in mean.values())})
    canonical = json.dumps(batch, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return {"label": "Synthetic response diagnostics. No empirical effect validation.",
              "batchCanonicalSha256": sha256(canonical.encode()).hexdigest(),
              "identityTolerance": 1e-8, "counts": dict(levels), "cells": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    batch = json.loads(args.batch.read_text(encoding="utf-8"))
    result = audit_batch(batch)
    with args.output.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result["counts"], indent=2))


if __name__ == "__main__":
    main()
