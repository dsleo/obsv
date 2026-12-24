"""Inventory current 2027 scenario inputs and surface stale or incomplete coverage."""
from __future__ import annotations

import argparse
from datetime import date, datetime
from hashlib import sha256
import json
import gzip
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.trajectories.obsv_runtime import load_precompute_artifact, _parse_timestamp
from scripts.trajectories.opinion_baseline import from_registered_shares
from scripts.trajectories.run_2027 import BASELINE, impact_quality
from scripts.trajectories.policy_2027 import FIRST_ROUND_DATE, POLICY_VERSION, START_DATE
from scripts.trajectories.coupled_simulation import _hash_json
from scripts.trajectories.release_gate import current_release_gate


def verify_path_coverage(summary, summary_path):
    """Verify saved pair hashes and recalculate coverage from event traces."""
    paths = summary.get("paths")
    if not isinstance(paths, list) or len(paths) != summary.get("pathCount"):
        raise ValueError("path inventory does not match path count")
    counts = Counter()
    seen = set()
    for item in paths:
        name = item.get("file")
        if not isinstance(name, str) or Path(name).name != name or name in seen:
            raise ValueError("invalid or duplicate path filename")
        seen.add(name)
        with gzip.open(Path(summary_path).parent / name, "rt", encoding="utf-8") as handle:
            pair = json.load(handle)
        if pair.get("recordHash") != item.get("recordHash") or _hash_json({k:v for k,v in pair.items() if k != "recordHash"}) != pair.get("recordHash"):
            raise ValueError("path pair hash mismatch")
        selected = pair["selected"]
        if _hash_json({k:v for k,v in selected.items() if k != "recordHash"}) != selected.get("recordHash"):
            raise ValueError("selected path hash mismatch")
        trace = selected["eventTrace"]
        counts["eventCount"] += len(trace)
        for event in trace:
            status = event["response"]["status"]
            if status.startswith("selected_"):
                counts["selectedImpactCount"] += 1
                counts["selectedZeroIntensityControlCount" if event.get("impactIntensity") == "zero" else "selectedNonzeroIntensityImpactCount"] += 1
            elif status == "impact_unavailable": counts["unavailableImpactCount"] += 1
            elif status == "impact_suppressed_zero_comparator": counts["suppressedImpactCount"] += 1
            elif status == "structural_transfer_only": counts["structuralOnlyCount"] += 1
            elif status == "roster_transition_only": counts["rosterOnlyCount"] += 1
            else: raise ValueError("unknown response status")
    for key in ("eventCount", "selectedImpactCount", "selectedZeroIntensityControlCount", "selectedNonzeroIntensityImpactCount", "unavailableImpactCount", "suppressedImpactCount", "structuralOnlyCount", "rosterOnlyCount"):
        if summary["coverage"].get(key) != counts[key]:
            raise ValueError(f"summary coverage disagrees with event traces: {key}")
    return dict(counts)


