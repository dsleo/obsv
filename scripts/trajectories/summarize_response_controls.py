"""Export only aggregate diagnostics from a complete private response-control pilot."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json


def summarize(path):
    data = path.read_bytes()
    records = [json.loads(line) for line in data.splitlines()]
    if not records or records[0].get("type") != "study" or records[-1].get("type") != "complete":
        raise ValueError("An incomplete control run cannot be summarized")
    study = records[0]
    calls = [r for r in records if r.get("type") == "call"]
    tasks = study["taskOrder"]
    actual = Counter((c["controlId"], c["repetition"], c["copy"], c["armOrder"]) for c in calls)
    expected = Counter((t["id"], t["repetition"], t["copy"], t["armOrder"]) for t in tasks)
    if actual != expected or any(n != 1 for n in actual.values()):
        raise ValueError("Call inventory does not match the frozen study")
    aa = [r for r in records if r.get("type") == "independent_aa_summary"]
    positive = [r for r in records if r.get("type") == "positive_control_summary"]
    expected_aa = sum(c["kind"] == "independent_aa" for c in study["study"]["controls"]) * study["study"]["repetitions"]
    expected_positive = sum(c["kind"] == "positive_control" for c in study["study"]["controls"]) * study["study"]["repetitions"]
    if len(aa) != expected_aa or len(positive) != expected_positive:
        raise ValueError("Incomplete control summaries")
    diagnostics = [row for call in calls for row in call["normalizationDiagnostics"]]
    return {
        "schemaVersion": 1, "status": "descriptive_only_no_acceptance_decision", "studyId": study["study"]["studyId"],
        "studySha256": study["studySha256"], "privateRecordSha256": sha256(data).hexdigest(),
        "sampleSize": study["study"]["sampleSize"], "repetitions": study["study"]["repetitions"],
        "requestCount": len(calls), "requestedModel": study["requestedModel"],
        "resolvedModels": sorted({c["captures"][0]["diagnostics"].get("resolvedModel") or "unreported" for c in calls}),
        "independentAA": [{key: row[key] for key in ("controlId", "repetition", "pairs", "identicalPairs", "meanTotalVariation")} for row in aa],
        "positiveControls": [{key: row[key] for key in ("controlId", "repetition", "targetChoice", "meanDelta", "meanTotalVariation")} for row in positive],
        "normalization": {"personaCallCount": len(diagnostics), "rawIdenticalPairs": sum(row["rawIdentical"] for row in diagnostics),
                          "normalizedIdenticalPairs": sum(row["normalizedIdentical"] for row in diagnostics),
                          "personaCallsChangedByNormalization": sum(max(row["noEvent"]["maxNormalizationChange"], row["event"]["maxNormalizationChange"]) > 1e-8 for row in diagnostics)},
        "limitations": ["Synthetic convenience sample; results are neither voter observations nor causal effects.",
                        "Descriptive pilot with no prespecified numerical acceptance thresholds.",
                        "Independent A/A compares two no-event outputs per matched prompt, not independent samples of voters.",
                        "Private source contains persona prompts and must not be published."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = summarize(args.input)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(result, target, ensure_ascii=False, indent=2)
        target.write("\n")
    print(json.dumps({"status": result["status"], "requestCount": result["requestCount"], "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
