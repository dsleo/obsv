"""Resolve path events through the ontology/intensity precompute.

Generated events use exact ontology type and declared impact intensity. Legacy
source-row obsv cases remain available for exact-identity replay only.
Candidate-withdrawal events remain on their separate structural transfer path.
"""
from __future__ import annotations

from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
from typing import Mapping, Sequence
from scripts.trajectories.impact_context import context_key, event_context_key

from scripts.trajectories.ontology import EVENT_FAMILIES, STRUCTURAL_EVENT_TYPES


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GRID = ROOT / "data/trajectories/obsv-impact-grid-exploratory.json"
DEFAULT_CATALOG = ROOT / "data/trajectories/obsv-impact-catalog-v1.json"
DEFAULT_PRECOMPUTE = ROOT / "data/trajectories/impact-library/precomputed-impact-v2.json"
MAPPING_SCHEMA_VERSION = 1
HIERARCHICAL_MATCHER_VERSION = "ontology-type-intensity-lookup-v1"

# This table is an eligibility check only. It never selects an impact by itself.
EVENT_CATEGORY_MAP = {
    "campaign_visit": "campaign_visit",
    "candidacy": "candidacy",
    "context:economy": "context:economy",
    "context:institutional": "context:institutional",
    "context:justice": "context:justice",
    "context:security": "context:security",
    "context:social": "context:social",
    "debate": "debate",
    "endorsement": "endorsement",
    "judicial": "judicial",
    "proposal": "proposal",
    "statement": "statement",
    "primary_result": "primary_result",
}


def load_catalog(path: str | Path = DEFAULT_CATALOG) -> tuple[dict[str, object], str]:
    raw = Path(path).read_bytes()
    value = json.loads(raw)
    if (not isinstance(value, dict) or value.get("schemaVersion") != 1
            or value.get("status") != "exploratory_occurrence_cases_not_calibrated"
            or value.get("matchPolicy") != "exact_identity_or_explicit_reviewed_override_only"
            or not isinstance(value.get("cases"), list)):
        raise ValueError("unsupported or malformed obsv occurrence impact catalog")
    _validate_catalog(value)
    source_name = value.get("source", {}).get("artifact")
    source_hash = value.get("source", {}).get("artifactSha256")
    if not isinstance(source_name, str) or not isinstance(source_hash, str):
        raise ValueError("obsv catalog is missing source artifact provenance")
    source_path = ROOT / "data/trajectories" / source_name
    source_raw = source_path.read_bytes()
    if sha256(source_raw).hexdigest() != source_hash:
        raise ValueError("obsv catalog source artifact hash does not match the current grid")
    from scripts.trajectories.obsv_impact_catalog import build_catalog
    rebuilt = build_catalog(json.loads(source_raw), source_sha256=source_hash)
    if rebuilt != value:
        raise ValueError("obsv occurrence catalog is stale or has been modified")
    return value, sha256(raw).hexdigest()