def inspect(baseline_path, library_path, *, as_of, max_age_days=30, diagnostic_path=None, start_date=None,
            impact_audit=None, impact_batch=None):
    if not isinstance(as_of, date) or type(max_age_days) is not int or max_age_days < 0:
        raise ValueError("as_of and nonnegative max_age_days are required")
    baseline_path, library_path = Path(baseline_path), Path(library_path)
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    metadata = baseline["metadata"]
    from_registered_shares(baseline["shares"], active_candidates=baseline["activeCandidates"],
                           inactive_candidates=baseline["inactiveCandidates"],
                           choice_universe_version=baseline["choiceUniverseVersion"], as_of=metadata["asOf"])
    artifact = load_precompute_artifact(library_path)
    library_hash = sha256(library_path.read_bytes()).hexdigest()
    baseline_hash = sha256(baseline_path.read_bytes()).hexdigest()
    quality = impact_quality(library_path, audit_path=impact_audit, batch_path=impact_batch)
    blockers, warnings = [], []
    if baseline.get("schemaVersion") != 2 or baseline.get("shareBasis") != "registered_voters":
        blockers.append("unsupported_baseline_schema_or_basis")
    if artifact["choiceUniverseVersion"] != baseline["choiceUniverseVersion"] or set(artifact["metadata"]["choiceIds"]) != set(baseline["shares"]):
        blockers.append("impact_and_baseline_roster_mismatch")
    baseline_date = date.fromisoformat(metadata["asOf"])
    cutoff = date.fromisoformat(artifact["metadata"]["dataCutoff"][:10])
    start_date = start_date or date.fromisoformat(START_DATE)
    elapsed = (start_date - date.fromisoformat(START_DATE)).days
    if elapsed < 0 or elapsed % 7 or start_date > date.fromisoformat(FIRST_ROUND_DATE):
        blockers.append("scenario_start_outside_aligned_policy_calendar")
    if baseline_date > start_date:
        blockers.append("baseline_after_scenario_start")
    if cutoff > start_date:
        blockers.append("impact_cutoff_after_scenario_start")
    for cell in artifact.get("cases", []):
        binding = cell.get("contextBinding")
        if binding and _parse_timestamp(binding["reviewedAt"], "impact review").astimezone(ZoneInfo("Europe/Paris")).date() > start_date:
            blockers.append("impact_context_review_after_scenario_start")
            break
    if as_of > start_date:
        warnings.append("scenario_start_is_in_the_past")
    if elapsed > 0:
        warnings.append("rolling_start_does_not_restore_prior_legal_threads")
    if as_of > date.fromisoformat(FIRST_ROUND_DATE):
        warnings.append("fixed_policy_first_round_date_is_in_the_past")
    if baseline_date > as_of or cutoff > as_of:
        blockers.append("input_date_after_preflight_date")
    fields = metadata.get("fieldDates", [])
    try:
        field_dates = [date.fromisoformat(value) for value in fields]
    except (TypeError, ValueError):
        raise ValueError("baseline field dates must be ISO dates") from None
    if not field_dates:
        warnings.append("baseline_field_dates_missing")
    elif max(field_dates) > start_date:
        blockers.append("baseline_fieldwork_after_scenario_start")
    elif max(field_dates) > as_of:
        blockers.append("baseline_fieldwork_after_preflight_date")
    elif (as_of - max(field_dates)).days > max_age_days:
        warnings.append("baseline_fieldwork_older_than_configured_limit")
    try:
        source_dates = [date.fromisoformat(value) for value in metadata.get("sourceDates", [])]
    except (TypeError, ValueError):
        raise ValueError("baseline source dates must be ISO dates") from None
    if source_dates and max(source_dates) > start_date:
        blockers.append("baseline_source_after_scenario_start")
    if quality.get("status") != "exploratory_only":
        blockers.append("impact_batch_audit_not_verified")
    diagnostic = None
    if diagnostic_path is None:
        warnings.append("current_path_coverage_not_checked")
    else:
        d = json.loads(Path(diagnostic_path).read_text(encoding="utf-8"))
        if (d.get("impactLibrarySha256") != library_hash or d.get("baselineSha256") != baseline_hash
                or d.get("policyVersion") != POLICY_VERSION or d.get("start") != start_date.isoformat()):
            blockers.append("diagnostic_inputs_or_policy_mismatch")
        else:
            coverage = d.get("coverage")
            required = ("eventCount", "selectedImpactCount", "unavailableImpactCount", "suppressedImpactCount", "structuralOnlyCount", "rosterOnlyCount")
            if (not isinstance(coverage, dict) or type(d.get("pathCount")) is not int or d["pathCount"] < 1
                    or any(type(coverage.get(key)) is not int or coverage[key] < 0 for key in required)
                    or coverage["eventCount"] != sum(coverage[key] for key in required[1:])
                    or d.get("status") not in {"incomplete_impact_coverage_diagnostic", "exploratory_scenario"}):
                blockers.append("diagnostic_coverage_invalid")
                coverage = {}
            diagnostic = {"status": d.get("status"), "pathCount": d.get("pathCount"), "coverage": d.get("coverage"),
                          "impactCoverageByEventType": d.get("impactCoverageByEventType"),
                          "interpretation": "Summary counts require verification against the saved path event traces."}
            try:
                verify_path_coverage(d, diagnostic_path)
            except (OSError, ValueError, KeyError, TypeError) as error:
                blockers.append("diagnostic_path_verification_failed")
                diagnostic["pathVerificationError"] = str(error)
                diagnostic["pathCoverageVerified"] = False
            else:
                diagnostic["pathCoverageVerified"] = True
                diagnostic["pathImpactCoverageComplete"] = coverage.get("unavailableImpactCount") == 0
                diagnostic["interpretation"] = "Saved pair and selected path hashes and aggregate event-trace coverage verified; this does not validate voter effects."
            if coverage.get("unavailableImpactCount", 0):
                warnings.append("diagnostic_contains_unavailable_impacts")
            if coverage and ((coverage["unavailableImpactCount"] > 0) != (d["status"] == "incomplete_impact_coverage_diagnostic")):
                blockers.append("diagnostic_status_does_not_match_coverage")
    return {"schemaVersion": 1, "status": "blocked" if blockers else "scenario_preflight_with_warnings" if warnings else "scenario_preflight_passed",
            "asOf": as_of.isoformat(), "maxBaselineFieldAgeDays": max_age_days,
            "policyVersion": POLICY_VERSION, "scenarioCalendar": {"start": start_date.isoformat(), "firstRoundScenarioDate": FIRST_ROUND_DATE},
            "baselineSha256": baseline_hash, "impactLibrarySha256": library_hash,
            "baselineAsOf": baseline_date.isoformat(), "latestBaselineFieldwork": max(field_dates).isoformat() if field_dates else None,
            "impactDataCutoff": cutoff.isoformat(), "choiceUniverseVersion": baseline["choiceUniverseVersion"],
            "activeCandidates": baseline["activeCandidates"], "impactAudit": quality, "diagnostic": diagnostic,
            "blockers": blockers, "warnings": warnings, "releaseReady": False, "releaseGate": current_release_gate(),
            "claimBoundary": "Operational inventory only; no forecast or validation of voter responses."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--impact-library", type=Path, required=True)
    parser.add_argument("--diagnostic", type=Path)
    parser.add_argument("--impact-audit", type=Path, help="audit bound to the selected impact batch")
    parser.add_argument("--impact-batch", type=Path, help="paired batch needed to recompute the selected audit")
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(ZoneInfo("Europe/Paris")).date())
    parser.add_argument("--start-date", type=date.fromisoformat, default=date.fromisoformat(START_DATE))
    parser.add_argument("--max-age-days", type=int, default=30)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = inspect(args.baseline, args.impact_library, as_of=args.as_of, max_age_days=args.max_age_days,
                     diagnostic_path=args.diagnostic, start_date=args.start_date,
                     impact_audit=args.impact_audit, impact_batch=args.impact_batch)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(f"{report['status']}: {args.output}")
    if report["blockers"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
