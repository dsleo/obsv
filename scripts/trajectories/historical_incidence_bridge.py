"""Reconcile existing historical collection outputs with incidence-gate inputs.

This bridge inventories and hashes evidence already present in the repository.
It does not promote partial source acquisition or provisional actor histories to
complete event incidence. The canonical incidence gate remains authoritative.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

from scripts.trajectories.historical_benchmark import DEFAULT_OUT, check_bundle

ROOT = Path(__file__).resolve().parents[2]
EVENTS = DEFAULT_OUT
COMPLETION = EVENTS / "completion"
RUNS = ROOT / "data/trajectories/runs"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build() -> dict:
    canonical = check_bundle(EVENTS)
    reconciliation_path = COMPLETION / "daily-observation-panel-reconciliation.json"
    panel_path = COMPLETION / "daily-observation-panel-reconciled.jsonl"
    agent_exposure_path = COMPLETION / "agent-tuning-2026-12-16/actor-state-exposure-proposals.json"
    completion_manifest_path = COMPLETION / "completion-manifest.json"
    reconciliation = json.loads(reconciliation_path.read_text())
    completion_manifest = json.loads(completion_manifest_path.read_text())
    panel = jsonl(panel_path)
    exposure = json.loads(agent_exposure_path.read_text())

    # Verify each input against the upstream completion manifest before using
    # its reported state. The manifest itself is provenance, not acceptance.
    artifact_hashes = completion_manifest.get("artifacts", {})
    checked = {}
    for path in (panel_path, reconciliation_path, agent_exposure_path):
        rel = path.relative_to(COMPLETION).as_posix()
        expected = artifact_hashes.get(rel)
        actual = sha256(path)
        # The agent-tuning derivative is outside the completion manifest's
        # artifact set. Record its live hash, but do not claim upstream
        # manifest verification for it.
        if rel != "agent-tuning-2026-12-16/actor-state-exposure-proposals.json" and expected is None:
            raise ValueError(f"completion manifest missing required artifact {rel}")
        if expected is not None and expected != actual:
            raise ValueError(f"completion manifest hash mismatch for {rel}")
        checked[str(path.relative_to(EVENTS))] = actual

    days_by_campaign = Counter(row.get("campaignId") for row in panel)
    panel_complete = sum(row.get("panelComplete") is True for row in panel)
    accepted_days = sum(row.get("independentStatus") == "accepted" for row in panel)
    complete_totals = sum(type(row.get("completeObservedTotal")) is int for row in panel)
    exposure_rows = exposure.get("actorKeys")
    if not isinstance(exposure_rows, list):
        raise ValueError("exposure proposal must contain actorKeys")
    status_counts = Counter(row.get("statusCoverage") or "unspecified" for row in exposure_rows)
    null_full_histories = sum(
        row.get("statusHistoryComplete") is not True
        or not isinstance(row.get("verifiedAtRiskExposure"), dict)
        for row in exposure_rows
    )
    risk_register = jsonl(EVENTS / "benchmark/risk-register.jsonl")
    proposal_keys = [(row.get("campaignId"), row.get("actorId")) for row in exposure_rows]
    risk_keys = {(row["campaignId"], row["actorId"]) for row in risk_register}
    if len(set(proposal_keys)) != len(proposal_keys) or set(proposal_keys) != risk_keys:
        raise ValueError("exposure proposal keys do not reconcile with canonical risk register")
    canonical_risk_rows = len(risk_register)
    source_listing_path = RUNS / "france-wcep-listing-benchmark-2026-12-16-v2/summary.json"
    source_listing = json.loads(source_listing_path.read_text()) if source_listing_path.exists() else None
    lower_bound_path = EVENTS / "benchmark/france-2017-20-week-daily-canonical-counts.csv"
    with lower_bound_path.open(encoding="utf-8", newline="") as handle:
        lower_bound_rows = list(csv.DictReader(handle))
    count_ready = canonical["readiness"]["countReady"]
    incidence_ready = canonical["readiness"]["incidenceReady"]
    return {
        "schemaVersion": 1,
        "status": "incidence_gate_ready_existing_inputs_reconciled" if incidence_ready else "incidence_gate_blocked_existing_inputs_reconciled",
        "claimBoundary": "This bridge integrates existing source collection, lower-bound annotations, and actor-status proposals as provenance-linked diagnostics. It does not create complete observed counts or verified exposure.",
        "canonicalGate": {
            "readiness": canonical["readiness"],
            "countReady": count_ready,
            "incidenceReady": incidence_ready,
            "canonicalRiskRows": canonical_risk_rows,
        },
        "sourceCoverage": {
            "reconciliationStatus": reconciliation.get("status"),
            "auditRunId": reconciliation.get("auditRunId"),
            "targetPanelDays": reconciliation.get("targetPanelDays"),
            "daysWithAnyAuditEvidence": reconciliation.get("targetDaysWithAnyAuditEvidence"),
            "sourceFrameCompleteDays": reconciliation.get("sourceFrameCompleteDays"),
            "independentlyAcceptedDays": reconciliation.get("independentlyAcceptedDays"),
            "reconciledPanelRows": len(panel),
            "reconciledPanelRowsByCampaign": dict(days_by_campaign),
            "rowsPanelComplete": panel_complete,
            "rowsIndependentlyAccepted": accepted_days,
            "rowsWithCompleteTotals": complete_totals,
            "sourceListingBenchmark": ({
                "status": source_listing.get("status"),
                "target": source_listing.get("target"),
                "limitations": source_listing.get("limitations"),
                "path": str(source_listing_path.relative_to(ROOT)),
                "sha256": sha256(source_listing_path),
            } if source_listing else None),
        },
        "actorExposure": {
            "proposalSource": str(agent_exposure_path.relative_to(ROOT)),
            "proposalSha256": sha256(agent_exposure_path),
            "proposalRowCount": len(exposure_rows),
            "completionManifestListed": "agent-tuning-2026-12-16/actor-state-exposure-proposals.json" in artifact_hashes,
            "proposalStatusCounts": dict(status_counts),
            "unknownStatusDaysByCampaign": {
                campaign: sum(row.get("unknownStatusDays", 0) for row in exposure_rows if row.get("campaignId") == campaign)
                for campaign in sorted({row["campaignId"] for row in exposure_rows})
            },
            "proposalRowsWithAllTypeExposureValues": sum(
                bool(row.get("proposedTypeSpecificExposure")) and all(
                    type(value.get("fullCampaignEligibleDays")) is int
                    for value in row["proposedTypeSpecificExposure"].values()
                ) for row in exposure_rows
            ),
            "rowsMissingCompleteHistoryOrExposure": null_full_histories,
            "canonicalRiskRowsMissingVerifiedExposure": canonical["readiness"]["unverifiedRiskRows"],
            "claimBoundary": "Agent-derived exposure proposals are diagnostic tuning inputs. They are not promoted to verified risk histories by this bridge.",
        },
        "lowerBoundSeries": {
            "path": str(lower_bound_path.relative_to(ROOT)),
            "sha256": sha256(lower_bound_path),
            "rows": len(lower_bound_rows),
            "rateFitEligibleRows": sum(row.get("rate_fit_eligible") == "true" for row in lower_bound_rows),
            "crpsEligibleRows": sum(row.get("crps_eligible") == "true" for row in lower_bound_rows),
            "claimBoundary": "2017 curated annotation lower bounds; missing annotation is not a verified zero.",
        },
        "inputHashes": {
            **checked,
            "completion/completion-manifest.json": sha256(completion_manifest_path),
            "benchmark/readiness.json": sha256(EVENTS / "benchmark/readiness.json"),
        },
        "blockers": canonical["readiness"]["incidenceBlockers"],
        "acceptedProcessPolicy": {
            "ownerDecision": "Existing coverage and actor exposure processes accepted; no additional independent review requested.",
            "currentGateCompatibility": "The canonical input contract still requires separate independent reviewer fields. An owner-accepted input contract is needed when actual complete exports become available; no reviewer identities are inferred here.",
            "missingEvidence": "No complete daily totals or complete actor/type exposure exports are present in this checkout; changing the review policy cannot supply these values.",
        },
        "nextEvidence": [
            "Complete and reconcile the declared source panel for the target days, recording actual complete totals and explicit zeros.",
            "Provide full campaign actor status histories and type-specific eligible-day exposure for all canonical risk keys, using the accepted existing process and its source receipts.",
            "Resolve occurrence identity/coding evidence required by the canonical policy before incidence scoring.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=RUNS / "historical-incidence-input-bridge-2026-12-17/summary.json")
    args = parser.parse_args()
    result = build()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "incidenceReady": result["canonicalGate"]["incidenceReady"], "blockers": result["blockers"]}, indent=2))


if __name__ == "__main__":
    main()
