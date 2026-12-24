"""Offline event-effect table from stored stateful-panel responses. No model calls.

Effects are shares of registered voters at full reach and gain 1, summed by role
(actor, target, rivals, abstention) so they apply to any roster. Exploratory: the
source events are few, synthetic and from very few seeds; this is not a measured
voter effect.

The impact library is deliberately not a source: its stimuli name no candidate, so
actor and target are undefined. The 2022 responses are not a source either: they
have no intensity and no abstention, and are kept for evaluation.

The explorer path files are gitignored, so rebuilding needs a checkout that has them.
"""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import statistics

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "data/trajectories/runs"
TABLE = ROOT / "configs/trajectories/event-effect-table-v1.json"
ENSEMBLE = RUNS / "fr-2027-two-round-exploratory-v2/paths.jsonl.gz"
ROLES = ("actor", "target", "rivals", "abstention")
NON_CANDIDATES = ("abstention", "other")
SHRINKAGE_K = 5  # a cell with 5 events is pulled halfway to its type's pooled value
MAX_SHIFT = 0.03  # assumption: one call never moves any share by more than 3 points


def role_delta(delta: dict, actors: list, targets: list) -> dict:
    out = dict.fromkeys(ROLES, 0.0)
    for choice, value in delta.items():
        role = ("abstention" if choice == "abstention" else "actor" if choice in actors
                else "target" if choice in targets else "rivals")
        out[role] += value
    return out


def read_observations(paths: list[Path]) -> tuple[list[dict], list[dict]]:
    """One observation per distinct event; reruns of the same event are averaged."""
    events: dict[str, list[dict]] = {}
    inputs = []
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            record = json.load(stream)
        used = 0
        for event in record.get("selected", record).get("eventTrace") or []:
            response = event.get("response") or {}
            step = response.get("transition") or {}
            exposure = step.get("exposure")
            # Zero intensity is a declared identity, not a response; partial reach samples other personas.
            if (response.get("basis") != "stateful_obsv_panel" or not exposure
                    or event["impactIntensity"] == "zero" or min(exposure.values()) < 0.99):
                continue
            mixing = min(1.0, step.get("impactGain", 1.0))  # stored delta is linear in this
            if mixing <= 0:
                continue
            key = json.dumps([record.get("seed"), event["weekIndex"], event["eventType"], event["impactIntensity"],
                              event["actors"], event["targets"], event["details"]], sort_keys=True)
            events.setdefault(key, []).append({
                "type": event["eventType"], "intensity": event["impactIntensity"],
                "source": str(path.parent.relative_to(ROOT)),
                "roles": role_delta({c: v / mixing for c, v in step["delta"].items()}, event["actors"], event["targets"])})
            used += 1
        if used:
            inputs.append({"path": str(path.relative_to(ROOT)), "sha256": sha256(path.read_bytes()).hexdigest(),
                           "responses": used})
    observations = [{"type": runs[0]["type"], "intensity": runs[0]["intensity"],
                     "sources": sorted({r["source"] for r in runs}),
                     "roles": {role: statistics.fmean(r["roles"][role] for r in runs) for role in ROLES}}
                    for _, runs in sorted(events.items())]
    return observations, inputs


def summarize_cell(rows: list[dict], prior: dict, k: float) -> dict:
    n = len(rows)
    raw = {r: statistics.fmean(row["roles"][r] for row in rows) for r in ROLES}
    mean = {r: (n * raw[r] + k * prior[r]) / (n + k) for r in ROLES}
    # Dividing by n+k also shrinks the spread of sparse cells towards zero.
    spread = {r: math.sqrt(sum((row["roles"][r] - mean[r]) ** 2 for row in rows) / (n + k)) for r in ROLES}
    return {"n": n, "mean": mean, "spread": spread, "rawMean": raw,
            "sources": sorted({s for row in rows for s in row["sources"]})}


