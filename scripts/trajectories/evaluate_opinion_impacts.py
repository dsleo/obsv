"""Evaluate frozen ordinary-event impact scenarios against later opinion polls.

Cases must provide cutoff-ordered, same-choice-universe observations and a
saved selected/zero-impact scenario comparison. Historical polling archives
that cannot meet those contracts are reported as blocked, never coerced.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean
from typing import Any, Mapping, Sequence
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from scripts.trajectories.opinion_baseline import OpinionBaseline, valid_vote_view
from scripts.trajectories.opinion_scenario import replay_run_record
from scripts.trajectories.obsv_runtime import DEFAULT_CATALOG, DEFAULT_PRECOMPUTE, load_catalog, load_precompute_artifact, _parse_timestamp
from scripts.trajectories.impact_context import context_key, event_context_key
from scripts.trajectories.prospective_poll_preflight import inspect as inspect_freeze, instant, PARIS
from scripts.trajectories.obsv_runtime import _lookup_hierarchical_case


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = ROOT / "data/trajectories/opinion-impact-evaluation-cases.json"
DEFAULT_OUTPUT = ROOT / "data/trajectories/opinion-impact-evaluation.json"
DEFAULT_READINESS_OUTPUT = ROOT / "data/trajectories/opinion-impact-evaluation-readiness.json"
POLL_ARCHIVES = (
    ROOT / "data/trajectories/historical/prevision-2017.json",
    ROOT / "data/trajectories/historical/prevision-2022.json",
)
INCOMING_POLLS = ROOT / "data/incoming/polls.json"


def screen_post_cutoff_pairs(polls: Sequence[Mapping[str, Any]], candidate_ids: set[str], cutoff: date) -> dict[str, int]:
    """Count possible pairs only; denominator, scenario and held-out gates remain unchecked."""
    eligible = []
    seen_ids: set[str] = set()
    for poll in polls:
        if not isinstance(poll, Mapping) or not isinstance(poll.get("candidateShares"), Mapping):
            continue
        if (set(poll["candidateShares"]) != candidate_ids or not isinstance(poll.get("pollster"), str)
                or not poll["pollster"].strip() or not isinstance(poll.get("id"), str) or not poll["id"].strip()
                or poll.get("round") != "first"):
            continue
        try:
            start = date.fromisoformat(str(poll["fieldworkStart"]))
            end = date.fromisoformat(str(poll["fieldworkEnd"]))
        except (KeyError, ValueError):
            continue
        if start > cutoff and end >= start:
            if poll["id"] in seen_ids:
                raise ValueError("duplicate post-cutoff exact-roster poll ID")
            seen_ids.add(poll["id"])
            eligible.append((start, end, poll["pollster"], poll["id"]))
    eligible.sort()
    pairs = sum(1 for i, (_, end, pollster, poll_id) in enumerate(eligible)
                for start2, _, pollster2, second_id in eligible[i + 1:]
                if pollster == pollster2 and poll_id != second_id and 0 < (start2 - end).days <= 45)
    return {"exactRosterPollsAfterCutoff": len(eligible), "samePollsterNonOverlappingPairsWithin45Days": pairs}


def evaluate_cases(cases: Sequence[Mapping[str, Any]], *, tolerance: float = 1e-8) -> dict[str, Any]:
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")
    case_ids: set[str] = set()
    rows: list[dict[str, Any]] = []
    for case in cases:
        if not isinstance(case, Mapping):
            raise ValueError("each opinion evaluation case must be an object")
        case_id = case.get("caseId")
        if not isinstance(case_id, str) or not case_id or case_id in case_ids:
            raise ValueError("evaluation cases require unique non-empty caseId values")
        case_ids.add(case_id)
        rows.append(_evaluate_case(case, tolerance=tolerance))
    scored = [row for row in rows if row["status"] == "scored"]
    blocker_counts = Counter(reason for row in rows for reason in row.get("blockers", []))
    campaigns = sorted({str(row["campaignId"]) for row in scored})
    if not scored:
        return {
            "schemaVersion": 1,
            "status": "blocked_no_eligible_poll_pairs",
            "claimBoundary": "Evaluation data readiness only; no predictive performance score is available.",
            "caseCount": len(rows),
            "scoredCaseCount": 0,
            "ineligibleCaseCount": len(rows),
            "blockerCounts": dict(sorted(blocker_counts.items())),
            "distinctCampaignCount": 0,
            "distinctPollPairCount": 0,
            "reusedPollPairCaseCount": 0,
            "blockers": sorted({reason for row in rows for reason in row.get("blockers", [])})
                or ["no_evaluation_cases_supplied"],
            "cases": rows,
        }
    selected_errors = [row["maePercentagePoints"]["selectedImpact"] for row in scored]
    persistence_errors = [row["maePercentagePoints"]["baselinePersistence"] for row in scored]
    no_impact_errors = [row["maePercentagePoints"]["zeroImpact"] for row in scored]
    pair_counts = Counter((row["campaignId"], *row["pollIds"]) for row in scored)
    return {
        "schemaVersion": 1,
        "status": "descriptive_held_out_evaluation",
        "claimBoundary": (
            "Poll-pair prediction error comparison, not causal event-effect identification. "
            "Cases may share campaign, events, pollsters, and respondents; means are descriptive. "
            "Freeze times and receipt references are claimed and require independent authentication."
        ),
        "scoredCaseCount": len(scored),
        "caseCount": len(rows),
        "ineligibleCaseCount": len(rows) - len(scored),
        "blockerCounts": dict(sorted(blocker_counts.items())),
        "distinctCampaignCount": len(campaigns),
        "distinctPollPairCount": len(pair_counts),
        "reusedPollPairCaseCount": sum(count - 1 for count in pair_counts.values() if count > 1),
        "campaignIds": campaigns,
        "meanAbsoluteErrorPercentagePoints": {
            "selectedImpact": mean(selected_errors),
            # Retained for schema-v1 consumers written before the ontology
            # type/intensity precompute was integrated.
            "selectedObsv": mean(selected_errors),
            "zeroImpact": mean(no_impact_errors),
            "baselinePersistence": mean(persistence_errors),
        },
        "selectedMinusPersistenceMaePercentagePoints": mean(selected_errors) - mean(persistence_errors),
        "selectedMinusZeroImpactMaePercentagePoints": mean(selected_errors) - mean(no_impact_errors),
        "cases": rows,
    }


def _evaluate_case(case: Mapping[str, Any], *, tolerance: float) -> dict[str, Any]:
    case_id = str(case["caseId"])
    base = case.get("baselinePoll")
    later = case.get("followupPoll")
    comparison = case.get("scenarioComparison")
    blockers: list[str] = []
    if case.get("split") != "held_out":
        blockers.append("case_not_declared_held_out")
    if not isinstance(case.get("campaignId"), str) or not case.get("campaignId"):
        blockers.append("campaign_id_missing")
    if not isinstance(base, Mapping) or not isinstance(later, Mapping):
        blockers.append("baseline_or_followup_poll_missing")
    if not isinstance(comparison, Mapping):
        blockers.append("scenario_comparison_missing")
    if blockers:
        return {"caseId": case_id, "campaignId": case.get("campaignId"),
                "status": "ineligible", "blockers": blockers}

    baseline_run = comparison.get("selectedScenario")
    zero_run = comparison.get("zeroPersuasionScenario")
    if not isinstance(baseline_run, Mapping) or not isinstance(zero_run, Mapping):
        return _ineligible(case_id, case, "selected_and_zero_impact_runs_required")
    selected = replay_run_record(baseline_run)
    zero = replay_run_record(zero_run)
    if selected.get("zeroPersuasionComparison") is not False or zero.get("zeroPersuasionComparison") is not True:
        return _ineligible(case_id, case, "comparison_records_must_be_selected_and_zero_impact_runs")
    if selected["comparisonInvariant"]["baselineHash"] != zero["comparisonInvariant"]["baselineHash"]:
        return _ineligible(case_id, case, "selected_and_zero_runs_use_different_baselines")
    if selected["comparisonInvariant"]["eventPathHash"] != zero["comparisonInvariant"]["eventPathHash"]:
        return _ineligible(case_id, case, "selected_and_zero_runs_use_different_event_paths")
    if selected.get("validOtherFraction") != zero.get("validOtherFraction"):
        return _ineligible(case_id, case, "selected_and_zero_runs_use_different_valid_other_assumptions")

    basis = base.get("shareBasis")
    if basis not in {"registered_voters", "valid_votes"} or later.get("shareBasis") != basis:
        return _ineligible(case_id, case, "poll_share_basis_must_match_and_be_declared")
    if base.get("choiceUniverseVersion") != later.get("choiceUniverseVersion"):
        return _ineligible(case_id, case, "baseline_and_followup_choice_universe_version_differs")
    if base.get("pollster") != later.get("pollster"):
        return _ineligible(case_id, case, "pollster_differs_between_baseline_and_followup")
    for label, poll in (("baselinePoll", base), ("followupPoll", later)):
        if not isinstance(poll.get("pollId"), str) or not poll["pollId"]:
            return _ineligible(case_id, case, f"{label}_poll_id_missing")
        if not isinstance(poll.get("source"), str) or not poll["source"]:
            return _ineligible(case_id, case, f"{label}_source_provenance_missing")
    base_start, base_end = _date_window(base, "baselinePoll")
    follow_start, follow_end = _date_window(later, "followupPoll")
    if follow_start <= base_end:
        return _ineligible(case_id, case, "followup_fieldwork_must_start_after_baseline_fieldwork_ends")
    try:
        prediction_date = date.fromisoformat(str(case["scenarioPredictionDate"]))
    except (KeyError, ValueError):
        return _ineligible(case_id, case, "scenarioPredictionDate_must_be_declared")
    if prediction_date < base_end or prediction_date >= follow_start:
        return _ineligible(case_id, case, "scenario_prediction_date_must_follow_baseline_and_precede_followup_fieldwork")
    if basis == "valid_votes" and selected.get("validOtherFraction") is None:
        return _ineligible(case_id, case, "valid_vote_comparison_requires_declared_valid_other_fraction")
    run_as_of = selected.get("baseline", {}).get("metadata", {}).get("asOf")
    try:
        baseline_as_of = date.fromisoformat(run_as_of) if isinstance(run_as_of, str) else None
    except ValueError:
        baseline_as_of = None
    if baseline_as_of is None or baseline_as_of > prediction_date:
        return _ineligible(case_id, case, "scenario_baseline_reference_date_invalid")

    path = selected.get("eventPath")
    if not isinstance(path, list) or not path:
        return _ineligible(case_id, case, "event_path_missing")
    active = tuple(selected["baseline"]["activeCandidates"])
    if any(tuple(event["activeRosterBefore"]) != active or tuple(event["activeRosterAfter"]) != active
           for event in path):
        return _ineligible(case_id, case, "structural_candidate_changes_require_a_separate_withdrawal_evaluation")
    event_dates: list[date] = []
    for event in path:
        value = event.get("eventDate")
        if not isinstance(value, str):
            return _ineligible(case_id, case, "all_event_dates_must_be_known_for_poll_pair_cutoffs")
        event_date = date.fromisoformat(value)
        if not base_end < event_date <= prediction_date:
            return _ineligible(case_id, case, "every_event_must_fall_after_baseline_and_before_followup_fieldwork")
        event_dates.append(event_date)
    selected_statuses = {"selected_obsv_case", "selected_hierarchical_impact"}
    if any(item.get("response", {}).get("status") == "impact_unavailable" for item in selected["eventTrace"]):
        return _ineligible(case_id, case, "unavailable_impacts_make_held_out_path_incomplete")
    selected_cases = [item for item in selected["eventTrace"]
                      if item.get("response", {}).get("status") in selected_statuses
                      and item.get("impactIntensity") != "zero"
                      and item.get("response", {}).get("impactIntensity") != "zero"]
    if not selected_cases:
        return _ineligible(case_id, case, "no_precomputed_ordinary_impact_was_applied")
    data_cutoffs = [item.get("response", {}).get("dataCutoff") for item in selected_cases]
    if any(not isinstance(value, str) or date.fromisoformat(value[:10]) >= base_start for value in data_cutoffs):
        return _ineligible(case_id, case, "impact_case_data_was_not_available_by_baseline_fieldwork_start")
    for item in selected_cases:
        response = item.get("response", {})
        if response.get("status") == "selected_obsv_case":
            kind = response.get("matchKind")
            if kind == "exact_occurrence":
                inputs = selected.get("scenarioInputs", {}).get("eventImpacts", {})
                source = inputs.get(item.get("occurrenceId"), {}) if isinstance(inputs, Mapping) else {}
                occurrence = item.get("occurrenceId")
                if not isinstance(source, Mapping) or not isinstance(occurrence, str) or not occurrence or occurrence not in {source.get("caseId"), source.get("sourceEventId"), source.get("sourceOccurrenceId")}:
                    return _ineligible(case_id, case, "legacy_impact_lacks_exact_occurrence_identity")
            elif kind == "reviewed_analogue":
                reviewer, rationale = response.get("matchReviewer"), response.get("matchRationale")
                if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(rationale, str) or len(rationale.strip()) < 20:
                    return _ineligible(case_id, case, "legacy_analogue_review_provenance_missing")
            else:
                return _ineligible(case_id, case, "legacy_impact_lacks_reviewed_match")
        if response.get("status") == "selected_hierarchical_impact":
            try:
                matches_context = context_key(response.get("contextBinding")) == event_context_key(item.get("actors", ()), item.get("targets", ()), item.get("details", {}), item.get("weekIndex"), item.get("eventDate"), item.get("subjectId"))
            except ValueError:
                matches_context = False
            if not matches_context:
                return _ineligible(case_id, case, "impact_lacks_matching_reviewed_event_context")
            binding = response["contextBinding"]
            if response.get("matchReviewedAt") != binding["reviewedAt"] or response.get("matchReviewer") != binding["reviewer"]:
                return _ineligible(case_id, case, "impact_context_review_provenance_mismatch")
        if response.get("matchKind") == "reviewed_analogue" or response.get("contextBinding") is not None:
            reviewed_at = response.get("matchReviewedAt")
            try:
                review_date = _parse_timestamp(reviewed_at, "impact review").astimezone(ZoneInfo("Europe/Paris")).date() if isinstance(reviewed_at, str) else None
            except ValueError:
                review_date = None
            if review_date is None or review_date >= base_start:
                return _ineligible(case_id, case, "impact_context_or_analogue_review_was_not_frozen_by_baseline_fieldwork_start")

    baseline_observed = _share_vector(base.get("shares"), "baseline poll")
    follow_observed = _share_vector(later.get("shares"), "follow-up poll")
    if set(baseline_observed) != set(follow_observed):
        return _ineligible(case_id, case, "poll_choice_ids_differ_between_baseline_and_followup")
    if base["pollId"] == later["pollId"]:
        return _ineligible(case_id, case, "baseline_and_followup_poll_ids_must_differ")
    model_baseline = _poll_view(
        baseline_run, baseline_observed, basis=basis,
        valid_other_fraction=selected.get("validOtherFraction"),
        weekly_index=None,
    )
    if set(model_baseline) != set(baseline_observed) or _max_gap(model_baseline, baseline_observed) > tolerance:
        return _ineligible(case_id, case, "scenario_initial_state_does_not_match_baseline_poll")
    selected_prediction = _poll_view(
        selected, follow_observed, basis=basis,
        valid_other_fraction=selected.get("validOtherFraction"),
        weekly_index=len(selected["weekly"]) - 1,
    )
    zero_prediction = _poll_view(
        zero, follow_observed, basis=basis,
        valid_other_fraction=zero.get("validOtherFraction"),
        weekly_index=len(zero["weekly"]) - 1,
    )
    if set(selected_prediction) != set(follow_observed) or set(zero_prediction) != set(follow_observed):
        return _ineligible(case_id, case, "followup_poll_choice_ids_do_not_match_prediction")
    freeze_blockers = _check_case_freeze(case, comparison, selected, prediction_date, event_dates)
    if freeze_blockers:
        return {"caseId": case_id, "campaignId": case.get("campaignId"),
                "status": "ineligible", "blockers": freeze_blockers}
    return {
        "caseId": case_id,
        "campaignId": case.get("campaignId"),
        "status": "scored",
        "split": "held_out",
        "pollster": base["pollster"],
        "pollIds": [base.get("pollId"), later.get("pollId")],
        "scenarioPredictionDate": prediction_date.isoformat(),
        "freezeValidation": "inventory_checks_passed_receipts_unverified",
        "baselineFieldwork": [base_start.isoformat(), base_end.isoformat()],
        "followupFieldwork": [follow_start.isoformat(), follow_end.isoformat()],
        "eventDates": [item.isoformat() for item in event_dates],
        "appliedCaseIds": [item["response"].get("sourceCaseId") for item in selected_cases],
        "appliedEventTypes": [item.get("eventType") for item in selected_cases],
        "shareBasis": basis,
        "choiceDiagnosticsPercentagePoints": {
            choice: {
                "observedChange": 100 * (follow_observed[choice] - baseline_observed[choice]),
                "selectedPrediction": 100 * selected_prediction[choice],
                "observedFollowup": 100 * follow_observed[choice],
                "selectedError": 100 * (selected_prediction[choice] - follow_observed[choice]),
                "zeroImpactError": 100 * (zero_prediction[choice] - follow_observed[choice]),
                "persistenceError": 100 * (model_baseline[choice] - follow_observed[choice]),
            } for choice in sorted(follow_observed)
        },
        "maePercentagePoints": {
            "selectedImpact": _mae_pp(selected_prediction, follow_observed),
            "selectedObsv": _mae_pp(selected_prediction, follow_observed),
            "zeroImpact": _mae_pp(zero_prediction, follow_observed),
            "baselinePersistence": _mae_pp(model_baseline, follow_observed),
        },
    }


def _check_case_freeze(case: Mapping[str, Any], comparison: Mapping[str, Any],
                       selected: Mapping[str, Any], prediction_date: date,
                       event_dates: Sequence[date]) -> list[str]:
    """Bind a prospective inventory to the exact case and recompute impact matches.

    Hashes and claimed receipts do not authenticate dates or independent review.
    Legacy occurrence catalogs are not yet supported by this prospective gate.
    """
    plan = case.get("freezeInventory")
    if not isinstance(plan, Mapping):
        return ["prospective_freeze_inventory_required"]
    try:
        report = inspect_freeze(plan, root=ROOT)
    except (ValueError, TypeError, AttributeError):
        return ["prospective_freeze_inventory_invalid"]
    if report["blockers"]:
        return ["freeze_" + blocker for blocker in report["blockers"]]
    blockers = []
    for label in ("baselinePoll", "followupPoll"):
        actual, frozen = case[label], plan[label]
        fields = {"pollId": "pollId", "pollster": "pollster", "source": "sourceReference",
                  "fieldStart": "fieldStart", "fieldEnd": "fieldEnd",
                  "choiceUniverseVersion": "choiceUniverseVersion", "shareBasis": "shareBasis"}
        if any(actual.get(a) != frozen.get(b) for a, b in fields.items()):
            blockers.append(f"freeze_{label}_does_not_match_case")
    scenario = plan["scenarioFreeze"]
    scenario_path = Path(scenario["path"])
    scenario_path = scenario_path if scenario_path.is_absolute() else ROOT / scenario_path
    try:
        if json.loads(scenario_path.read_text(encoding="utf-8")) != comparison:
            blockers.append("freeze_scenario_record_does_not_match_case")
    except (OSError, ValueError):
        blockers.append("freeze_scenario_record_invalid")
    frozen_at = instant(scenario.get("claimedFrozenAt"))
    if frozen_at is None or frozen_at.astimezone(PARIS).date() != prediction_date:
        blockers.append("freeze_scenario_date_does_not_match_prediction_date")
    if frozen_at and any(day > frozen_at.astimezone(PARIS).date() for day in event_dates):
        blockers.append("freeze_scenario_precedes_event")

    artifact_path = Path(plan["impactArtifact"]["path"])
    artifact_path = artifact_path if artifact_path.is_absolute() else ROOT / artifact_path
    try:
        artifact = load_precompute_artifact(artifact_path)
        if selected.get("choiceUniverseVersion") != artifact.get("choiceUniverseVersion"):
            blockers.append("freeze_impact_choice_universe_mismatch")
        impacts = selected["scenarioInputs"]["eventImpacts"]
        choices = set(selected["baseline"]["shares"])
        for event in selected["eventPath"]:
            stored = impacts.get(event["occurrenceId"], {})
            if stored.get("status") != "selected_hierarchical_impact":
                blockers.append("freeze_non_hierarchical_or_missing_impact_input")
                break
            obj = SimpleNamespace(event_type=event["eventType"], impact_intensity=event.get("impactIntensity"),
                                  impact_intensity_basis=event.get("impactIntensityBasis"),
                                  actors=event.get("actors", []), targets=event.get("targets", []),
                                  details=event.get("details", {}), week_index=event.get("weekIndex"),
                                  event_date=event.get("eventDate"), subject_id=event.get("subjectId"),
                                  active_after=event.get("activeRosterAfter", []))
            expected = _lookup_hierarchical_case(obj, choices, artifact, choice_universe_version=selected["choiceUniverseVersion"])
            fields = ("status", "eventType", "category", "caseId", "delta", "contextBinding", "matchKind",
                      "matchReviewer", "matchReviewedAt", "hierarchyScope", "impactIntensity",
                      "impactIntensityBasis", "dataCutoff", "evidenceGrade", "sourceCatalogVersion",
                      "sourceCatalogSha256", "otherChoiceTreatment")
            if expected is None or any(stored.get(field) != expected.get(field) for field in fields):
                blockers.append("freeze_applied_impact_does_not_match_artifact")
                break
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        blockers.append("freeze_impact_artifact_or_scenario_inputs_invalid")
    return blockers


def build_current_readiness_report(*, catalog_path: Path = DEFAULT_CATALOG) -> dict[str, Any]:
    catalog, catalog_hash = load_catalog(catalog_path)
    paired_artifact = load_precompute_artifact(DEFAULT_PRECOMPUTE)
    paired_metadata = paired_artifact["metadata"]
    paired_candidates = set(paired_metadata["choiceIds"]) - {"abstention", "other"}
    paired_cutoff = date.fromisoformat(str(paired_metadata["dataCutoff"])[:10])
    incoming_polls = []
    archive_rows = []
    all_poll_dates: list[date] = []
    all_candidate_names: set[str] = set()
    for path in POLL_ARCHIVES:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        polls = [row for row in data.get("sondages", []) if isinstance(row, Mapping) and isinstance(row.get("s"), Mapping)]
        dates = [date.fromisoformat(row["d"]) for row in polls if isinstance(row.get("d"), str)]
        candidates = {name for row in polls for name in row.get("s", {})}
        all_poll_dates.extend(dates)
        all_candidate_names.update(candidates)
        archive_rows.append({"path": str(path.relative_to(ROOT)), "year": data.get("annee"),
                             "pollCount": len(polls), "firstFieldDate": min(dates).isoformat() if dates else None,
                             "lastFieldDate": max(dates).isoformat() if dates else None,
                             "shareBasis": "valid_votes"})
    source_choice_ids = set(catalog["choiceIds"]) - {"abstention"}
    incoming_summary: dict[str, Any] = {
        "path": str(INCOMING_POLLS.relative_to(ROOT)),
        "pollCount": 0,
        "latestFieldworkEnd": None,
        "exactCatalogRosterPollCount": 0,
        "samePollsterNonOverlappingExactRosterPairsWithin45Days": 0,
        "samePollsterNonOverlappingExactRosterPairsAfterCatalogCutoff": 0,
        "shareBasis": "valid_votes",
        "eligibleHeldOutPairCount": 0,
    }
    if INCOMING_POLLS.exists():
        incoming = json.loads(INCOMING_POLLS.read_text(encoding="utf-8"))
        polls = incoming.get("polls", []) if isinstance(incoming, Mapping) else []
        if not isinstance(polls, list):
            raise ValueError("incoming poll panel must contain a polls list")
        incoming_polls = polls
        exact_roster = []
        all_ends: list[date] = []
        for poll in polls:
            if not isinstance(poll, Mapping):
                continue
            names = set(poll.get("candidateShares", {})) if isinstance(poll.get("candidateShares"), Mapping) else set()
            if names == source_choice_ids:
                exact_roster.append(poll)
            try:
                all_ends.append(date.fromisoformat(str(poll["fieldworkEnd"])))
            except (KeyError, ValueError):
                continue
        exact_roster.sort(key=lambda poll: str(poll.get("fieldworkStart", "")))
        pair_count = 0
        pair_count_after_cutoff = 0
        catalog_cutoff = date.fromisoformat(str(catalog["source"]["dataCutoff"])[:10])
        for index, first in enumerate(exact_roster):
            try:
                first_start = date.fromisoformat(str(first["fieldworkStart"]))
                first_end = date.fromisoformat(str(first["fieldworkEnd"]))
            except (KeyError, ValueError):
                continue
            for second in exact_roster[index + 1:]:
                try:
                    second_start = date.fromisoformat(str(second["fieldworkStart"]))
                    second_end = date.fromisoformat(str(second["fieldworkEnd"]))
                    gap = (second_start - first_end).days
                except (KeyError, ValueError):
                    continue
                if first.get("pollster") == second.get("pollster") and 0 < gap <= 45:
                    pair_count += 1
                    if first_start > catalog_cutoff and second_start > catalog_cutoff and second_end > catalog_cutoff:
                        pair_count_after_cutoff += 1
        incoming_summary.update({
            "pollCount": len(polls),
            "latestFieldworkEnd": max(all_ends).isoformat() if all_ends else None,
            "exactCatalogRosterPollCount": len(exact_roster),
            "samePollsterNonOverlappingExactRosterPairsWithin45Days": pair_count,
            "samePollsterNonOverlappingExactRosterPairsAfterCatalogCutoff": pair_count_after_cutoff,
        })
    blockers = [
        "available poll sources provide valid-vote candidate shares, not registered-voter baseline and outcomes",
        "incoming polls omit some candidate share mass, so a valid-vote denominator or residual cannot be inferred safely",
        "no held-out poll pair with compatible denominator, frozen impact inputs, and replayable scenario records is present",
    ]
    if incoming_summary["samePollsterNonOverlappingExactRosterPairsAfterCatalogCutoff"] == 0:
        blockers.append(
            "no same-pollster exact-roster baseline/follow-up pair has both fieldwork windows after the obsv catalog data cutoff"
        )
    return {
        "schemaVersion": 1,
        "status": "blocked_no_eligible_poll_pairs",
        "claimBoundary": "No impact accuracy score is computed from incompatible archive data.",
        "catalogVersion": catalog["catalogVersion"],
        "catalogSha256": catalog_hash,
        "catalogDataCutoff": catalog["source"]["dataCutoff"],
        "catalogChoiceIds": sorted(source_choice_ids),
        "pairedArtifactScreen": {
            "artifactVersion": paired_artifact["artifactVersion"],
            "artifactSha256": sha256(DEFAULT_PRECOMPUTE.read_bytes()).hexdigest(),
            "dataCutoff": paired_cutoff.isoformat(),
            "choiceUniverseVersion": paired_artifact["choiceUniverseVersion"],
            "interpretation": "Potential pairs only; denominator, provenance, prospective freeze and replay eligibility are not established.",
            **screen_post_cutoff_pairs(incoming_polls, paired_candidates, paired_cutoff),
        },
        "archives": archive_rows,
        "incomingPollPanel": incoming_summary,
        "archivedPollLatestFieldDate": max(all_poll_dates).isoformat() if all_poll_dates else None,
        "overlappingCandidateNamesMatchCatalogIds": sorted(all_candidate_names & source_choice_ids),
        "eligiblePollPairCount": 0,
        "blockers": blockers,
        "requiredCaseContract": {
            "split": "held_out",
            "polls": "same pollster, exact choice-universe version and share basis; baseline fieldwork ends before all events; all events end before follow-up fieldwork starts",
            "scenario": "saved selected and zero-impact records replay successfully; baseline exactly matches the first poll; ordinary impacts reference exact or reviewed occurrence-level cases",
            "provenance": "each applied impact catalog dataCutoff precedes baseline fieldwork",
        },
    }


def _poll_view(run: Mapping[str, Any], observed: Mapping[str, float], *, basis: str,
               valid_other_fraction: float | None, weekly_index: int | None) -> dict[str, float]:
    if basis == "registered_voters":
        if weekly_index is None:
            return {key: float(value) for key, value in run["baseline"]["shares"].items()}
        return {key: float(value) for key, value in run["weekly"][weekly_index]["sharesAfter"].items()}
    active = tuple(run["baseline"]["activeCandidates"])
    if weekly_index is None:
        shares = run["baseline"]["shares"]
    else:
        shares = run["weekly"][weekly_index]["sharesAfter"]
        active = tuple(run["weekly"][weekly_index]["activeCandidates"])
    baseline = OpinionBaseline(
        shares=dict(shares), active_candidates=active,
        inactive_candidates=tuple(run["baseline"]["inactiveCandidates"]),
        choice_universe_version=str(run["choiceUniverseVersion"]), metadata=dict(run["baseline"]["metadata"]),
    )
    view = valid_vote_view(baseline, valid_other_fraction=valid_other_fraction)
    if view is None:
        raise ValueError("valid-vote scenario view could not be calculated")
    return view


def _share_vector(value: object, label: str) -> dict[str, float]:
    if not isinstance(value, Mapping) or not value:
        raise ValueError(f"{label} shares must be a non-empty mapping")
    vector = {str(key): float(item) for key, item in value.items()}
    if any(not math.isfinite(item) or item < 0 or item > 1 for item in vector.values()):
        raise ValueError(f"{label} contains an invalid share")
    if abs(math.fsum(vector.values()) - 1.0) > 1e-6:
        raise ValueError(f"{label} shares must sum to one")
    return vector


def _date_window(poll: Mapping[str, Any], label: str) -> tuple[date, date]:
    try:
        start = date.fromisoformat(str(poll["fieldStart"]))
        end = date.fromisoformat(str(poll["fieldEnd"]))
    except (KeyError, ValueError) as exc:
        raise ValueError(f"{label} requires ISO fieldStart and fieldEnd") from exc
    if end < start:
        raise ValueError(f"{label} fieldEnd precedes fieldStart")
    return start, end


def _mae_pp(predicted: Mapping[str, float], observed: Mapping[str, float]) -> float:
    return mean(abs(predicted[key] - observed[key]) * 100 for key in observed)


def _max_gap(left: Mapping[str, float], right: Mapping[str, float]) -> float:
    return max((abs(left[key] - right[key]) for key in right), default=0.0)


def _ineligible(case_id: str, case: Mapping[str, Any], reason: str) -> dict[str, Any]:
    return {"caseId": case_id, "campaignId": case.get("campaignId"),
            "status": "ineligible", "blockers": [reason]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES,
                        help="JSON {schemaVersion:1,cases:[...]} of held-out, aligned poll pairs")
    parser.add_argument("--output", type=Path,
                        help="report output (defaults to the evaluation or readiness artifact as appropriate)")
    parser.add_argument("--readiness", action="store_true",
                        help="inspect included poll archives and emit the current data gate")
    args = parser.parse_args()
    if args.readiness:
        report = build_current_readiness_report()
        output_path = args.output or DEFAULT_READINESS_OUTPUT
    elif not args.cases.exists():
        report = evaluate_cases([])
        output_path = args.output or DEFAULT_OUTPUT
    else:
        source = json.loads(args.cases.read_text(encoding="utf-8"))
        if not isinstance(source, Mapping) or source.get("schemaVersion") != 1 or not isinstance(source.get("cases"), list):
            raise SystemExit("evaluation cases file must use schemaVersion 1 and a cases list")
        report = evaluate_cases(source["cases"])
        output_path = args.output or DEFAULT_OUTPUT
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "output": str(output_path),
                      "scoredCaseCount": report.get("scoredCaseCount", 0),
                      "eligiblePollPairCount": report.get("eligiblePollPairCount", 0)}, indent=2))


if __name__ == "__main__":
    main()