def load_match_manifest(path: str | Path, catalog: Mapping[str, object]) -> tuple[dict[str, dict[str, object]], str]:
    raw = Path(path).read_bytes()
    value = json.loads(raw)
    if not isinstance(value, Mapping) or value.get("schemaVersion") != MAPPING_SCHEMA_VERSION:
        raise ValueError("unsupported obsv impact match manifest schema")
    if value.get("catalogVersion") != catalog.get("catalogVersion"):
        raise ValueError("impact match manifest targets a different catalog version")
    mappings = value.get("mappings")
    if not isinstance(mappings, list):
        raise ValueError("impact match manifest mappings must be a list")
    by_occurrence: dict[str, dict[str, object]] = {}
    for row in mappings:
        if not isinstance(row, Mapping):
            raise ValueError("each impact mapping must be an object")
        occurrence_id = row.get("pathOccurrenceId")
        case_id = row.get("caseId")
        kind = row.get("matchKind")
        if not isinstance(occurrence_id, str) or not occurrence_id or not isinstance(case_id, str) or not case_id:
            raise ValueError("each impact mapping requires pathOccurrenceId and caseId")
        if occurrence_id in by_occurrence:
            raise ValueError(f"duplicate impact mapping for path occurrence {occurrence_id!r}")
        if kind not in {"exact_occurrence", "reviewed_analogue"}:
            raise ValueError(f"unsupported impact matchKind for {occurrence_id!r}")
        case = _catalog_case(catalog, case_id)
        mapping = dict(row)
        mapping["_case"] = case
        if kind == "exact_occurrence":
            if occurrence_id not in {case.get("eventId"), case.get("sourceOccurrenceId"), case_id}:
                raise ValueError(f"exact_occurrence mapping does not share identity with case {case_id!r}")
        else:
            reviewer = row.get("reviewer")
            rationale = row.get("rationale")
            reviewed_at = row.get("reviewedAt")
            if not isinstance(reviewer, str) or not reviewer.strip():
                raise ValueError(f"reviewed analogue {occurrence_id!r} needs a reviewer")
            if not isinstance(rationale, str) or len(rationale.strip()) < 20:
                raise ValueError(f"reviewed analogue {occurrence_id!r} needs a substantive rationale")
            if not isinstance(reviewed_at, str):
                raise ValueError(f"reviewed analogue {occurrence_id!r} needs reviewedAt")
            _parse_timestamp(reviewed_at, f"reviewedAt for {occurrence_id}")
        by_occurrence[occurrence_id] = mapping
    return by_occurrence, sha256(raw).hexdigest()