def build_table(observations: list[dict], inputs: list[dict], k: float = SHRINKAGE_K) -> dict:
    zero = dict.fromkeys(ROLES, 0.0)
    types, cells = {}, {}
    for event_type in sorted({o["type"] for o in observations}):
        rows = [o for o in observations if o["type"] == event_type]
        types[event_type] = summarize_cell(rows, zero, k)
        cells[event_type] = {
            level: summarize_cell([o for o in rows if o["intensity"] == level], types[event_type]["mean"], k)
            for level in sorted({o["intensity"] for o in rows})}
    return {"schemaVersion": 1, "status": "exploratory_not_validated", "releaseReady": False,
            "units": "registered-voter share, full reach, gain 1; apply_effects multiplies by gain",
            "shrinkageK": k, "maxShift": MAX_SHIFT, "distinctEvents": len(observations),
            "types": types, "cells": cells, "inputs": inputs}


def lookup(table: dict, event: dict) -> dict | None:
    """Cell for the event; intensity None means the type pooled over intensities."""
    if event.get("intensity") is None:
        return table["types"].get(event["type"])
    return table["cells"].get(event["type"], {}).get(event["intensity"])


def unknown_events(events: list[dict], table: dict) -> dict[str, int]:
    """Events apply_effects ignores for lack of data, counted by type|intensity."""
    return dict(Counter(f'{e["type"]}|{e.get("intensity")}' for e in events
                        if e.get("intensity") != "zero" and lookup(table, e) is None))


def apply_effects(shares: dict, events: list[dict], table: dict, rng: random.Random | None, gain: float = 0.5) -> dict:
    """New shares after the events; `shares` is not modified. rng=None applies mean effects only.

    The cumulative move of any one share is capped at table["maxShift"] per call, so
    pass a whole path in one call for the cap to bound the campaign.
    """
    current = dict(shares)
    for event in events:
        cell = None if event.get("intensity") == "zero" else lookup(table, event)
        if cell is None:
            continue
        live = [c for c, v in current.items() if v > 0 and c not in NON_CANDIDATES]
        groups = {"actor": [c for c in live if c in event.get("actors", ())]}
        groups["target"] = [c for c in live if c in event.get("targets", ()) and c not in groups["actor"]]
        groups["rivals"] = [c for c in live if c not in groups["actor"] and c not in groups["target"]]
        groups["abstention"] = ["abstention"]
        # Rivals (else abstention) absorb the balance, including the mass of any absent role.
        sink = "rivals" if groups["rivals"] else "abstention"
        moves = {r: gain * (cell["mean"][r] + (rng.gauss(0, cell["spread"][r]) if rng else 0.0))
                 for r in ROLES if r != sink and groups[r]}
        moves[sink] = -sum(moves.values())
        change = {}
        for role, move in moves.items():
            total = sum(current[c] for c in groups[role])
            for choice in groups[role]:
                change[choice] = move * (current[choice] / total if total > 0 else 1 / len(groups[role]))
        # Shrink the whole transfer rather than clip it, so the total stays one.
        scale = min([1.0] + [current[c] / -d for c, d in change.items() if d < 0])
        for choice, value in change.items():
            current[choice] = max(0.0, current[choice] + scale * value)
    largest = max((abs(current[c] - shares[c]) for c in shares), default=0.0)
    if largest > table["maxShift"]:
        keep = table["maxShift"] / largest
        current = {c: shares[c] + keep * (current[c] - shares[c]) for c in shares}
    return current


def accumulation(table: dict, paths_file: Path = ENSEMBLE, gain: float = 0.5, seed: int = 1) -> dict:
    """Size of the accumulated effect over the stored ensemble's event paths.

    Those records dropped intensity, so it is redrawn from the generator policy weights.
    """
    from scripts.trajectories.policy_2027 import INTENSITY_WEIGHTS

    levels, weights = zip(*INTENSITY_WEIGHTS)
    rng = random.Random(seed)
    uncapped = {**table, "maxShift": 1.0}
    with gzip.open(paths_file, "rt", encoding="utf-8") as stream:
        paths = [json.loads(line) for line in stream]
    result = {"paths": len(paths), "eventsPerPath": statistics.fmean(len(p["events"]) for p in paths)}
    events = [[{**e, "intensity": rng.choices(levels, weights)[0]} for e in p["events"]] for p in paths]
    flat = [e for path in events for e in path]
    result["shareWithoutData"] = sum(unknown_events(flat, table).values()) / len(flat)
    result["shareZeroIntensity"] = sum(e["intensity"] == "zero" for e in flat) / len(flat)
    for label, noise in (("meanOnly", False), ("withSpread", True)):
        largest, abstention = [], []
        for path, path_events in zip(paths, events):
            start = path["weeks"][-1]["shares"]
            end = apply_effects(start, path_events, uncapped, random.Random(path["seed"]) if noise else None, gain)
            largest.append(100 * max(abs(end[c] - start[c]) for c in start))
            abstention.append(100 * (end["abstention"] - start["abstention"]))
        largest.sort()
        result[label] = {"uncappedLargestShiftPoints": {"median": statistics.median(largest),
                             "p95": largest[int(0.95 * len(largest)) - 1], "max": largest[-1]},
                         "meanAbstentionShiftPoints": statistics.fmean(abstention),
                         "shareOfPathsCapped": sum(v > 100 * table["maxShift"] for v in largest) / len(largest)}
    return result


