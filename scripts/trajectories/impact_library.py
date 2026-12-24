"""Load and validate the versioned offline opinion impact-case library.

The library contains explicit scenario matrices, not event likelihoods or
empirical effect estimates. Runtime selection remains an analyst action.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any, Mapping

from scripts.trajectories.ontology import EVENT_FAMILIES, EventType
from scripts.trajectories.opinion_transition import validate_matrix

DEFAULT_MANIFEST = Path(__file__).resolve().parents[2] / "data/trajectories/impact-library/manifest-v1.json"
_REQUIRED_FIELDS = {
    "caseId", "ontologyVersion", "eventType", "family", "subtype", "intensity",
    "intensityCriteria", "actorRoles", "targetRoles", "direction", "audience",
    "exposureBasis", "choiceUniverseVersion", "stimulus", "basis",
    "generatorAvailability", "responseStatus", "evidenceGrade", "provenance",
    "matrixPreset", "matrix", "selectedByDefault",
}
_STRUCTURAL_WITHDRAWALS = {"withdrawal", "withdrawal_with_endorsement", "disqualification"}
_REQUIRED_LEVELS = {"zero", "ordinary", "high", "extreme"}
_ALLOWED_RESPONSE_STATUSES = {"precomputed", "assumption_only", "missing", "not_applicable"}
_ALLOWED_GENERATOR_AVAILABILITY = {"emittable", "supported_supplied_path", "research_only"}


@dataclass(frozen=True, slots=True)
class ImpactCoverage:
    ontology_type_count: int
    family_count: int
    case_count: int
    excluded_combination_count: int
    zero_control_count: int
    ordinary_matrix_count: int
    stress_matrix_count: int
    structural_neutral_count: int
    structural_stress_count: int
    empirical_case_count: int
    precomputed_contrast_count: int
    assumption_only_matrix_count: int
    missing_matrix_cases: tuple[str, ...]
    missing_executable_cases: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        schema_complete = not self.missing_matrix_cases and not self.missing_executable_cases
        runtime_ready = schema_complete and self.precomputed_contrast_count == self.case_count
        return {
            "ontologyTypeCount": self.ontology_type_count,
            "eventFamilyCount": self.family_count,
            "caseCount": self.case_count,
            "excludedCombinationCount": self.excluded_combination_count,
            "zeroControlCount": self.zero_control_count,
            "ordinaryMatrixCount": self.ordinary_matrix_count,
            "stressMatrixCount": self.stress_matrix_count,
            "structuralNeutralCount": self.structural_neutral_count,
            "structuralStressCount": self.structural_stress_count,
            "empiricalCaseCount": self.empirical_case_count,
            "precomputedContrastCount": self.precomputed_contrast_count,
            "assumptionOnlyNumericMatrixCount": self.assumption_only_matrix_count,
            "missingMatrixCases": list(self.missing_matrix_cases),
            "missingExecutableCases": list(self.missing_executable_cases),
            "schemaComplete": schema_complete,
            "runtimeReady": runtime_ready,
            "releaseReady": runtime_ready,
        }


def load_manifest(path: str | Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as source:
        value = json.load(source)
    if not isinstance(value, dict):
        raise ValueError("impact manifest must be a JSON object")
    return value


def validate_manifest(manifest: Mapping[str, Any]) -> ImpactCoverage:
    if manifest.get("schemaVersion") != 1:
        raise ValueError("unsupported impact manifest schemaVersion")
    cases = manifest.get("cases")
    if not isinstance(cases, list):
        raise ValueError("impact manifest cases must be a list")
    expected_types = {event.value for event in EventType}
    listed_types = set(manifest.get("ontologyTypes", []))
    if listed_types != expected_types:
        missing = sorted(expected_types - listed_types)
        extra = sorted(listed_types - expected_types)
        raise ValueError(f"ontology type inventory mismatch; missing={missing}, extra={extra}")
    exclusions = manifest.get("coverageExclusions")
    if not isinstance(exclusions, list):
        raise ValueError("coverageExclusions must document omitted role/context combinations")
    exclusion_ids: set[str] = set()
    for exclusion in exclusions:
        if not isinstance(exclusion, dict) or not exclusion.get("combinationId") or not exclusion.get("reason"):
            raise ValueError("each coverage exclusion requires combinationId and reason")
        if exclusion["combinationId"] in exclusion_ids:
            raise ValueError(f"duplicate coverage exclusion: {exclusion['combinationId']}")
        exclusion_ids.add(exclusion["combinationId"])
        if exclusion.get("responseStatus") not in _ALLOWED_RESPONSE_STATUSES:
            raise ValueError(f"invalid exclusion response status: {exclusion['combinationId']}")

    ids: set[str] = set()
    by_type: dict[str, set[str]] = {}
    cases_by_type_and_level: dict[tuple[str, str], dict[str, Any]] = {}
    zero = ordinary = stress = structural_neutral = structural_stress = empirical = 0
    precomputed = assumption_matrices = 0
    missing: list[str] = []
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("each impact case must be an object")
        absent = _REQUIRED_FIELDS - case.keys()
        if absent:
            raise ValueError(f"case missing fields: {', '.join(sorted(absent))}")
        case_id = case["caseId"]
        event_type = case["eventType"]
        level = case["intensity"]
        if not isinstance(case_id, str) or not case_id or case_id in ids:
            raise ValueError(f"invalid or duplicate caseId: {case_id!r}")
        ids.add(case_id)
        if event_type not in expected_types:
            raise ValueError(f"unknown ontology eventType in {case_id}: {event_type!r}")
        if level not in _REQUIRED_LEVELS:
            raise ValueError(f"unknown intensity level in {case_id}: {level!r}")
        if case["family"] != EVENT_FAMILIES[event_type]:
            raise ValueError(f"event family differs from ontology for {case_id}")
        if case["responseStatus"] not in _ALLOWED_RESPONSE_STATUSES:
            raise ValueError(f"unknown response status in {case_id}")
        if case["generatorAvailability"] not in _ALLOWED_GENERATOR_AVAILABILITY:
            raise ValueError(f"unknown generator availability in {case_id}")
        if case["selectedByDefault"] is not False:
            raise ValueError(f"impact cases must not be selected automatically: {case_id}")
        by_type.setdefault(event_type, set()).add(level)
        cases_by_type_and_level[(event_type, level)] = case
        if case["responseStatus"] == "precomputed":
            precomputed += 1
            if case["evidenceGrade"] != "synthetic_scenario":
                raise ValueError(f"precomputed case must be graded synthetic_scenario: {case_id}")
        if case["evidenceGrade"] in {"descriptive_transition", "adjusted_association", "event_attributable"}:
            empirical += 1
        elif case["evidenceGrade"] == "synthetic_scenario":
            if case["provenance"].get("kind") != "synthetic_model_batch":
                raise ValueError(f"synthetic case requires synthetic batch provenance: {case_id}")
        elif case["evidenceGrade"] != "illustrative":
            raise ValueError(f"unknown evidence grade in {case_id}: {case['evidenceGrade']!r}")

        matrix = case.get("matrix")
        if case["responseStatus"] in {"precomputed", "assumption_only"}:
            if not isinstance(matrix, dict):
                missing.append(case_id)
            else:
                _validate_matrix(case_id, matrix, manifest["choiceUniverse"], float(manifest["matrixContract"]["rowSumTolerance"]))
                if event_type in _STRUCTURAL_WITHDRAWALS:
                    _validate_withdrawal_matrix(case_id, matrix, manifest["choiceUniverse"]["choiceIds"])
                if case["responseStatus"] == "assumption_only":
                    assumption_matrices += 1
        elif matrix is not None:
            raise ValueError(f"a non-executable case cannot carry a runtime matrix: {case_id}")
        if case["responseStatus"] == "not_applicable" and not case.get("notApplicableReason"):
            raise ValueError(f"not_applicable case requires notApplicableReason: {case_id}")

        if level == "zero":
            zero += 1
            if event_type in _STRUCTURAL_WITHDRAWALS:
                if matrix is None or case["matrixPreset"] != "zero_persuasion_plus_neutral_withdrawal":
                    raise ValueError(f"structural zero control must retain the neutral withdrawal row: {case_id}")
            elif matrix is None or not _is_identity(matrix, manifest["choiceUniverse"]["choiceIds"]):
                raise ValueError(f"zero control must have an identity matrix: {case_id}")
        if level == "ordinary" and event_type not in _STRUCTURAL_WITHDRAWALS and matrix is not None:
            ordinary += 1
        if level in {"high", "extreme"} and matrix is not None:
            stress += 1
        if event_type in _STRUCTURAL_WITHDRAWALS and matrix is not None:
            if level == "ordinary" and case["matrixPreset"] == "neutral_proportional_default":
                structural_neutral += 1
            if level in {"high", "extreme"}:
                structural_stress += 1

    missing_executable: list[str] = []
    for event_type in sorted(expected_types):
        if by_type.get(event_type, set()) != _REQUIRED_LEVELS:
            missing_levels = sorted(_REQUIRED_LEVELS - by_type.get(event_type, set()))
            raise ValueError(f"case intensity coverage missing for {event_type}: {missing_levels}")
        event_cases = {
            level: cases_by_type_and_level[(event_type, level)]
            for level in _REQUIRED_LEVELS
        }
        if all(case["generatorAvailability"] == "research_only" for case in event_cases.values()):
            continue

        structural = event_type in _STRUCTURAL_WITHDRAWALS
        ordinary_case = event_cases["ordinary"]
        ordinary_executable = (
            ordinary_case["responseStatus"] in {"precomputed", "assumption_only"}
            and isinstance(ordinary_case.get("matrix"), dict)
        )
        if structural:
            ordinary_executable = ordinary_executable and ordinary_case["matrixPreset"] == "neutral_proportional_default"
        if not ordinary_executable:
            missing_executable.append(ordinary_case["caseId"])

        stress_cases = [event_cases["high"], event_cases["extreme"]]
        stress_executable = any(
            case["responseStatus"] in {"precomputed", "assumption_only"}
            and isinstance(case.get("matrix"), dict)
            for case in stress_cases
        )
        documented_not_applicable = all(
            case["responseStatus"] == "not_applicable" and bool(case.get("notApplicableReason"))
            for case in stress_cases
        )
        if not stress_executable and not documented_not_applicable:
            missing_executable.extend(case["caseId"] for case in stress_cases)
    expected_count = len(expected_types) * len(_REQUIRED_LEVELS)
    if len(cases) != expected_count:
        raise ValueError(f"expected {expected_count} event/intensity cells, found {len(cases)}")
    return ImpactCoverage(
        ontology_type_count=len(expected_types),
        family_count=len({case["family"] for case in cases}), case_count=len(cases),
        excluded_combination_count=len(exclusions),
        zero_control_count=zero, ordinary_matrix_count=ordinary,
        stress_matrix_count=stress, structural_neutral_count=structural_neutral,
        structural_stress_count=structural_stress, empirical_case_count=empirical,
        precomputed_contrast_count=precomputed, assumption_only_matrix_count=assumption_matrices,
        missing_matrix_cases=tuple(sorted(missing)),
        missing_executable_cases=tuple(sorted(set(missing_executable))),
    )


def _validate_matrix(case_id: str, matrix: Mapping[str, Any], universe: Mapping[str, Any], tolerance: float) -> None:
    choices = universe.get("choiceIds")
    if not isinstance(choices, list) or set(matrix) != set(choices):
        raise ValueError(f"matrix rows do not match choice universe in {case_id}")
    if set(universe.get("baselineShares", {})) != set(choices):
        raise ValueError("choice-universe baseline shares do not match choiceIds")
    for source in choices:
        row = matrix[source]
        if not isinstance(row, dict) or set(row) != set(choices):
            raise ValueError(f"matrix destinations do not match choice universe for {case_id}/{source}")
        values = [row[destination] for destination in choices]
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 for value in values):
            raise ValueError(f"matrix has invalid numeric value in {case_id}/{source}")
        if abs(sum(values) - 1.0) > tolerance:
            raise ValueError(f"matrix row does not sum to one in {case_id}/{source}")


def _validate_withdrawal_matrix(case_id: str, matrix: Mapping[str, Mapping[str, float]], choices: list[str]) -> None:
    if float(matrix["candidate_a"]["candidate_a"]) != 0.0:
        raise ValueError(f"withdrawal row transfers to the departed candidate in {case_id}")
    for source in choices:
        if source != "candidate_a" and not all(
            float(matrix[source][destination]) == float(source == destination) for destination in choices
        ):
            raise ValueError(f"withdrawal changed a non-departing row in {case_id}")

def _is_identity(matrix: Mapping[str, Mapping[str, float]], choices: list[str]) -> bool:
    return all(float(matrix[source][destination]) == float(source == destination)
               for source in choices for destination in choices)


def coverage_report(path: str | Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    manifest = load_manifest(path)
    return validate_manifest(manifest).to_dict()


def materialize_case(
    manifest: Mapping[str, Any],
    case_id: str,
    *,
    role_mapping: Mapping[str, str],
    active_candidates: list[str] | tuple[str, ...],
    exposure: Mapping[str, float],
) -> dict[str, Any]:
    """Resolve one explicitly selected library case onto a named three-candidate roster.

    The manifest uses a synthetic role roster. This helper requires a complete
    caller-supplied role mapping and reach for every choice; it never maps an
    event type, actor, direction, or audience automatically.
    """
    validate_manifest(manifest)
    case = next((row for row in manifest["cases"] if row["caseId"] == case_id), None)
    if case is None:
        raise ValueError(f"unknown impact case: {case_id}")
    if case["responseStatus"] not in {"precomputed", "assumption_only"} or case.get("matrix") is None:
        raise ValueError(f"impact case is not executable: {case_id}")
    universe = tuple(manifest["choiceUniverse"]["choiceIds"])
    candidate_roles = tuple(key for key in universe if key not in {"abstention", "other"})
    if set(role_mapping) != set(candidate_roles):
        raise ValueError(f"role_mapping must map exactly {sorted(candidate_roles)}")
    if len(set(role_mapping.values())) != len(role_mapping):
        raise ValueError("role_mapping destinations must be unique")
    if not set(active_candidates).issubset(set(role_mapping.values())):
        raise ValueError("active candidates must be represented in the explicit role mapping")
    choices = tuple(role_mapping[role] for role in candidate_roles) + ("abstention", "other")
    if set(exposure) != set(choices):
        raise ValueError("explicit exposure must contain every mapped choice")
    if any(not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1
           for value in exposure.values()):
        raise ValueError("explicit exposure values must be finite and between 0 and 1")
    if exposure["abstention"] != 0 or exposure["other"] != 0:
        raise ValueError("illustrative cases do not change abstention or other without an edited row")

    to_runtime = {**role_mapping, "abstention": "abstention", "other": "other"}
    active = tuple(active_candidates) + ("abstention", "other")
    active_roles = {role for role, candidate in role_mapping.items() if candidate in active_candidates}
    matrix = {}
    for source in universe:
        mapped_source = to_runtime[source]
        if source in candidate_roles and source not in active_roles:
            matrix[mapped_source] = {choice: float(mapped_source == choice) for choice in choices}
            continue
        row = {to_runtime[destination]: float(case["matrix"][source][destination]) for destination in universe}
        if any(value != 0 and destination not in active for destination, value in row.items()):
            raise ValueError(f"impact case {case_id} transfers to a choice inactive on this path")
        matrix[mapped_source] = row
    matrix = validate_matrix(matrix, choices, active)
    structural = case["eventType"] in _STRUCTURAL_WITHDRAWALS
    structural_row = matrix.get(role_mapping["candidate_a"]) if structural else None
    return {
        "caseId": case_id,
        "ontologyVersion": case["ontologyVersion"],
        "choiceUniverseVersion": case["choiceUniverseVersion"],
        "eventType": case["eventType"],
        "evidenceGrade": case["evidenceGrade"],
        "responseStatus": case["responseStatus"],
        "basis": "illustrative assumption; explicitly selected by analyst",
        "roleMapping": dict(role_mapping),
        "reachBasis": "explicit analyst input",
        "exposure": dict(exposure),
        "structural": structural,
        "structuralCandidate": role_mapping["candidate_a"] if structural else None,
        "structuralRow": structural_row,
        "matrix": None if structural else matrix,
        "matrixPreset": case["matrixPreset"],
        "selectedByDefault": False,
    }

if __name__ == "__main__":
    print(json.dumps(coverage_report(), indent=2, ensure_ascii=False))
