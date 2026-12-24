"""Combine independently collected context batches without anonymous transfers."""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.impact_context import context_key
from scripts.trajectories.build_impact_precompute import build_precompute_artifact


def merge(paths):
    if not paths:
        raise ValueError("at least one context batch is required")
    batches = []
    for path in map(Path, paths):
        raw = path.read_bytes()
        value = json.loads(raw)
        if value.get("schemaVersion") != 1 or not isinstance(value.get("contextCases"), list) or not value["contextCases"]:
            raise ValueError("each input must be a nonempty context response batch")
        batches.append((path, sha256(raw).hexdigest(), value))
    first = batches[0][2]
    metadata = dict(first["metadata"])
    invariant_fields = ("choiceUniverseVersion", "choiceIds", "shareBasis", "otherChoiceTreatment", "seeds", "promptVersion", "sourceHashes")
    source_cases = first["cases"]
    identities, ids, contexts, provenance = set(), {row["caseId"] for row in source_cases}, [], []
    for path, digest, batch in batches:
        build_precompute_artifact(batch, bootstrap_replicates=2)
        for field in ("studySha256", "privateRecordSha256", "sourcePathSha256"):
            value = batch["metadata"].get(field)
            if not isinstance(value, str) or len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
                raise ValueError(f"context batch requires a valid {field}")
        if not isinstance(batch["metadata"].get("sourceHashes"), dict) or not batch["metadata"]["sourceHashes"]:
            raise ValueError("context batch requires recorded source hashes")
        if any(batch["metadata"].get(field) != metadata.get(field) for field in invariant_fields):
            raise ValueError("context batches have incompatible roster, denominator, treatment or repetition seeds")
        cases = batch.get("cases", [])
        if any(row.get("responseStatus") != "not_applicable" and not str(row.get("caseId", "")).endswith("-zero-illustrative-v1") for row in cases):
            raise ValueError("only constructed zero controls and structural cases may be combined")
        if {row["caseId"] for row in cases} != {row["caseId"] for row in source_cases}:
            raise ValueError("context batches must share the same identity and structural inventory")
        if not batch.get("aaChecks"):
            raise ValueError("each context batch requires identity checks")
        cutoff = date.fromisoformat(batch["metadata"]["dataCutoff"])
        metadata["dataCutoff"] = max(date.fromisoformat(metadata["dataCutoff"]), cutoff).isoformat()
        for item in batch["contextCases"]:
            row = dict(item)
            identity = (row["eventType"], row["intensity"], context_key(row["contextBinding"]))
            if identity in identities:
                raise ValueError("duplicate occurrence context cannot be combined")
            identities.add(identity)
            original_id = row["caseId"]
            if original_id in ids:
                row["caseId"] = original_id + "-" + digest[:12]
            if row["caseId"] in ids:
                raise ValueError("duplicate context case ID")
            ids.add(row["caseId"])
            contexts.append(row)
            provenance.append({"caseId": row["caseId"], "originalCaseId": original_id, "batchSha256": digest,
                               "studySha256": batch["metadata"].get("studySha256"),
                               "privateRecordSha256": batch["metadata"].get("privateRecordSha256"),
                               "modelVersion": batch["metadata"].get("modelVersion"), "dataCutoff": cutoff.isoformat(),
                               "sourcePathSha256": batch["metadata"].get("sourcePathSha256"), "batchFile": str(path),
                               "inputCodeVersion": batch["metadata"].get("inputCodeVersion"),
                               "sourceHashes": batch["metadata"].get("sourceHashes"),
                               "studyDiagnostics": batch.get("studyDiagnostics")})
    metadata["modelVersion"] = ",".join(sorted({str(item["modelVersion"]) for item in provenance}))
    metadata["inputCodeVersion"] = sha256(Path(__file__).read_bytes()).hexdigest()
    metadata["samplingUnitDefinition"] = "each context uses its recorded synthetic convenience sample; samples may overlap"
    metadata["weightingRule"] = "each context retains its own sample weights; no population representativeness claimed"
    metadata["contextBatchProvenance"] = provenance
    for field in ("studySha256", "privateRecordSha256", "sourcePathSha256", "sourceHashes"):
        metadata.pop(field, None)
    metadata["limitations"] = "Context-specific synthetic responses; no voter or causal interpretation. Cross-context samples may overlap."
    return {"schemaVersion": 1, "metadata": metadata, "aaChecks": first["aaChecks"], "cases": source_cases,
            "contextCases": contexts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = merge(args.batch)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(f"Merged {len(result['contextCases'])} distinct context cases: {args.output}")


if __name__ == "__main__":
    main()
