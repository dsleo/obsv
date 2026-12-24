"""Audit raw matched OBSV responses without applying monotonic adjustment."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

TOL = 1e-8
MATERIAL_TV = 0.005  # Half a percentage point of total variation.
LEVELS = ("ordinary", "high", "extreme")


def tv(left, right):
    return sum(abs(left[k] - right[k]) for k in left) / 2


def audit_scope(samples):
    choices = tuple(samples[0]["controlVector"])
    total_weight = sum(s.get("weight", 1) for s in samples)
    delta = {k: sum(s.get("weight", 1) * (s["eventVector"][k] - s["controlVector"][k])
                    for s in samples) / total_weight for k in choices}
    pairs = [tv(s["eventVector"], s["controlVector"]) for s in samples]
    repetitions = [r for s in samples for r in s.get("repetitionSamples", [])]
    run_tv = [tv(r["eventVector"], r["controlVector"]) for r in repetitions]
    return {
        "personas": len(samples),
        "identicalPersonas": sum(v <= TOL for v in pairs),
        "repetitions": len(repetitions),
        "identicalRepetitions": sum(v <= TOL for v in run_tv),
        "aggregateTV": sum(abs(v) for v in delta.values()) / 2,
        "meanPersonaTV": mean(pairs),
        "meanDelta": delta,
    }


def summarize(rows):
    if not rows:
        return {}
    return {
        "scopeCells": len(rows),
        "identicalAggregateCells": sum(r["aggregateTV"] <= TOL for r in rows),
        "materialAggregateCells": sum(r["aggregateTV"] >= MATERIAL_TV for r in rows),
        "meanAggregateTV": mean(r["aggregateTV"] for r in rows),
        "maxAggregateTV": max(r["aggregateTV"] for r in rows),
        "personaPairs": sum(r["personas"] for r in rows),
        "identicalPersonaPairs": sum(r["identicalPersonas"] for r in rows),
        "repetitionPairs": sum(r["repetitions"] for r in rows),
        "identicalRepetitionPairs": sum(r["identicalRepetitions"] for r in rows),
    }


def read_audit(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for cell in [*data["cases"], *data.get("familyCases", []), *data.get("contextCases", [])]:
        if not cell.get("samples") or cell.get("responseStatus") == "not_applicable":
            continue
        parts = cell["caseId"].rsplit("-", 3)
        level = cell.get("intensity") or (parts[1] if len(parts) == 4 else None)
        if level not in LEVELS:
            continue
        group = cell.get("comparisonGroup", parts[0])
        for scope, samples in [("global", cell["samples"])] + [
            (s["segmentId"], s["samples"]) for s in cell.get("segmentEstimates", [])
        ]:
            rows.append({"caseId": cell["caseId"], "group": group, "level": level,
                         "scope": scope, **audit_scope(samples)})
    by_level, by_scope = defaultdict(list), defaultdict(list)
    groups = defaultdict(dict)
    for row in rows:
        by_level[row["level"]].append(row)
        by_scope[row["scope"]].append(row)
        groups[(row["group"], row["scope"])][row["level"]] = row
    violations = []
    for (group, scope), levels in sorted(groups.items()):
        if all(level in levels for level in LEVELS):
            magnitudes = [levels[level]["aggregateTV"] for level in LEVELS]
            if any(a > b + TOL for a, b in zip(magnitudes, magnitudes[1:])):
                violations.append({"group": group, "scope": scope, "rawMagnitudes": magnitudes})
    return {
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "overall": summarize(rows),
        "byIntensity": {k: summarize(v) for k, v in sorted(by_level.items())},
        "byScope": {k: summarize(v) for k, v in sorted(by_scope.items())},
        "monotonicViolations": violations,
        "cells": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {"toleranceTV": TOL, "materialTVThreshold": MATERIAL_TV, "current": read_audit(args.input)}
    if args.previous:
        result["previous"] = read_audit(args.previous)
        result["comparisonCaveat"] = "Prompt, sample, repetitions and stimuli differ across batches."
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
        handle.write("\n")
    print(json.dumps({key: {k: v for k, v in result[key].items() if k != "cells"}
                      for key in ("current", "previous") if key in result}, indent=2))


if __name__ == "__main__":
    main()