def evaluate_2022(table: dict, gain: float = 0.5) -> dict:
    """Score the table on the 2022 events whose type is already annotated in the repo.

    Intensity is not annotated, so the type-level pooled cell is used.
    """
    from scripts.trajectories.backtest_2022_events import ABSTENTION, POLLS, ROSTER, observed, slug
    from datetime import date

    summary = json.loads((ROOT / "data/trajectories/historical/backtest-2022-v4/summary.json").read_text())
    annotations = json.loads((ROOT / "data/trajectories/historical/events/annotations/occurrences.json").read_text())
    annotations = annotations if isinstance(annotations, list) else annotations["occurrences"]
    polls = json.loads(POLLS.read_text())["sondages"]
    scored = [e for e in summary["events"] if e.get("observed")]
    squared = {"noChange": [], "simulationAtGain": [], "table": []}
    typed = []
    for event in scored:
        same_day = [a for a in annotations if a["occurred"]["startDate"] == event["date"]]
        actors = {slug(c) for c in event["actors"]}
        match = [a for a in same_day if set(a["actorIds"]) == actors] or (same_day if not actors else [])
        if len(match) != 1:
            continue
        before = observed(polls, date.fromisoformat(event["date"]))["before"]
        total = sum(before.values())
        start = {slug(c): (1 - ABSTENTION) * before[c] / total for c in ROSTER} | {"abstention": ABSTENTION, "other": 0.0}
        item = {"type": match[0]["mapping"]["eventType"], "intensity": None,
                "actors": match[0]["actorIds"], "targets": match[0]["targetIds"]}
        end = apply_effects(start, [item], table, None, gain)
        valid = {c: 100 * end[slug(c)] / sum(end[slug(x)] for x in ROSTER) for c in ROSTER}
        for c in ROSTER:
            truth = event["observed"][c]
            squared["noChange"].append(truth ** 2)
            squared["simulationAtGain"].append((truth - gain * event["predictedFullReach"][c]) ** 2)
            squared["table"].append((truth - (valid[c] - 100 * before[c] / total)) ** 2)
        typed.append({"date": event["date"], "type": item["type"], "hasData": lookup(table, item) is not None,
                      "largestTablePoints": max(abs(valid[c] - 100 * before[c] / total) for c in ROSTER)})
    return {"scoredEvents": len(scored), "typedEvents": len(typed),
            "typedEventsWithData": sum(t["hasData"] for t in typed),
            "mse": {k: statistics.fmean(v) for k, v in squared.items()}, "events": typed}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TABLE)
    parser.add_argument("--report-only", action="store_true", help="evaluate the existing table without rebuilding it")
    args = parser.parse_args()
    if not args.report_only:
        observations, inputs = read_observations(sorted(RUNS.glob("**/path-*.json.gz")))
        if not observations:
            raise SystemExit("no stateful full-reach responses found; path files are local-only")
        args.output.write_text(json.dumps(build_table(observations, inputs), indent=1) + "\n")
        print(f"Wrote {args.output}: {len(observations)} distinct events from {len(inputs)} files")
    table = json.loads(args.output.read_text())
    report = {"evaluation2022": evaluate_2022(table)}
    if ENSEMBLE.exists():
        report["accumulation"] = accumulation(table)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