def lookup_event_impacts(
    events: Sequence[object],
    choices: Sequence[str],
    *,
    matches: Mapping[str, Mapping[str, object]] | None = None,
    catalog: Mapping[str, object] | None = None,
    catalog_sha256: str | None = None,
    mapping_sha256: str | None = None,
    precompute_artifact: Mapping[str, object] | None = None,
    choice_universe_version: str | None = None,
    allow_inactive_projection: bool = False,
    validated_inputs: bool = False,
) -> dict[str, dict[str, object]]:
    """Resolve by exact source ID or by ontology event type and intensity.

    The ontology lookup is deterministic: first the exact event type/intensity
    cell, then a precomputed family/intensity parent cell. It never searches
    source titles or infers impact from a category label. ``matches`` remains an
    optional override for replaying or pinning a specific legacy source case.
    """
    if catalog is None:
        catalog, catalog_sha256 = load_catalog()
    if not validated_inputs:
        _validate_catalog(catalog)
    case_by_id = {str(case["caseId"]): case for case in catalog["cases"]}
    case_by_identity = {
        identity: case
        for case in catalog["cases"]
        for identity in (case.get("eventId"), case.get("sourceOccurrenceId"), case.get("caseId"))
        if isinstance(identity, str) and identity
    }
    if precompute_artifact is None and DEFAULT_PRECOMPUTE.exists():
        precompute_artifact = load_precompute_artifact(DEFAULT_PRECOMPUTE)
    if precompute_artifact is not None and not validated_inputs:
        _validate_precompute_artifact(precompute_artifact)
    supplied_matches = matches or {}
    choice_ids = set(choices)
    if "other" not in choice_ids:
        raise ValueError("scenario choice universe must include 'other'")
    if allow_inactive_projection:
        raise ValueError("roster projection is not supported by the strict impact contract")
    event_ids = {str(getattr(event, "occurrence_id")) for event in events}
    if set(supplied_matches) - event_ids:
        raise ValueError(f"impact matches reference unknown path occurrences: {sorted(set(supplied_matches) - event_ids)}")

    result: dict[str, dict[str, object]] = {}
    for event in events:
        occurrence_id = str(getattr(event, "occurrence_id"))
        event_type = str(getattr(event, "event_type"))
        if event_type in STRUCTURAL_EVENT_TYPES:
            result[occurrence_id] = {
                "status": "structural_transfer_only",
                "reason": "candidate structural transition uses its separate withdrawal row",
                "eventType": event_type,
            }
            continue
        category = EVENT_CATEGORY_MAP.get(event_type)
        if getattr(event, "impact_intensity", None) == "zero":
            control = _lookup_hierarchical_case(event, choice_ids, precompute_artifact,
                        choice_universe_version=choice_universe_version) if precompute_artifact is not None else None
            result[occurrence_id] = control or _unavailable(
                event_type, category, "no compatible zero-intensity identity control is available",
                matcherVersion=HIERARCHICAL_MATCHER_VERSION, impactIntensity="zero")
            continue
        mapping = supplied_matches.get(occurrence_id)
        if mapping is None:
            case = case_by_identity.get(occurrence_id)
            match_kind = "exact_occurrence" if case else None
            match_rationale = "source occurrence identity is identical" if case else None
            reviewer = None
            reviewed_at = None
        else:
            case_id = mapping.get("caseId")
            case = case_by_id.get(str(case_id))
            if case is None:
                raise ValueError(f"impact mapping references unknown catalog case {case_id!r}")
            match_kind = str(mapping.get("matchKind"))
            match_rationale = mapping.get("rationale")
            reviewer = mapping.get("reviewer")
            reviewed_at = mapping.get("reviewedAt")
            if match_kind == "exact_occurrence":
                if occurrence_id not in {case.get("eventId"), case.get("sourceOccurrenceId"), case.get("caseId")}:
                    raise ValueError(f"exact-occurrence mapping does not share identity with case {case_id!r}")
                match_rationale = "source occurrence identity is identical"
                reviewer = None
            elif match_kind == "reviewed_analogue":
                if not isinstance(reviewer, str) or not reviewer.strip():
                    raise ValueError(f"reviewed analogue {occurrence_id!r} needs a reviewer")
                if not isinstance(match_rationale, str) or len(match_rationale.strip()) < 20:
                    raise ValueError(f"reviewed analogue {occurrence_id!r} needs a substantive rationale")
                reviewed_at = mapping.get("reviewedAt")
                if not isinstance(reviewed_at, str):
                    raise ValueError(f"reviewed analogue {occurrence_id!r} needs reviewedAt")
                _parse_timestamp(reviewed_at, f"reviewedAt for {occurrence_id}")
            else:
                raise ValueError(f"unsupported impact matchKind for {occurrence_id!r}")
        if case is None:
            hierarchical = _lookup_hierarchical_case(
                event, choice_ids, precompute_artifact,
                choice_universe_version=choice_universe_version,
                allow_inactive_projection=allow_inactive_projection,
            ) if precompute_artifact is not None else None
            if hierarchical is None:
                result[occurrence_id] = _unavailable(
                    event_type, category,
                    "no compatible precomputed cell for the event type, intensity, roster and reviewed event context",
                    matcherVersion=HIERARCHICAL_MATCHER_VERSION,
                    impactIntensity=getattr(event, "impact_intensity", None),
                )
            else:
                result[occurrence_id] = hierarchical
            continue
        if category is None:
            result[occurrence_id] = _unavailable(
                event_type, category, "event type has no declared raw-category compatibility",
                case_id=case["caseId"],
            )
            continue
        if case.get("rawCategory") != category:
            raise ValueError(
                f"mapped case {case['caseId']!r} has category {case.get('rawCategory')!r}; "
                f"event type {event_type!r} requires {category!r}"
            )
        case_choices = set(case["choiceIds"])
        if case_choices | {"other"} != choice_ids:
            result[occurrence_id] = _unavailable(
                event_type, category,
                "precomputed case candidate universe does not exactly match the scenario baseline",
                case_id=case["caseId"], precomputedChoices=sorted(case_choices | {"other"}),
                scenarioChoices=sorted(choice_ids),
            )
            continue
        delta = {str(choice): float(value) for choice, value in case["delta"].items()}
        delta["other"] = 0.0
        if any(not math.isfinite(value) for value in delta.values()):
            raise ValueError(f"non-finite obsv impact case {case['caseId']!r}")
        if abs(math.fsum(delta.values())) > 1e-8:
            raise ValueError(f"obsv impact case {case['caseId']!r} does not conserve share")
        post_event_active = set(getattr(event, "active_after")) | {"abstention", "other"}
        if any(value != 0 and choice not in post_event_active for choice, value in delta.items()):
            result[occurrence_id] = _unavailable(
                event_type, category,
                "precomputed case moves a candidate who is inactive after this event",
                case_id=case["caseId"],
            )
            continue
        result[occurrence_id] = {
            "status": "selected_obsv_case",
            "eventType": event_type,
            "category": category,
            "caseId": case["caseId"],
            "matchKind": match_kind,
            "matchRationale": match_rationale,
            "matchReviewer": reviewer,
            "matchReviewedAt": reviewed_at,
            "matcherVersion": None,
            "matchScore": None,
            "matchEvidence": [],
            "sourceEventId": case.get("eventId"),
            "sourceOccurrenceId": case.get("sourceOccurrenceId"),
            "sourceTitle": case.get("title"),
            "sourceOccurredAt": case.get("occurredAt"),
            "sourceModel": case.get("model"),
            "sourceMethodVersion": case.get("methodVersion"),
            "delta": delta,
            "evidenceGrade": case.get("evidenceGrade"),
            "sourceMatchedCount": case.get("matchedCount"),
            "sourceSampledCount": case.get("sampledCount"),
            "sourceCatalogVersion": catalog.get("catalogVersion"),
            "sourceCatalogSha256": catalog_sha256,
            "sourceArtifactSha256": catalog.get("source", {}).get("artifactSha256"),
            "mappingArtifactSha256": mapping_sha256,
            "dataCutoff": catalog.get("source", {}).get("dataCutoff"),
            "otherDeltaAssumption": "zero; legacy obsv vectors omit an explicit other category",
            "basis": "one stored occurrence-level aggregate obsv event-versus-control contrast; prior-choice flows are not identified",
        }
    return result


