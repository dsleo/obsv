"""Build an immutable impact artifact from paired offline response records.

No model is called here. The runner validates an already collected paired batch,
keeps its joint outcomes intact, computes sample-unit uncertainty, and emits
optional transition diagnostics only when every prior-choice row is represented.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
import random
from typing import Any, Mapping, Sequence

from scripts.trajectories.impact_library import DEFAULT_MANIFEST, load_manifest, validate_manifest
from scripts.trajectories.ontology import EVENT_FAMILIES, STRUCTURAL_EVENT_TYPES
from scripts.trajectories.monotonic_response import add_matched_control_diagnostics, apply_monotonic_responses
from scripts.trajectories.impact_context import context_key


_METADATA_FIELDS = {
    "modelVersion", "promptVersion", "inputCodeVersion", "choiceUniverseVersion",
    "choiceIds", "shareBasis", "samplingUnitDefinition", "seeds",
    "weightingRule", "dataCutoff",
}
_EPSILON = 1e-10
_TRANSFER_ONLY_TYPES = STRUCTURAL_EVENT_TYPES


def build_precompute_artifact(
    batch: Mapping[str, Any],
    *,
    manifest: Mapping[str, Any] | None = None,
    bootstrap_replicates: int = 500,
    seed: int = 0,
    tolerance: float = _EPSILON,
    monotonic: bool = False,
) -> dict[str, Any]:
    """Validate paired synthetic responses and emit a versioned offline artifact."""
    if batch.get("schemaVersion") != 1:
        raise ValueError("unsupported paired batch schemaVersion")
    if bootstrap_replicates < 2:
        raise ValueError("bootstrap_replicates must be at least two")
    if not math.isfinite(float(tolerance)) or tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")
    source_manifest = manifest or load_manifest()
    validate_manifest(source_manifest)
    library_by_id = {row["caseId"]: row for row in source_manifest["cases"]}
    metadata = batch.get("metadata")
    if not isinstance(metadata, Mapping) or _METADATA_FIELDS - metadata.keys():
        raise ValueError(f"batch metadata is missing: {sorted(_METADATA_FIELDS - set(metadata or {}))}")
    if metadata["shareBasis"] not in {"registered_voters", "valid_votes"}:
        raise ValueError("shareBasis must declare registered_voters or valid_votes")
    if metadata["shareBasis"] != "registered_voters":
        raise ValueError("impact matrices must use a registered-voter denominator")
    if any(not isinstance(metadata[field], str) or not metadata[field].strip()
           for field in _METADATA_FIELDS - {"choiceIds", "seeds", "shareBasis"}):
        raise ValueError("all version, sampling, weighting, and cutoff metadata must be explicit")
    choices = tuple(metadata["choiceIds"])
    if not choices or len(set(choices)) != len(choices) or not {"abstention", "other"}.issubset(choices):
        raise ValueError("choiceIds must be unique and include abstention and other")
    # The manifest freezes the stimulus inventory, not an election's candidate
    # roster. The paired batch supplies its own complete, versioned choice
    # universe; the runtime then checks it against each scenario baseline.
    if not metadata["choiceUniverseVersion"].strip():
        raise ValueError("paired batch must declare its frozen choice universe")
    if not isinstance(metadata["seeds"], list) or not metadata["seeds"] or any(type(value) is not int for value in metadata["seeds"]):
        raise ValueError("metadata.seeds must be a non-empty list of frozen integer seeds")

    aa_checks = batch.get("aaChecks")
    if not isinstance(aa_checks, list) or not aa_checks:
        raise ValueError("at least one A/A check is required")
    aa_results = [_validate_aa(row, choices, tolerance) for row in aa_checks]
    cases = batch.get("cases")
    if not isinstance(cases, list):
        raise ValueError("batch cases must be a list")
    family_cases = batch.get("familyCases", [])
    if not isinstance(family_cases, list):
        raise ValueError("familyCases must be a list when provided")
    context_cases = batch.get("contextCases", [])
    if not isinstance(context_cases, list):
        raise ValueError("contextCases must be a list when provided")
    case_specs = dict(library_by_id)
    for cell in context_cases:
        if not isinstance(cell, Mapping):
            raise ValueError("each context case must be an object")
        case_id, event_type, intensity = cell.get("caseId"), cell.get("eventType"), cell.get("intensity")
        if not isinstance(case_id, str) or not case_id or case_id in case_specs:
            raise ValueError(f"context case has an invalid or duplicate caseId: {case_id!r}")
        if event_type in _TRANSFER_ONLY_TYPES or event_type not in EVENT_FAMILIES or intensity not in {"ordinary", "high", "extreme"}:
            raise ValueError(f"context case {case_id} has an invalid nonstructural type or intensity")
        if context_key(cell.get("contextBinding")) is None:
            raise ValueError(f"context case {case_id} requires a reviewed actor/target binding")
        reference = next(row for row in library_by_id.values() if row["eventType"] == event_type and row["intensity"] == intensity)
        case_specs[case_id] = {**reference, "caseId": case_id, "scopeLevel": "event_type"}
    seen_family_cells: set[tuple[object, ...]] = set()
    valid_families = set(EVENT_FAMILIES.values())
    for cell in family_cases:
        if not isinstance(cell, Mapping):
            raise ValueError("each family case must be an object")
        case_id, family, intensity, stimulus = (
            cell.get("caseId"), cell.get("family"), cell.get("intensity"), cell.get("stimulus")
        )
        if not isinstance(case_id, str) or not case_id or case_id in case_specs:
            raise ValueError(f"family case has an invalid or duplicate caseId: {case_id!r}")
        if family not in valid_families or intensity not in {"zero", "ordinary", "high", "extreme"}:
            raise ValueError(f"family case {case_id} has an invalid family or intensity")
        if not isinstance(stimulus, str) or not stimulus.strip():
            raise ValueError(f"family case {case_id} requires a frozen stimulus description")
        identity = (family, intensity, context_key(cell.get("contextBinding")))
        if identity in seen_family_cells:
            raise ValueError(f"duplicate family/intensity case: {identity}")
        seen_family_cells.add(identity)
        case_specs[case_id] = {
            "caseId": case_id, "eventType": None, "family": family, "subtype": None,
            "intensity": intensity, "intensityCriteria": cell.get("intensityCriteria"),
            "stimulus": stimulus, "scopeLevel": "family",
        }
    case_ids: set[str] = set()
    rng = random.Random(seed)
    artifact_cases: list[dict[str, Any]] = []
    for cell in [*cases, *family_cases, *context_cases]:
        if not isinstance(cell, Mapping):
            raise ValueError("each batch case must be an object")
        case_id = cell.get("caseId")
        if case_id not in case_specs:
            raise ValueError(f"paired batch references unknown type or family case: {case_id!r}")
        if case_id in case_ids:
            raise ValueError(f"duplicate paired case: {case_id}")
        case_ids.add(case_id)
        if cell.get("choiceUniverseVersion", metadata["choiceUniverseVersion"]) != metadata["choiceUniverseVersion"]:
            raise ValueError(f"choice universe mismatch in case {case_id}")
        spec = case_specs[case_id]
        binding = cell.get("contextBinding")
        context_key(binding)
        if cell.get("responseStatus") == "not_applicable":
            if (spec.get("scopeLevel", "event_type") != "event_type"
                    or spec.get("eventType") not in _TRANSFER_ONLY_TYPES
                    or not isinstance(cell.get("reason"), str) or not cell["reason"].strip()):
                raise ValueError(f"only structural transfer-only cells may be explicitly not_applicable: {case_id}")
            if cell.get("samples") not in (None, []):
                raise ValueError(f"not_applicable cell {case_id} must not contain persuasive response samples")
            artifact_cases.append({
                "caseId": case_id,
                "eventType": spec["eventType"], "family": spec["family"],
                "subtype": spec["subtype"], "intensity": spec["intensity"],
                "intensityCriteria": spec["intensityCriteria"], "stimulus": spec["stimulus"],
                "scopeLevel": spec.get("scopeLevel", "event_type"),
                "choiceUniverseVersion": metadata["choiceUniverseVersion"],
                "responseStatus": "not_applicable", "notApplicableReason": cell["reason"],
                "matrixStatus": "separate_transfer_matrix", "evidenceGrade": None,
                "sampleCount": 0, "independentUnit": metadata["samplingUnitDefinition"],
                "pairedContrasts": [], "meanDelta": None, "lowerDelta": None,
                "upperDelta": None, "matrix": None, "matrixBasis": None,
                "matrixRows": {}, "missingPriorChoiceRows": list(choices),
            })
            continue
        samples = cell.get("samples")
        if not isinstance(samples, list) or not samples:
            raise ValueError(f"paired case {case_id} must have at least one sample unit")
        vectors, transitions = _validate_samples(case_id, samples, choices, metadata["seeds"], tolerance)
        stimulus = cell.get("stimulus", spec["stimulus"])
        if spec.get("intensity") != "zero":
            if (not isinstance(stimulus, str) or len(stimulus.strip()) < 100
                    or cell.get("stimulusSourceKind") not in {"source_event", "analyst_scenario"}
                    or not isinstance(cell.get("stimulusSourceReference"), str)
                    or len(cell["stimulusSourceReference"].strip()) < 8
                    or not isinstance(cell.get("stimulusRationale"), str)
                    or len(cell["stimulusRationale"].strip()) < 20):
                raise ValueError(f"non-zero response case {case_id} requires concrete stimulus and source provenance")
        elif not isinstance(stimulus, str):
            raise ValueError(f"control case {case_id} requires a stimulus label")
        deltas = [{choice: item["eventVector"][choice] - item["controlVector"][choice]
                   for choice in choices} for item in vectors]
        if spec.get("intensity") == "zero" and any(value != 0 for delta in deltas for value in delta.values()):
            raise ValueError(f"zero-intensity response case {case_id} must contain only identity pairs")
        mean = _weighted_mean(deltas, [item["weight"] for item in vectors], choices)
        lower, upper = _bootstrap_interval(
            deltas, [item["weight"] for item in vectors], choices,
            replicates=bootstrap_replicates, rng=rng,
        )
        matrix, row_diagnostics, missing_rows = _transition_matrix(
            transitions, choices, bootstrap_replicates=bootstrap_replicates, rng=rng,
        )
        artifact_cases.append({
            "caseId": case_id,
            "eventType": spec["eventType"],
            "family": spec["family"],
            "subtype": spec["subtype"],
            "intensity": spec["intensity"],
            "intensityCriteria": spec["intensityCriteria"],
            "stimulus": stimulus,
            "stimulusSourceKind": cell.get("stimulusSourceKind"),
            "stimulusSourceReference": cell.get("stimulusSourceReference"),
            "stimulusRationale": cell.get("stimulusRationale"),
            "stimulusEffectiveDate": cell.get("stimulusEffectiveDate"),
            "comparisonGroup": cell.get("comparisonGroup"),
            "intensityDimension": cell.get("intensityDimension"),
            "matchedStimulusCore": cell.get("matchedStimulusCore"),
            **({"contextBinding": dict(binding)} if binding is not None else {}),
            "scopeLevel": spec.get("scopeLevel", "event_type"),
            "choiceUniverseVersion": metadata["choiceUniverseVersion"],
            # Aggregate event-vs-control deltas are the ordinary-event runtime
            # response. Transition matrices are optional diagnostics and are
            # reserved for separately sourced withdrawal evidence.
            "responseStatus": "precomputed",
            "matrixStatus": "precomputed" if matrix is not None else "not_derived",
            "evidenceGrade": "synthetic_scenario",
            "sampleCount": len(vectors),
            "independentUnit": metadata["samplingUnitDefinition"],
            "pairedContrasts": [
                {
                    "sampleUnitId": item["sampleUnitId"],
                    "seed": item["seed"],
                    "weight": item["weight"],
                    **({"inputBaseline": item["inputBaseline"]} if "inputBaseline" in item else {}),
                    "controlVector": item["controlVector"],
                    "eventVector": item["eventVector"],
                    "delta": delta,
                }
                for item, delta in zip(vectors, deltas, strict=True)
            ],
            "meanDelta": mean,
            "lowerDelta": lower,
            "upperDelta": upper,
            "matrix": matrix,
            "matrixBasis": "paired synthetic prior-choice destination transitions" if matrix else None,
            "matrixRows": row_diagnostics,
            "missingPriorChoiceRows": missing_rows,
        })

        case_output = artifact_cases[-1]
        case_output["repetitionDiagnostics"] = _repetition_diagnostics(
            samples, choices, metadata["seeds"], tolerance,
        )
        segment_inputs = cell.get("segmentEstimates", [])
        if not isinstance(segment_inputs, list):
            raise ValueError(f"segmentEstimates must be an array in {case_id}")
        segment_outputs = []
        seen_segments: set[str] = set()
        for segment in segment_inputs:
            if not isinstance(segment, Mapping):
                raise ValueError(f"invalid segment in {case_id}")
            segment_id = segment.get("segmentId")
            if not isinstance(segment_id, str) or not segment_id or segment_id in seen_segments:
                raise ValueError(f"invalid or duplicate segment in {case_id}")
            seen_segments.add(segment_id)
            segment_samples = segment.get("samples")
            if not isinstance(segment_samples, list) or not segment_samples:
                raise ValueError(f"missing segment samples in {case_id}/{segment_id}")
            pairs, _ = _validate_samples(f"{case_id}/{segment_id}", segment_samples, choices, metadata["seeds"], tolerance)
            differences = [{key: pair["eventVector"][key] - pair["controlVector"][key] for key in choices} for pair in pairs]
            weights = [pair["weight"] for pair in pairs]
            lo, hi = _bootstrap_interval(differences, weights, choices, replicates=bootstrap_replicates, rng=rng)
            segment_outputs.append({
                "segmentId": segment_id, "name": segment.get("name"), "filter": segment.get("filter"),
                "matchedCount": segment.get("matchedCount"), "sampleCount": len(pairs),
                "meanDelta": _weighted_mean(differences, weights, choices), "lowerDelta": lo, "upperDelta": hi,
                "pairedContrasts": [{**pair, "delta": delta} for pair, delta in zip(pairs, differences)],
                "repetitionDiagnostics": _repetition_diagnostics(segment_samples, choices, metadata["seeds"], tolerance),
            })
        case_output["segmentEstimates"] = segment_outputs

    missing_cases = sorted(set(library_by_id) - case_ids)
    for case_id in missing_cases:
        cell = library_by_id[case_id]
        artifact_cases.append({
            "caseId": case_id,
            "eventType": cell["eventType"],
            "family": cell["family"],
            "subtype": cell["subtype"],
            "intensity": cell["intensity"],
            "intensityCriteria": cell["intensityCriteria"],
            "stimulus": cell["stimulus"],
            "scopeLevel": "event_type",
            "choiceUniverseVersion": metadata["choiceUniverseVersion"],
            "responseStatus": "missing",
            "matrixStatus": "not_derived",
            "evidenceGrade": None,
            "sampleCount": 0,
            "independentUnit": metadata["samplingUnitDefinition"],
            "pairedContrasts": [],
            "meanDelta": None,
            "lowerDelta": None,
            "upperDelta": None,
            "matrix": None,
            "matrixBasis": None,
            "matrixRows": {},
            "missingPriorChoiceRows": list(choices),
        })
    seen_context_cells = set()
    for cell in artifact_cases:
        identity = (cell["scopeLevel"], cell.get("eventType") or cell.get("family"), cell["intensity"], context_key(cell.get("contextBinding")))
        if identity in seen_context_cells:
            raise ValueError(f"duplicate impact context for {identity}")
        seen_context_cells.add(identity)
    add_matched_control_diagnostics(artifact_cases, choices, tolerance)
    if monotonic:
        apply_monotonic_responses(artifact_cases, choices, tolerance)
        segment_groups: dict[str, list[dict[str, Any]]] = {}
        for case in artifact_cases:
            for segment in case.get("segmentEstimates", []):
                # Apply the same adjustment independently within each segment.
                overlay = {**case, **segment, "matrix": None}
                segment_groups.setdefault(segment["segmentId"], []).append(overlay)
                segment["_adjustedCase"] = overlay
        for rows in segment_groups.values():
            apply_monotonic_responses(rows, choices, tolerance)
        for case in artifact_cases:
            for segment in case.get("segmentEstimates", []):
                adjusted = segment.pop("_adjustedCase")
                for key in ("meanDelta", "lowerDelta", "upperDelta", "pairedContrasts",
                            "rawMeanDelta", "rawPairedContrasts", "rawLowerDelta", "rawUpperDelta",
                            "monotonicAdjustment"):
                    segment[key] = adjusted[key]
    artifact_cases.sort(key=lambda case: case["caseId"])
    input_hash = _hash_json(batch)
    code_root = Path(__file__).resolve().parent
    implementation_hashes = {
        filename: sha256((code_root / filename).read_bytes()).hexdigest()
        for filename in (
            "build_impact_precompute.py",
            "impact_context.py",
            "monotonic_response.py",
            "impact_library.py",
            "opinion_transition.py",
            "ontology.py",
        )
    }
    runner_hash = implementation_hashes["build_impact_precompute.py"]
    implementation_hash = _hash_json(implementation_hashes)
    manifest_hash = _hash_json(source_manifest)
    python_version = platform.python_version()
    version_material = {
        "libraryVersion": source_manifest.get("libraryVersion", "impact-library"),
        "pairedBatchSha256": input_hash,
        "runnerSha256": runner_hash,
        "implementationSha256": implementation_hash,
        "manifestSha256": manifest_hash,
        "monotonicResponse": monotonic,
        "bootstrapReplicates": bootstrap_replicates,
        "bootstrapSeed": seed,
        "validationTolerance": tolerance,
        "pythonVersion": python_version,
    }
    artifact_version = (
        f"{version_material['libraryVersion']}-precompute-{_hash_json(version_material)}"
    )
    available_cells = {
        (case["scopeLevel"], case.get("eventType") if case["scopeLevel"] == "event_type" else case.get("family"), case["intensity"])
        for case in artifact_cases if case["responseStatus"] in {"precomputed", "not_applicable"}
    }
    missing_hierarchy_cells = sorted(
        f"{event_type}:{intensity}"
        for event_type, family in EVENT_FAMILIES.items()
        for intensity in ("zero", "ordinary", "high", "extreme")
        if (("event_type", event_type, intensity) not in available_cells
            and ("family", family, intensity) not in available_cells)
    )
    artifact = {
        "schemaVersion": 2,
        "artifactVersion": artifact_version,
        "evidenceGrade": "synthetic_scenario",
        "purpose": "ontology-type and intensity keyed paired aggregate impact precompute; model-generated scenario inputs, not voter estimates or causal effects",
        "choiceUniverseVersion": metadata["choiceUniverseVersion"],
        "shareBasis": "registered_voters",
        "responseAdjustment": "bounded_isotonic_total_variation" if monotonic else "none",
        "metadata": dict(metadata),
        "hashes": {
            "pairedBatchSha256": input_hash,
            "runnerSha256": runner_hash,
            "implementationSha256": implementation_hash,
            "implementationSourceHashes": implementation_hashes,
            "manifestSha256": manifest_hash,
        },
        "runtime": {"pythonVersion": python_version},
        "aAValidation": {
            "checkCount": len(aa_results),
            "allIdenticalArms": True,
            "checks": aa_results,
        },
        "bootstrap": {
            "unit": "sampleUnitId",
            "replicates": bootstrap_replicates,
            "seed": seed,
            "validationTolerance": tolerance,
            "weightingRule": metadata["weightingRule"],
        },
        "coverage": {
            "manifestCaseCount": len(library_by_id),
            "familyCaseCount": len(family_cases),
            "contextCaseCount": len(context_cases),
            "requiredOntologyIntensityCellCount": len(EVENT_FAMILIES) * 4,
            "coveredOntologyIntensityCellCount": len(EVENT_FAMILIES) * 4 - len(missing_hierarchy_cells),
            "missingOntologyIntensityCells": missing_hierarchy_cells,
            "runtimeReady": not missing_hierarchy_cells,
            "contextCoverage": "not_established_by_type_intensity_coverage",
            "releaseReady": False,
            "releaseBlockers": ["synthetic_model_responses_are_not_validated_voter_effects"],
            "interpretation": "type/intensity inventory coverage only; generated events also require exact reviewed actor/target context; not validated or forecast-ready",
            "casesWithPairedContrasts": sum(case["responseStatus"] == "precomputed" for case in artifact_cases),
            "casesWithPrecomputedAggregateDelta": sum(case["meanDelta"] is not None for case in artifact_cases),
            "casesWithExecutableMatrix": sum(case["matrix"] is not None for case in artifact_cases),
            "casesWithOnlyAggregateContrasts": sum(case["responseStatus"] == "precomputed" and case["matrix"] is None for case in artifact_cases),
            "casesMissingFromBatch": missing_cases,
            "familyCasesWithPairedContrasts": sum(
                case["scopeLevel"] == "family" and case["responseStatus"] == "precomputed"
                for case in artifact_cases
            ),
            "structuralTransferOnlyCellCount": sum(
                case["responseStatus"] == "not_applicable" for case in artifact_cases
            ),
        },
        "cases": artifact_cases,
    }
    return artifact


def _validate_aa(row: Mapping[str, Any], choices: Sequence[str], tolerance: float) -> dict[str, Any]:
    if not isinstance(row, Mapping) or not row.get("caseId") or not row.get("sampleUnitId"):
        raise ValueError("each A/A check requires caseId and sampleUnitId")
    left = _share_vector(row.get("armA"), choices, f"A/A armA {row['sampleUnitId']}", tolerance)
    right = _share_vector(row.get("armB"), choices, f"A/A armB {row['sampleUnitId']}", tolerance)
    differences = {choice: left[choice] - right[choice] for choice in choices}
    if any(abs(value) > tolerance for value in differences.values()):
        raise ValueError(f"A/A arms differ for sample unit {row['sampleUnitId']}")
    return {"caseId": row["caseId"], "sampleUnitId": row["sampleUnitId"], "maxAbsoluteDifference": max(map(abs, differences.values()), default=0.0)}


def _repetition_diagnostics(
    samples: Sequence[Mapping[str, Any]], choices: Sequence[str], seeds: Sequence[int], tolerance: float,
) -> dict[str, Any] | None:
    if not any("repetitionSamples" in row for row in samples):
        return None  # Older frozen batches contain only averaged vectors.
    by_seed: dict[int, list[dict[str, float]]] = {seed: [] for seed in seeds}
    weights: list[float] = []
    for row in samples:
        repetitions = row.get("repetitionSamples")
        if not isinstance(repetitions, list) or len(repetitions) != len(seeds):
            raise ValueError("each persona must retain every declared repetition")
        seen: set[int] = set()
        controls, events = [], []
        for rep in repetitions:
            seed = rep.get("seed")
            if type(seed) is not int or seed not in by_seed or seed in seen:
                raise ValueError("invalid or duplicate repetition seed")
            seen.add(seed)
            control = _share_vector(rep.get("controlVector"), choices, "repetition control", tolerance)
            event = _share_vector(rep.get("eventVector"), choices, "repetition event", tolerance)
            controls.append(control)
            events.append(event)
            by_seed[seed].append({key: event[key] - control[key] for key in choices})
        for arm, vectors in (("controlVector", controls), ("eventVector", events)):
            for key in choices:
                if abs(sum(v[key] for v in vectors) / len(vectors) - row[arm][key]) > max(tolerance, 1e-8):
                    raise ValueError("persona average does not match stored repetitions")
        weights.append(float(row.get("weight", 1)))
    return {
        "unit": "repetition_within_fixed_persona_sample",
        "runMeanDeltas": {str(seed): _weighted_mean(vectors, weights, choices)
                          for seed, vectors in by_seed.items()},
    }


def _validate_samples(
    case_id: str, samples: Sequence[Mapping[str, Any]], choices: Sequence[str],
    declared_seeds: Sequence[int], tolerance: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    seen: set[str] = set()
    vectors: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []
    for row in samples:
        if not isinstance(row, Mapping):
            raise ValueError(f"sample in {case_id} must be an object")
        unit = row.get("sampleUnitId")
        if not isinstance(unit, str) or not unit or unit in seen:
            raise ValueError(f"sampleUnitId must be unique and non-empty in {case_id}")
        seen.add(unit)
        control = _share_vector(row.get("controlVector"), choices, f"controlVector {case_id}/{unit}", tolerance)
        event = _share_vector(row.get("eventVector"), choices, f"eventVector {case_id}/{unit}", tolerance)
        weight = row.get("weight", 1.0)
        if not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight <= 0:
            raise ValueError(f"weight must be finite and positive in {case_id}/{unit}")
        seed = row.get("seed")
        if type(seed) is not int:
            raise ValueError(f"seed must be an integer in {case_id}/{unit}")
        if seed not in declared_seeds:
            raise ValueError(f"sample seed was not declared in the frozen batch metadata: {case_id}/{unit}")
        item = {"sampleUnitId": unit, "seed": seed, "weight": float(weight),
                "controlVector": control, "eventVector": event}
        if "inputBaseline" in row:
            item["inputBaseline"] = _share_vector(row["inputBaseline"], choices, f"input baseline {case_id}/{unit}", tolerance)
        vectors.append(item)
        prior = row.get("priorChoice")
        event_destination = row.get("eventDestination")
        control_destination = row.get("controlDestination")
        if prior is not None or event_destination is not None or control_destination is not None:
            if prior not in choices or event_destination not in choices or control_destination not in choices:
                raise ValueError(f"transition rows require valid priorChoice and both destinations in {case_id}/{unit}")
            transitions.append({
                "sampleUnitId": unit, "priorChoice": prior,
                "eventDestination": event_destination,
                "controlDestination": control_destination,
                "weight": float(weight),
            })
    if len(seen) != len(samples):
        raise ValueError(f"duplicate sample units in {case_id}")
    return vectors, transitions


def _transition_matrix(
    transitions: Sequence[Mapping[str, Any]], choices: Sequence[str], *,
    bootstrap_replicates: int, rng: random.Random,
) -> tuple[dict[str, dict[str, float]] | None, dict[str, Any], list[str]]:
    by_prior: dict[str, list[Mapping[str, Any]]] = {choice: [] for choice in choices}
    for transition in transitions:
        by_prior[transition["priorChoice"]].append(transition)
    missing = [choice for choice, rows in by_prior.items() if not rows]
    if missing:
        return None, {}, missing
    matrix: dict[str, dict[str, float]] = {}
    diagnostics: dict[str, Any] = {}
    for prior, rows in by_prior.items():
        total_weight = math.fsum(row["weight"] for row in rows)
        squared_weight = math.fsum(row["weight"] ** 2 for row in rows)
        ess = total_weight**2 / squared_weight
        row_shares = {
            choice: math.fsum(row["weight"] for row in rows if row["eventDestination"] == choice) / total_weight
            for choice in choices
        }
        matrix[prior] = row_shares
        bootstrap_rows = []
        for _ in range(bootstrap_replicates):
            sample = [rows[rng.randrange(len(rows))] for _ in rows]
            sample_weight = math.fsum(row["weight"] for row in sample)
            bootstrap_rows.append({
                choice: math.fsum(row["weight"] for row in sample if row["eventDestination"] == choice) / sample_weight
                for choice in choices
            })
        diagnostics[prior] = {
            "sampleCount": len(rows),
            "effectiveSampleSize": ess,
            "controlDestinationCounts": {
                choice: sum(row["controlDestination"] == choice for row in rows) for choice in choices
            },
            "eventDestinationShares": row_shares,
            "destinationIntervals": {
                choice: {
                    "lower": _quantile([row[choice] for row in bootstrap_rows], 0.05),
                    "upper": _quantile([row[choice] for row in bootstrap_rows], 0.95),
                }
                for choice in choices
            },
        }
    return matrix, diagnostics, []


def _share_vector(value: Any, choices: Sequence[str], label: str, tolerance: float) -> dict[str, float]:
    if not isinstance(value, Mapping) or set(value) != set(choices):
        raise ValueError(f"{label} must contain exactly the frozen choice universe")
    result: dict[str, float] = {}
    for choice in choices:
        raw = value[choice]
        if not isinstance(raw, (int, float)) or not math.isfinite(raw) or raw < 0 or raw > 1:
            raise ValueError(f"{label}[{choice!r}] must be finite and in [0, 1]")
        result[choice] = float(raw)
    if abs(math.fsum(result.values()) - 1.0) > tolerance:
        raise ValueError(f"{label} must sum to one")
    return result


def _weighted_mean(vectors: Sequence[Mapping[str, float]], weights: Sequence[float], choices: Sequence[str]) -> dict[str, float]:
    total = math.fsum(weights)
    return {choice: math.fsum(vector[choice] * weight for vector, weight in zip(vectors, weights, strict=True)) / total
            for choice in choices}


def _bootstrap_interval(
    vectors: Sequence[Mapping[str, float]], weights: Sequence[float], choices: Sequence[str], *,
    replicates: int, rng: random.Random,
) -> tuple[dict[str, float], dict[str, float]]:
    samples = []
    for _ in range(replicates):
        indices = [rng.randrange(len(vectors)) for _ in vectors]
        samples.append(_weighted_mean([vectors[index] for index in indices],
                                      [weights[index] for index in indices], choices))
    return (
        {choice: _quantile([sample[choice] for sample in samples], 0.05) for choice in choices},
        {choice: _quantile([sample[choice] for sample in samples], 0.95) for choice in choices},
    )


def _quantile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    low, high = math.floor(position), math.ceil(position)
    if low == high:
        return ordered[low]
    fraction = position - low
    return ordered[low] * (1 - fraction) + ordered[high] * fraction


def _hash_json(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Frozen paired-response batch JSON")
    parser.add_argument("--output", type=Path, required=True, help="New immutable artifact JSON path")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--bootstrap-replicates", type=int, default=500)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--monotonic", action="store_true", help="Constrain matched intensity response magnitudes")
    args = parser.parse_args()
    batch = json.loads(args.input.read_text(encoding="utf-8"))
    artifact = build_precompute_artifact(
        batch, manifest=load_manifest(args.manifest),
        bootstrap_replicates=args.bootstrap_replicates, seed=args.seed, monotonic=args.monotonic,
    )
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite immutable artifact: {args.output}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(artifact, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(artifact["coverage"], ensure_ascii=False))


if __name__ == "__main__":
    main()
