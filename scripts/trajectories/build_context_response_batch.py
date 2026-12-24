"""Convert a completed private control study into a path-bound synthetic batch."""
from __future__ import annotations

import argparse
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.trajectories.impact_context import context_key, event_context_key
from scripts.trajectories.impact_library import load_manifest
from scripts.trajectories.ontology import STRUCTURAL_EVENT_TYPES
from scripts.trajectories.scenario_sensitivity_2027 import load_path
from scripts.trajectories.summarize_response_controls import summarize


def validate_independent_controls(records, study, summary):
    calls = [row for row in records if row.get("type") == "call" and row.get("kind") == "independent_aa"]
    reported = {(row["controlId"], row["repetition"]): row for row in summary["independentAA"]}
    expected = {(control["id"], repetition) for control in study["controls"] if control["kind"] == "independent_aa"
                for repetition in range(study["repetitions"])}
    if not expected or set(reported) != expected or len(reported) != len(summary["independentAA"]):
        raise ValueError("independent control summaries are incomplete or duplicated")
    for key in expected:
        pair = [row for row in calls if (row["controlId"], row["repetition"]) == key]
        if len(pair) != 2 or {row["copy"] for row in pair} != {0, 1}:
            raise ValueError("independent A/A control requires two separate calls")
        captures = [row["captures"][0] for row in pair if len(row.get("captures", [])) == 1]
        if (len(captures) != 2 or captures[0]["user"] != captures[1]["user"] or captures[0]["system"] != captures[1]["system"]
                or not captures[0]["diagnostics"].get("responseId") or not captures[1]["diagnostics"].get("responseId")
                or captures[0]["diagnostics"]["responseId"] == captures[1]["diagnostics"]["responseId"]):
            raise ValueError("independent A/A calls must have identical prompts and distinct response IDs")
        groups = [{row["personaId"]: row for row in call["normalized"]} for call in pair]
        if (any(len(group) != study["sampleSize"] or len(group) != len(call["normalized"]) for group, call in zip(groups, pair))
                or set(groups[0]) != set(groups[1])):
            raise ValueError("independent A/A persona samples do not match")
        distances = []
        for persona in groups[0]:
            left, right = groups[0][persona]["ifNoEvent"], groups[1][persona]["ifNoEvent"]
            if set(left) != set(right):
                raise ValueError("independent A/A choice universes differ")
            distances.append(sum(abs(left[choice] - right[choice]) for choice in left) / 2)
        expected_row = reported[key]
        if (expected_row["pairs"] != len(distances)
                or expected_row["identicalPairs"] != sum(distance <= 1e-8 for distance in distances)
                or abs(expected_row["meanTotalVariation"] - sum(distances) / len(distances)) > 1e-10):
            raise ValueError("independent A/A summary does not match the recorded calls")