def load_precompute_artifact(path: str | Path = DEFAULT_PRECOMPUTE) -> dict[str, object]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    _validate_precompute_artifact(value)
    return value


def _validate_precompute_artifact(artifact: Mapping[str, object]) -> None:
    if artifact.get("schemaVersion") != 2 or not isinstance(artifact.get("cases"), list):
        raise ValueError("unsupported hierarchical impact precompute artifact")
    metadata = artifact.get("metadata")
    if not isinstance(metadata, Mapping):
        raise ValueError("impact precompute artifact requires frozen metadata")
    if artifact.get("choiceUniverseVersion") != metadata.get("choiceUniverseVersion"):
        raise ValueError("impact precompute root and metadata choice-universe versions differ")
    if artifact.get("shareBasis") != "registered_voters" or metadata.get("shareBasis") != "registered_voters":
        raise ValueError("impact precompute must use registered-voter shares")
    choices = metadata.get("choiceIds")
    if (not isinstance(choices, list) or len(set(choices)) != len(choices)
            or not {"abstention", "other"}.issubset(choices)):
        raise ValueError("impact precompute choiceIds must include abstention and other")
    seen: set[str] = set()
    seen_cells: set[tuple[object, ...]] = set()
    monotonic_groups: dict[tuple[str, str], dict[str, float]] = {}
    monotonic_identities: dict[str, tuple[object, ...]] = {}
    for cell in artifact["cases"]:
        if not isinstance(cell, Mapping):
            raise ValueError("impact precompute cells must be objects")
        case_id = cell.get("caseId")
        if not isinstance(case_id, str) or not case_id or case_id in seen:
            raise ValueError("impact precompute has a missing or duplicate caseId")
        seen.add(case_id)
        if cell.get("scopeLevel") not in {"event_type", "family"}:
            raise ValueError(f"impact cell {case_id} has an unsupported hierarchy scope")
        if cell.get("scopeLevel") == "event_type":
            event_type = cell.get("eventType")
            if event_type not in EVENT_FAMILIES or cell.get("family") != EVENT_FAMILIES[event_type]:
                raise ValueError(f"impact cell {case_id} has an invalid ontology type/family")
            hierarchy_key = str(event_type)
        else:
            family = cell.get("family")
            if family not in set(EVENT_FAMILIES.values()):
                raise ValueError(f"impact cell {case_id} has an unknown event family")
            hierarchy_key = str(family)
        if cell.get("choiceUniverseVersion") != artifact.get("choiceUniverseVersion"):
            raise ValueError(f"impact cell {case_id} targets a different choice universe")
        if cell.get("intensity") not in {"zero", "ordinary", "high", "extreme"}:
            raise ValueError(f"impact cell {case_id} has an invalid intensity")
        if cell.get("responseStatus") not in {"precomputed", "missing", "not_applicable"}:
            raise ValueError(f"impact cell {case_id} has an invalid response status")
        binding_key = context_key(cell.get("contextBinding"))
        cell_identity = (str(cell["scopeLevel"]), hierarchy_key, str(cell["intensity"]), binding_key)
        if cell_identity in seen_cells:
            raise ValueError(f"impact precompute has a duplicate hierarchy/intensity cell: {cell_identity}")
        seen_cells.add(cell_identity)
        if cell.get("responseStatus") == "not_applicable":
            if (cell.get("scopeLevel") != "event_type"
                    or cell.get("eventType") not in STRUCTURAL_EVENT_TYPES
                    or cell.get("matrixStatus") != "separate_transfer_matrix"):
                raise ValueError(f"impact cell {case_id} has an invalid not_applicable status")
            continue
        if cell.get("responseStatus") == "precomputed":
            if cell.get("evidenceGrade") != "synthetic_scenario":
                raise ValueError(f"precomputed cell {case_id} must declare synthetic_scenario evidence")
            delta = cell.get("meanDelta")
            if not isinstance(delta, Mapping) or set(delta) != set(choices):
                raise ValueError(f"precomputed cell {case_id} must have a complete aggregate meanDelta")
            values = [float(delta[key]) for key in choices]
            if any(not math.isfinite(value) for value in values) or abs(math.fsum(values)) > 1e-8:
                raise ValueError(f"precomputed cell {case_id} has a non-finite or non-conserving meanDelta")
            if cell.get("intensity") == "zero" and any(value != 0 for value in values):
                raise ValueError(f"zero-intensity cell {case_id} must have an exact identity mean")
            pairs = cell.get("pairedContrasts")
            if not isinstance(pairs, list) or not pairs:
                raise ValueError(f"precomputed cell {case_id} must retain paired response vectors")
            pair_ids: set[str] = set()
            for pair in pairs:
                if not isinstance(pair, Mapping):
                    raise ValueError(f"precomputed cell {case_id} has a malformed paired contrast")
                unit = pair.get("sampleUnitId")
                pair_delta = pair.get("delta")
                control = pair.get("controlVector")
                event = pair.get("eventVector")
                weight = pair.get("weight")
                if (not isinstance(unit, str) or not unit or unit in pair_ids
                        or not isinstance(pair_delta, Mapping) or set(pair_delta) != set(choices)
                        or not isinstance(control, Mapping) or set(control) != set(choices)
                        or not isinstance(event, Mapping) or set(event) != set(choices)
                        or not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight <= 0):
                    raise ValueError(f"precomputed cell {case_id} has invalid paired response metadata")
                pair_ids.add(unit)
                pair_values = [float(pair_delta[key]) for key in choices]
                if cell.get("intensity") == "zero" and any(value != 0 for value in pair_values):
                    raise ValueError(f"zero-intensity cell {case_id} must contain only identity pairs")
                control_values = [float(control[key]) for key in choices]
                event_values = [float(event[key]) for key in choices]
                if (any(not math.isfinite(value) for value in pair_values + control_values + event_values)
                        or any(value < 0 or value > 1 for value in control_values + event_values)
                        or abs(math.fsum(control_values) - 1) > 1e-8
                        or abs(math.fsum(event_values) - 1) > 1e-8
                        or any(abs(pair_delta[key] - (event[key] - control[key])) > 1e-8 for key in choices)
                        or abs(math.fsum(pair_values)) > 1e-8):
                    raise ValueError(f"precomputed cell {case_id} has a non-conserving paired delta")
            total_weight = math.fsum(float(pair["weight"]) for pair in pairs)
            if any(abs(float(delta[key]) - math.fsum(float(pair["weight"]) * float(pair["delta"][key]) for pair in pairs) / total_weight) > 1e-8 for key in choices):
                raise ValueError(f"precomputed cell {case_id} meanDelta does not match its weighted paired contrasts")
            segments = cell.get("segmentEstimates", [])
            if not isinstance(segments, list):
                raise ValueError(f"precomputed cell {case_id} has invalid segment estimates")
            segment_ids = set()
            for segment in segments:
                if not isinstance(segment, Mapping) or not isinstance(segment.get("segmentId"), str) or not segment["segmentId"] or segment["segmentId"] in segment_ids:
                    raise ValueError(f"precomputed cell {case_id} has invalid segment identity")
                segment_ids.add(segment["segmentId"])
                segment_delta, segment_pairs = segment.get("meanDelta"), segment.get("pairedContrasts")
                if not isinstance(segment_delta, Mapping) or set(segment_delta) != set(choices) or not isinstance(segment_pairs, list) or not segment_pairs:
                    raise ValueError(f"precomputed cell {case_id} has invalid segment contrasts")
                units = set()
                for pair in segment_pairs:
                    if not isinstance(pair, Mapping) or not isinstance(pair.get("sampleUnitId"), str) or not pair["sampleUnitId"] or pair["sampleUnitId"] in units:
                        raise ValueError(f"precomputed cell {case_id} has invalid segment sample identity")
                    units.add(pair["sampleUnitId"])
                    weight = pair.get("weight")
                    if not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight <= 0 or any(not isinstance(pair.get(arm), Mapping) or set(pair[arm]) != set(choices) for arm in ("delta", "controlVector", "eventVector")):
                        raise ValueError(f"precomputed cell {case_id} has invalid segment paired vectors")
                    d = [float(pair["delta"][key]) for key in choices]
                    control = [float(pair["controlVector"][key]) for key in choices]
                    event = [float(pair["eventVector"][key]) for key in choices]
                    if (any(not math.isfinite(value) for value in d + control + event) or any(value < 0 or value > 1 for value in control + event)
                            or abs(math.fsum(control) - 1) > 1e-8 or abs(math.fsum(event) - 1) > 1e-8
                            or abs(math.fsum(d)) > 1e-8 or any(abs(pair["delta"][key] - (pair["eventVector"][key] - pair["controlVector"][key])) > 1e-8 for key in choices)
                            or (cell.get("intensity") == "zero" and any(value != 0 for value in d))):
                        raise ValueError(f"precomputed cell {case_id} has invalid segment paired vectors")
                segment_weight = math.fsum(float(pair["weight"]) for pair in segment_pairs)
                if any(not math.isfinite(float(segment_delta[key])) or abs(float(segment_delta[key]) - math.fsum(float(pair["weight"]) * float(pair["delta"][key]) for pair in segment_pairs) / segment_weight) > 1e-8 for key in choices):
                    raise ValueError(f"precomputed cell {case_id} segment meanDelta does not match its weighted paired contrasts")
            if artifact.get("responseAdjustment") == "bounded_isotonic_total_variation" and cell.get("intensity") != "zero":
                group = cell.get("comparisonGroup")
                if not isinstance(group, str) or not group:
                    raise ValueError(f"adjusted cell {case_id} requires a matched comparison group")
                identity = (cell.get("matchedStimulusCore"), cell.get("intensityDimension"), cell.get("stimulusEffectiveDate"), cell.get("eventType"), cell.get("family"), binding_key)
                if group in monotonic_identities and monotonic_identities[group] != identity:
                    raise ValueError(f"adjusted intensity group {group} has mismatched event context")
                monotonic_identities[group] = identity
                for scope, value in [("global", delta)] + [(str(segment.get("segmentId")), segment.get("meanDelta")) for segment in cell.get("segmentEstimates", [])]:
                    if not isinstance(value, Mapping) or set(value) != set(choices) or any(not math.isfinite(float(value[key])) for key in choices) or abs(math.fsum(float(value[key]) for key in choices)) > 1e-8:
                        raise ValueError(f"adjusted cell {case_id} has invalid {scope} mean delta")
                    levels = monotonic_groups.setdefault((group, scope), {})
                    if cell["intensity"] in levels:
                        raise ValueError(f"duplicate adjusted intensity in {group}/{scope}")
                    levels[str(cell["intensity"])] = math.fsum(abs(float(value[key])) for key in choices) / 2
    for (group, scope), levels in monotonic_groups.items():
        if set(levels) != {"ordinary", "high", "extreme"} or levels["ordinary"] > levels["high"] + 1e-8 or levels["high"] > levels["extreme"] + 1e-8:
            raise ValueError(f"adjusted intensity magnitudes are incomplete or nonmonotonic in {group}/{scope}")


