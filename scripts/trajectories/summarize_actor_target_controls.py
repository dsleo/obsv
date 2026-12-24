"""Summarize same-persona actor/target contrasts from a complete private factorial study."""
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import argparse
import json
from scripts.trajectories.summarize_response_controls import summarize


def average_by_persona(calls):
    groups = defaultdict(list)
    for call in calls:
        seen = set()
        for row in call["normalized"]:
            person = row["personaId"]
            if person in seen:
                raise ValueError("Duplicate persona in call")
            seen.add(person)
            if row["ifEvent"].keys() != row["ifNoEvent"].keys():
                raise ValueError("Inconsistent choice universe")
            groups[person].append({k: row["ifEvent"][k] - row["ifNoEvent"][k] for k in row["ifEvent"]})
    if not groups or any(len(rows) != len(calls) for rows in groups.values()):
        raise ValueError("Matched sample differs across repetitions")
    return {person: {k: sum(row[k] for row in rows) / len(rows) for k in rows[0]} for person, rows in groups.items()}


def compare_contrasts(left, right):
    if not left or set(left) != set(right):
        raise ValueError("Matched samples differ across cells")
    keys = set(next(iter(left.values())))
    if any(set(row) != keys for rows in (left, right) for row in rows.values()):
        raise ValueError("Choice universes differ")
    people = sorted(left)
    mean_difference = {key: sum(right[p][key] - left[p][key] for p in people) / len(people) for key in sorted(keys)}
    distances = [sum(abs(right[p][key] - left[p][key]) for key in keys) / 2 for p in people]
    ordered = sorted(distances, reverse=True)
    total = sum(ordered)
    return {"matchedPersonas": len(people), "meanPersonaContrastDifferenceTV": sum(distances) / len(people),
            "meanDifferenceByChoice": mean_difference,
            "largestPersonaContributionFraction": ordered[0] / total if total else None,
            "largestThreePersonasContributionFraction": sum(ordered[:3]) / total if total else None}


def repeated_call_diagnostic(left, right):
    a = {row["personaId"]: row for row in left["normalized"]}
    b = {row["personaId"]: row for row in right["normalized"]}
    if not a or len(a) != len(left["normalized"]) or len(b) != len(right["normalized"]) or set(a) != set(b):
        raise ValueError("Matched samples differ across calls")
    keys = set(next(iter(a.values()))["ifNoEvent"])
    if any(set(row[arm]) != keys for rows in (a, b) for row in rows.values() for arm in ("ifNoEvent", "ifEvent")):
        raise ValueError("Choice universes differ")
    def mean_tv(arm):
        return sum(sum(abs(a[p][arm][key] - b[p][arm][key]) for key in keys) / 2 for p in a) / len(a)
    return {"matchedPersonas": len(a), "noEventMeanPersonaTV": mean_tv("ifNoEvent"),
            "eventMeanPersonaTV": mean_tv("ifEvent"),
            "contrastMeanPersonaTV": compare_contrasts(average_by_persona([left]), average_by_persona([right]))["meanPersonaContrastDifferenceTV"]}


def build(path):
    base = summarize(path)
    records = [json.loads(line) for line in path.read_text().splitlines()]
    controls = records[0]["study"]["controls"]
    groups = defaultdict(dict)
    for cell in controls:
        if cell.get("comparisonGroup"):
            groups[cell["comparisonGroup"]][cell["id"]] = cell
    if not groups:
        raise ValueError("Expected a complete 2x2 actor/target factorial")
    for cells in groups.values():
        if len(cells) != 4 or len({c["actorChoice"] for c in cells.values()}) != 2 or len({c["targetChoice"] for c in cells.values()}) != 2 or len({(c["actorChoice"], c["targetChoice"]) for c in cells.values()}) != 4:
            raise ValueError("Expected a complete 2x2 actor/target factorial")
    cells = {key: value for group in groups.values() for key, value in group.items()}
    grouped = defaultdict(list)
    for row in records:
        if row.get("type") == "call" and row["controlId"] in cells:
            grouped[(row["controlId"], row["armOrder"])].append(row)
    comparisons = []
    for (left_id, left), (right_id, right) in combinations(sorted(cells.items()), 2):
        if left["comparisonGroup"] != right["comparisonGroup"]:
            continue
        same_actor = left["actorChoice"] == right["actorChoice"]
        same_target = left["targetChoice"] == right["targetChoice"]
        if same_actor == same_target:
            continue
        for order in ("control_first", "event_first"):
            a, b = grouped[(left_id, order)], grouped[(right_id, order)]
            if not a or not b:
                raise ValueError(f"Missing shared arm order for {left_id}, {right_id}")
            comparisons.append({"comparisonGroup": left["comparisonGroup"], "varied": "target" if same_actor else "actor", "leftCase": left_id, "rightCase": right_id,
                                "armOrder": order, "leftCalls": len(a), "rightCalls": len(b),
                                **compare_contrasts(average_by_persona(a), average_by_persona(b))})
    base["factorialCells"] = [{"caseId": c["id"], "comparisonGroup": c["comparisonGroup"], "actorChoice": c["actorChoice"], "targetChoice": c["targetChoice"]} for c in cells.values()]
    base["matchedFactorialComparisons"] = comparisons
    base["withinOrderRepeatedCalls"] = [
        {"caseId": case, "armOrder": order, "repetitions": [left["repetition"], right["repetition"]],
         **repeated_call_diagnostic(left, right)}
        for (case, order), calls in sorted(grouped.items()) for left, right in combinations(calls, 2)
    ]
    target_diagnostics = []
    for (case, order), calls in sorted(grouped.items()):
        target = cells[case]["targetChoice"]
        for call in calls:
            changes = [row["ifEvent"][target] - row["ifNoEvent"][target] for row in call["normalized"]]
            raw = call["captures"][0]["rawResponses"]
            if len(raw) != len(changes):
                raise ValueError("Raw and normalized sample sizes differ")
            magnitude = sum(abs(change) for change in changes)
            target_diagnostics.append({"caseId": case, "armOrder": order, "repetition": call["repetition"],
                                       "targetChoice": target, "meanTargetDelta": sum(changes) / len(changes),
                                       "rawMeanTargetDelta": sum(row["ifEvent"][target] - row["ifNoEvent"][target] for row in raw) / len(raw),
                                       "rawMeanNoEventSum": sum(row["noEvent"]["rawSum"] for row in call["normalizationDiagnostics"]) / len(raw),
                                       "rawMeanEventSum": sum(row["event"]["rawSum"] for row in call["normalizationDiagnostics"]) / len(raw),
                                       "nonzeroPersonaCount": sum(abs(change) > 1e-8 for change in changes),
                                       "largestAbsoluteTargetContributionFraction": max(map(abs, changes)) / magnitude if magnitude else None,
                                       "maxNormalizationChange": max(max(row["noEvent"]["maxNormalizationChange"], row["event"]["maxNormalizationChange"]) for row in call["normalizationDiagnostics"])})
    base["targetResponseDiagnostics"] = target_diagnostics
    base["limitations"].extend(["Names change while the factual vignette is otherwise held constant; plausible political beliefs and asymmetric reactions are not controlled away.",
        "Within each arm order, repeated responses are averaged per fixed persona before cells are compared; this is descriptive, not an independent-sample test.",
        "No candidate-specific response is transferred to another candidate or inserted into the impact library."])
    return base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.input)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(result, target, ensure_ascii=False, indent=2)
        target.write("\n")
    print(json.dumps({"status": result["status"], "comparisons": len(result["matchedFactorialComparisons"]), "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