def build(private_path: Path, study_path: Path, source_path: Path, control_id: str):
    private_path, study_path, source_path = Path(private_path), Path(study_path), Path(source_path)
    summary = summarize(private_path)  # Reject interrupted and incomplete studies.
    study_bytes = study_path.read_bytes()
    study = json.loads(study_bytes)
    if sha256(study_bytes).hexdigest() != summary["studySha256"]:
        raise ValueError("frozen study does not match the collected private record")
    records = [json.loads(line) for line in private_path.read_bytes().splitlines()]
    if records[0]["study"] != study:
        raise ValueError("recorded study differs from the frozen study")
    validate_independent_controls(records, study, summary)
    controls = [row for row in study["controls"] if row["id"] == control_id and row["kind"] == "positive_control"]
    if len(controls) != 1:
        raise ValueError("control_id must identify one collected context scenario")
    control = controls[0]
    context = control.get("eventContext")
    if not isinstance(context, dict) or not isinstance(context.get("contextBinding"), dict):
        raise ValueError("study must freeze an explicit event context before collection")
    encoded = json.dumps({key: context[key] for key in ("eventType", "intensity", "occurrenceId", "contextBinding")},
                         ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if encoded not in control["description"]:
        raise ValueError("exact event context must appear in the collected stimulus")
    source, source_hash = load_path(source_path)
    if context.get("pathSha256") != source_hash:
        raise ValueError("frozen study does not match the source path")
    matching = [event for event in source["eventPath"] if event["occurrenceId"] == context.get("occurrenceId")]
    if len(matching) != 1:
        raise ValueError("context occurrence must occur once in the frozen path")
    event = matching[0]
    if (context.get("eventType") != event["eventType"] or context.get("intensity") != event.get("impactIntensity")
            or context_key(context["contextBinding"]) != event_context_key(event["actors"], event["targets"], event["details"], event["weekIndex"], event["eventDate"], event["subjectId"])):
        raise ValueError("study context does not match the frozen event")
    if event["eventType"] in STRUCTURAL_EVENT_TYPES or event.get("impactIntensity") not in {"ordinary", "high", "extreme"}:
        raise ValueError("context must be a nonzero-intensity ordinary event")
    parse = lambda value: datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parse(context["contextBinding"]["reviewedAt"]) > parse(records[0]["createdAt"]):
        raise ValueError("context review must precede collection")
    calls = [row for row in records if row.get("type") == "call" and row.get("controlId") == control_id]
    if len(calls) != study["repetitions"]:
        raise ValueError("context calls do not match declared repetitions")
    for call in calls:
        captures = call.get("captures", [])
        if len(captures) != 1:
            raise ValueError("each call must have one captured prompt")
        prompt = json.loads(captures[0]["user"])["evenement"]
        if prompt != {"titre": control["title"], "description": control["description"]}:
            raise ValueError("captured event prompt differs from the frozen stimulus")
    choices = list(source["baseline"]["shares"])
    response_choices = set(choices) - {"other"}
    for call in calls:
        raw_rows = call["captures"][0].get("rawResponses", [])
        raw_by_id = {row["personaId"]: row for row in raw_rows}
        if len(raw_by_id) != len(raw_rows) or set(raw_by_id) != {row["personaId"] for row in call["normalized"]}:
            raise ValueError("captured raw and normalized persona IDs do not agree")
        for normalized in call["normalized"]:
            raw = raw_by_id[normalized["personaId"]]
            for arm in ("ifNoEvent", "ifEvent"):
                values = raw[arm]
                if set(values) != response_choices or set(normalized[arm]) != response_choices:
                    raise ValueError("captured response roster differs from the frozen roster")
                if any(type(value) not in {int, float} or not math.isfinite(value) for value in values.values()):
                    raise ValueError("captured response contains invalid values")
                total = sum(max(0.0, value) for value in values.values()) or 1.0
                if any(abs(max(0.0, values[key]) / total - normalized[arm][key]) > 1e-10 for key in response_choices):
                    raise ValueError("normalized response does not match captured raw response")
    def vector(value):
        if set(value) != set(choices) - {"other"}:
            raise ValueError("response choices differ from the frozen roster")
        return {key: 0.0 if key == "other" else value[key] for key in choices}
    ordered = sorted(calls, key=lambda row: row["repetition"])
    if [row["repetition"] for row in ordered] != list(range(study["repetitions"])):
        raise ValueError("context repetitions are incomplete or duplicated")
    by_run = [{row["personaId"]: row for row in call["normalized"]} for call in ordered]
    ids = set(by_run[0])
    if len(ids) != study["sampleSize"] or any(set(run) != ids or len(call["normalized"]) != len(ids) for run, call in zip(by_run, ordered)):
        raise ValueError("matched persona samples changed across repetitions")
    samples = []
    for persona in sorted(ids):
        reps = [{"seed": index, "controlVector": vector(run[persona]["ifNoEvent"]),
                 "eventVector": vector(run[persona]["ifEvent"])} for index, run in enumerate(by_run)]
        average = lambda arm: {key: sum(row[arm][key] for row in reps) / len(reps) for key in choices}
        samples.append({"sampleUnitId": sha256((summary["studySha256"] + ":" + persona).encode()).hexdigest(),
                        "seed": 0, "weight": 1, "controlVector": average("controlVector"),
                        "eventVector": average("eventVector"), "repetitionSamples": reps})
    controls_samples = [{"sampleUnitId": row["sampleUnitId"], "seed": 0, "weight": 1,
                         "controlVector": row["controlVector"], "eventVector": row["controlVector"]} for row in samples]
    cases = []
    for spec in load_manifest()["cases"]:
        if spec["eventType"] in STRUCTURAL_EVENT_TYPES:
            cases.append({"caseId": spec["caseId"], "responseStatus": "not_applicable",
                          "reason": "Roster changes use the separate structural transition.", "samples": []})
        elif spec["intensity"] == "zero":
            cases.append({"caseId": spec["caseId"], "samples": controls_samples})
    models = summary["resolvedModels"]
    completed = parse(records[-1]["completedAt"]).astimezone(ZoneInfo("Europe/Paris")).date().isoformat()
    return {"schemaVersion": 1, "metadata": {
                "modelVersion": ",".join(models), "promptVersion": "matched-paired-response-control-v1",
                "inputCodeVersion": sha256(Path(__file__).read_bytes()).hexdigest(),
                "choiceUniverseVersion": source["choiceUniverseVersion"], "choiceIds": choices,
                "shareBasis": "registered_voters", "samplingUnitDefinition": "synthetic convenience persona averaged over paired calls; not a voter sample",
                "seeds": list(range(study["repetitions"])), "weightingRule": "equal synthetic persona weights, not nationally representative",
                "dataCutoff": completed,
                "otherChoiceTreatment": "unmodeled_other_fixed_zero; represented population scaling is an explicit scenario assumption",
                "studySha256": summary["studySha256"], "sourcePathSha256": source_hash,
                "privateRecordSha256": summary["privateRecordSha256"], "sourceHashes": records[0]["sourceHashes"],
                "limitations": "Synthetic response, one event and one convenience sample; not an observed voter effect or forecast."},
            "aaChecks": [{"caseId": "constructed-identity-control", "sampleUnitId": controls_samples[0]["sampleUnitId"],
                          "armA": controls_samples[0]["controlVector"], "armB": controls_samples[0]["eventVector"]}],
            "cases": cases,
            "contextCases": [{"caseId": control_id, "eventType": event["eventType"], "intensity": event["impactIntensity"],
                              "contextBinding": context["contextBinding"], "stimulus": control["description"],
                              "stimulusSourceKind": "analyst_scenario", "stimulusSourceReference": str(study_path),
                              "stimulusRationale": context["contextBinding"]["rationale"], "stimulusEffectiveDate": study["asOf"],
                              "samples": samples}],
            "studyDiagnostics": {"independentAA": summary["independentAA"], "normalization": summary["normalization"]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-record", type=Path, required=True)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--control-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    batch = build(args.private_record, args.study, args.path, args.control_id)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(batch, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(f"Wrote synthetic context batch: {args.output}")


if __name__ == "__main__":
    main()