def _lookup_hierarchical_case(
    event: object, choices: set[str], artifact: Mapping[str, object], *,
    choice_universe_version: str | None,
    allow_inactive_projection: bool = False,
) -> dict[str, object] | None:
    event_type = str(getattr(event, "event_type"))
    intensity = getattr(event, "impact_intensity", None)
    family = EVENT_FAMILIES.get(event_type)
    if intensity not in {"zero", "ordinary", "high", "extreme"} or family is None:
        return None
    metadata = artifact["metadata"]
    if set(metadata["choiceIds"]) != choices:
        return None
    if (choice_universe_version is not None
            and artifact.get("choiceUniverseVersion") != choice_universe_version):
        return None
    cells = artifact["cases"]
    indexed = [
        cell for cell in cells
        if cell.get("intensity") == intensity
        and ((cell.get("scopeLevel") == "event_type" and cell.get("eventType") == event_type)
             or (cell.get("scopeLevel") == "family" and cell.get("family") == family))
    ]
    indexed.sort(key=lambda cell: 0 if cell.get("scopeLevel") == "event_type" else 1)
    for cell in indexed:
        if cell.get("responseStatus") != "precomputed":
            continue
        binding = cell.get("contextBinding")
        if intensity != "zero" and context_key(binding) != event_context_key(getattr(event, "actors", ()), getattr(event, "targets", ()), getattr(event, "details", {}), getattr(event, "week_index", None), getattr(event, "event_date", None), getattr(event, "subject_id", None)):
            continue
        delta = {str(key): float(value) for key, value in cell["meanDelta"].items()}
        inactive = (set(getattr(event, "active_after", ())) | {"abstention", "other"})
        if not allow_inactive_projection and any(value != 0 and choice not in inactive for choice, value in delta.items()):
            continue
        return {
            "status": "selected_hierarchical_impact",
            "eventType": event_type,
            "category": family,
            "caseId": cell["caseId"],
            "matchKind": "ontology_type_intensity",
            "matchRationale": f"Exact {cell['scopeLevel']} hierarchy cell at {intensity} intensity.",
            "matchReviewer": binding.get("reviewer") if isinstance(binding, Mapping) else None,
            "matchReviewedAt": binding.get("reviewedAt") if isinstance(binding, Mapping) else None,
            "contextBinding": dict(binding) if isinstance(binding, Mapping) else None,
            "matcherVersion": HIERARCHICAL_MATCHER_VERSION,
            "matchScore": 1.0 if cell["scopeLevel"] == "event_type" else 0.75,
            "hierarchyScope": cell["scopeLevel"],
            "impactIntensity": intensity,
            "impactIntensityBasis": getattr(event, "impact_intensity_basis", None),
            "delta": delta,
            "pairedContrasts": list(cell.get("pairedContrasts", [])),
            "lowerDelta": cell.get("lowerDelta"),
            "upperDelta": cell.get("upperDelta"),
            "evidenceGrade": cell.get("evidenceGrade"),
            "sourceCatalogVersion": artifact.get("artifactVersion"),
            "sourceCatalogSha256": artifact.get("hashes", {}).get("pairedBatchSha256"),
            "sourceTitle": cell.get("stimulus"),
            "dataCutoff": metadata.get("dataCutoff"),
            "basis": "paired event-versus-control aggregate delta; no prior-choice transfer inferred",
            "otherChoiceTreatment": metadata.get("otherChoiceTreatment"),
        }
    return None


