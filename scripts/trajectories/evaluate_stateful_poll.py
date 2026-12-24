"""Score a frozen stateful panel path against a compatible registered-voter poll pair.

This separate, deliberately narrow contract supports direct online responses only.
Cache and paired-precompute provenance need independent verification before they can
be scored here. Claimed freeze receipts and provider provenance are not authenticated.
"""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from typing import Mapping

from scripts.trajectories.coupled_simulation import _hash_json
from scripts.trajectories.evaluate_opinion_impacts import _share_vector, _date_window, _max_gap, _mae_pp
from scripts.trajectories.persona_panel import replay_panel_trace
from scripts.trajectories.prospective_poll_preflight import ROOT, PARIS, inspect, instant

MECHANISM = "stateful_weighted_persona_panel_with_explicit_exposure"


def evaluate(case: Mapping) -> dict:
    """Return an ineligible result on malformed or insufficient submitted evidence."""
    try:
        return _evaluate(case)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, IndexError) as exc:
        return {"status": "ineligible", "blockers": [str(exc)], "releaseReady": False}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _evaluate(case):
    require(case.get("split") == "held_out" and bool(case.get("campaignId")) and bool(case.get("caseId")), "held_out_case_and_campaign_ids_required")
    base, follow = case["baselinePoll"], case["followupPoll"]
    require(base.get("shareBasis") == follow.get("shareBasis") == "registered_voters", "complete_registered_voter_polls_required")
    require(bool(base.get("pollster")) and base.get("pollster") == follow.get("pollster"), "matching_pollster_required")
    require(bool(base.get("pollId")) and bool(follow.get("pollId")) and base["pollId"] != follow["pollId"], "distinct_poll_ids_required")
    require(bool(base.get("source")) and bool(follow.get("source")), "poll_sources_required")
    start, end = _date_window(base, "baseline")
    follow_start, _ = _date_window(follow, "followup")
    prediction = date.fromisoformat(case["scenarioPredictionDate"])
    require(end <= prediction < follow_start and end < follow_start, "invalid_poll_prediction_chronology")
    observed0 = _share_vector(base["shares"], "baseline")
    observed1 = _share_vector(follow["shares"], "followup")
    require(set(observed0) == set(observed1), "poll_choice_ids_differ")

    comparison = case["scenarioComparison"]
    selected, zero = comparison["selectedScenario"], comparison["zeroPersuasionScenario"]
    for run in (selected, zero):
        require(run.get("opinionResponseMechanism") == MECHANISM, "stateful_panel_records_required")
        require(run.get("recordHash") == _hash_json({k: v for k, v in run.items() if k != "recordHash"}), "record_hash_mismatch")
        require(run.get("choiceUniverseVersion") == base.get("choiceUniverseVersion") == follow.get("choiceUniverseVersion"), "choice_universe_mismatch")
        require(run.get("baseline", {}).get("shares") == selected["baseline"]["shares"], "baseline_mismatch")
        replay_panel_trace(run)
        path, trace = run["eventPath"], run["eventTrace"]
        require(bool(path) and len(path) == len(trace), "event_path_trace_mismatch")
        require(all(all(row.get(k) == v for k, v in event.items()) for event, row in zip(path, trace)), "event_path_trace_mismatch")
        require(run.get("pathHash") == _hash_json(path), "event_path_hash_mismatch")
        require(bool(run.get("weekly")), "weekly_output_required")
    require(selected.get("persuasionEnabled") is True and zero.get("persuasionEnabled") is False, "selected_and_zero_records_required")
    require(selected["eventPath"] == zero["eventPath"], "same_event_path_required")
    sp, zp = selected["scenarioInputs"]["personaPanel"], zero["scenarioInputs"]["personaPanel"]
    require(all(sp.get(k) == zp.get(k) for k in ("initialStates", "weights", "choices", "initialFingerprint", "weightBasis")), "same_initial_panel_required")
    require(_max_gap(selected["baseline"]["shares"], observed0) <= 1e-8 and set(selected["baseline"]["shares"]) == set(observed0), "scenario_baseline_must_match_poll")
    active = selected["baseline"]["activeCandidates"]
    require(all(set(e.get("activeRosterBefore", [])) == set(active) and set(e.get("activeRosterAfter", [])) == set(active) for e in selected["eventPath"]), "roster_changes_require_separate_evaluation")
    require(date.fromisoformat(selected["baseline"]["metadata"]["asOf"]) <= prediction, "baseline_reference_date_invalid")
    for event in selected["eventPath"]:
        event_date = date.fromisoformat(event["eventDate"])
        require(end < event_date <= prediction, "event_date_outside_prediction_window")
    updates = []
    for row in selected["eventTrace"]:
        response = row["response"]
        require(response.get("status") != "impact_unavailable", "unavailable_response")
        transition = response["transition"]
        if transition.get("kind") == "persona_panel_update" and row.get("impactIntensity") != "zero":
            require(transition.get("positiveExposureWeight", 0) > 0, "positive_exposure_required")
            sources = transition.get("responseSources", {})
            require(bool(sources) and set(sources.values()) == {"online_obsv"}, "only_direct_online_responses_supported")
            require(isinstance(transition.get("obsvProvider"), Mapping) and bool(transition.get("exposurePolicy")), "provider_and_exposure_provenance_required")
            updates.append(row)
    require(bool(updates), "nonzero_intensity_response_required")
    require(all(row["response"]["transition"].get("kind") != "persona_panel_update" for row in zero["eventTrace"]), "zero_comparator_contains_panel_update")
    final = replay_panel_trace(selected)["finalShares"]
    zero_final = replay_panel_trace(zero)["finalShares"]
    require(selected["weekly"][-1]["sharesAfter"] == final and zero["weekly"][-1]["sharesAfter"] == zero_final, "weekly_final_mismatch")
    plan = case["freezeInventory"]
    report = inspect(plan, root=ROOT)
    require(not report["blockers"], "prospective_freeze_inventory_blocked:" + ",".join(report["blockers"]))
    for label in ("baselinePoll", "followupPoll"):
        poll, frozen = case[label], plan[label]
        for field, frozen_field in (("pollId", "pollId"), ("pollster", "pollster"), ("source", "sourceReference"), ("fieldStart", "fieldStart"), ("fieldEnd", "fieldEnd"), ("choiceUniverseVersion", "choiceUniverseVersion"), ("shareBasis", "shareBasis")):
            require(poll.get(field) == frozen.get(frozen_field), "frozen_poll_mismatch")
    frozen = plan["scenarioFreeze"]
    path = Path(frozen["path"])
    path = path if path.is_absolute() else ROOT / path
    require(json.loads(path.read_text()) == comparison, "frozen_comparison_mismatch")
    at = instant(frozen["claimedFrozenAt"])
    require(at is not None and at.astimezone(PARIS).date() == prediction, "scenario_freeze_date_mismatch")
    # The operational configuration must be independently frozen with the
    # protocol before baseline fieldwork. A hash binds it, not its truth.
    config = plan["statefulConfiguration"]
    cp = Path(config["path"])
    cp = cp if cp.is_absolute() else ROOT / cp
    require(sha256(cp.read_bytes()).hexdigest() == config.get("sha256"), "stateful_configuration_hash_mismatch")
    frozen_at = instant(config.get("claimedFrozenAt"))
    require(frozen_at is not None and frozen_at.astimezone(PARIS).date() < start and bool(config.get("independentReceiptReference")), "stateful_configuration_freeze_required")
    configuration = json.loads(cp.read_text())
    require(configuration.get("panelInitialFingerprint") == sp["initialFingerprint"], "frozen_panel_fingerprint_mismatch")
    require(all(configuration.get(k) for k in ("providerModel", "promptSha256", "exposurePlanSha256", "codeVersion")), "stateful_configuration_incomplete")
    for row in updates:
        transition = row["response"]["transition"]
        provider, exposure = transition["obsvProvider"], transition["exposurePolicy"]
        require(provider.get("model") == configuration["providerModel"] and provider.get("promptSha256") == configuration["promptSha256"] and provider.get("codeVersion") == configuration["codeVersion"], "provider_configuration_not_bound_to_trace")
        require(exposure.get("planSha256") == configuration["exposurePlanSha256"], "exposure_configuration_not_bound_to_trace")
    manifest_path = Path(plan["codeManifest"]["path"])
    manifest_path = manifest_path if manifest_path.is_absolute() else ROOT / manifest_path
    manifest = json.loads(manifest_path.read_text())
    required = {"scripts/trajectories/evaluate_stateful_poll.py", "scripts/trajectories/persona_panel.py", "scripts/trajectories/coupled_simulation.py", "scripts/trajectories/obsv-panel-bridge.ts", "pipeline/radar/probabilisticResponse.ts"}
    require(required.issubset({entry["path"] for entry in manifest["files"]}), "stateful_code_manifest_incomplete")
    return {"status": "scored", "caseId": case["caseId"], "campaignId": case["campaignId"],
            "mechanism": "stateful_persona_panel", "shareBasis": "registered_voters", "releaseReady": False,
            "maePercentagePoints": {"selectedImpact": _mae_pp(final, observed1), "zeroImpact": _mae_pp(zero_final, observed1), "baselinePersistence": _mae_pp(observed0, observed1)},
            "claimBoundary": "Descriptive poll prediction, not event causation or voter validation. Freeze receipts and provider provenance require independent authentication; uncertainty is not modeled."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(json.loads(args.case.read_text()))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    if result["status"] != "scored":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