def _validate_catalog(catalog: Mapping[str, object]) -> None:
    cases = catalog.get("cases")
    if not isinstance(cases, list):
        raise ValueError("obsv impact catalog cases must be a list")
    ids: set[str] = set()
    source_ids: set[str] = set()
    for case in cases:
        if not isinstance(case, Mapping):
            raise ValueError("obsv impact catalog contains a malformed case")
        case_id = case.get("caseId")
        choices = case.get("choiceIds")
        delta = case.get("delta")
        if not isinstance(case_id, str) or not case_id or case_id in ids:
            raise ValueError("obsv impact catalog has missing or duplicate case IDs")
        ids.add(case_id)
        case_source_ids: set[str] = set()
        for field in ("eventId", "sourceOccurrenceId"):
            source_id = case.get(field)
            if isinstance(source_id, str) and source_id:
                if source_id in source_ids and source_id not in case_source_ids:
                    raise ValueError(f"duplicate source identity in obsv impact catalog: {source_id!r}")
                case_source_ids.add(source_id)
        source_ids.update(case_source_ids)
        if not isinstance(choices, list) or not isinstance(delta, Mapping) or set(choices) != set(delta):
            raise ValueError(f"invalid choice vector in obsv impact case {case_id!r}")
        if "abstention" not in choices:
            raise ValueError(f"obsv impact case {case_id!r} omits abstention")
        values = [float(delta[choice]) for choice in choices]
        if any(not math.isfinite(value) for value in values) or abs(math.fsum(values)) > 1e-8:
            raise ValueError(f"invalid aggregate delta in obsv impact case {case_id!r}")
    if catalog.get("caseCount") is not None and catalog.get("caseCount") != len(cases):
        raise ValueError("obsv impact catalog caseCount does not match its cases")
    version = catalog.get("catalogVersion")
    source = catalog.get("source")
    if isinstance(version, str) and version.startswith("obsv-occurrence-impact-catalog-v1-") and isinstance(source, Mapping):
        source_hash = source.get("artifactSha256")
        material = json.dumps({
            "sourceArtifactSha256": source_hash,
            "caseIds": [case["caseId"] for case in cases],
            "catalogVersion": "obsv-occurrence-impact-catalog-v1",
        }, sort_keys=True, separators=(",", ":")).encode()
        expected = f"obsv-occurrence-impact-catalog-v1-{sha256(material).hexdigest()[:16]}"
        if expected != version:
            raise ValueError("obsv impact catalog version does not match its source and case IDs")


def _catalog_case(catalog: Mapping[str, object], case_id: str) -> Mapping[str, object]:
    _validate_catalog(catalog)
    for case in catalog["cases"]:
        if case["caseId"] == case_id:
            return case
    raise ValueError(f"impact mapping references unknown catalog case {case_id!r}")


def _unavailable(event_type: str, category: str | None, reason: str, **extra: object) -> dict[str, object]:
    return {"status": "impact_unavailable", "reason": reason,
            "eventType": event_type, "category": category, **extra}


def _parse_timestamp(value: str, label: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} must be an ISO timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{label} must include a timezone")
    return parsed
