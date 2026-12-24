"""Join audited source-access evidence to the daily panel without certifying coverage.

The audit ledger is a draft inventory. Its receipts can substantiate archive or
article access, but not exhaustive search, a complete count, or a zero.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
import gzip
import json
from pathlib import Path

from scripts.trajectories.historical_events import DEFAULT_OUT
from scripts.trajectories.historical_selection import select_occurrences
from scripts.trajectories.historical_window_completion import archive_days


AUDIT_PATH = Path("completion/agent-review-drafts/panel-coverage-gpt-6.1-sol-rerun.jsonl")
PANEL_PATH = Path("completion/daily-observation-panel.jsonl")
OUTPUT_PATH = Path("completion/daily-observation-panel-reconciled.jsonl")
REPORT_PATH = Path("completion/daily-observation-panel-reconciliation.json")
AUDIT_INPUTS = {
    "benchmark/observation-protocol-v2.json",
    "campaigns.json",
    "completion/daily-observation-panel.jsonl",
    "completion/source-acquisition-receipts.jsonl",
    "completion/window-readiness.json",
    "evaluation-policy.json",
    "source-panel.json",
}
LIVE_INPUTS = {
    "annotations/actors.json",
    "annotations/occurrences.json",
    "benchmark/counting-policy-presidential-20-week-v2.json",
    "benchmark/observation-protocol-v2.json",
    "benchmark/observations.jsonl.gz",
    "benchmark/non-election-wcep/manifest.json",
    "completion/daily-observation-panel.jsonl",
    "completion/source-acquisition-receipts.jsonl",
    "completion/window-readiness.json",
    "campaigns.json",
    "evaluation-policy.json",
    "manifest.json",
    "source-panel.json",
}
CODE_INPUTS = (
    "scripts/trajectories/historical_events.py",
    "scripts/trajectories/historical_selection.py",
    "scripts/trajectories/historical_benchmark.py",
    "scripts/trajectories/historical_window_completion.py",
    "scripts/trajectories/ontology.py",
    "scripts/trajectories/reconcile_daily_observation_panel.py",
)


def read_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_lines(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows))


def reconcile(events: Path = DEFAULT_OUT, *, output_dir: Path | None = None) -> dict:
    events = Path(events)
    panel_path, audit_path = events / PANEL_PATH, events / AUDIT_PATH
    panel, audit = read_lines(panel_path), read_lines(audit_path)
    if not audit or audit[0].get("recordKind") != "audit_scope":
        raise ValueError("Coverage audit ledger is missing its scope/header record")
    header = audit[0]
    expected_inputs = header.get("inputHashes", {})
    if set(expected_inputs) != AUDIT_INPUTS:
        raise ValueError("Coverage audit input set does not match expected provenance")
    for relative, expected in expected_inputs.items():
        actual = sha256((events / relative).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Stale coverage audit input: {relative}")
    panel_index = {(row["campaignId"], row["date"]): row for row in panel}
    if len(panel_index) != len(panel):
        raise ValueError("Duplicate date in generated observation panel")
    evaluation_policy = json.loads((events / "evaluation-policy.json").read_text())
    counting_policy_id = json.loads((events / "benchmark/counting-policy-presidential-20-week-v2.json").read_text())["policyId"]
    source_domains = [source["domain"] for source in json.loads((events / "source-panel.json").read_text())["sources"]]
    campaign_rows = json.loads((events / "campaigns.json").read_text())["campaigns"]
    campaigns = {row["id"]: row for row in campaign_rows if row["id"] in evaluation_policy["targetCampaignIds"]}
    if set(campaigns) != set(evaluation_policy["targetCampaignIds"]):
        raise ValueError("An evaluation target campaign definition is missing")
    target_keys = []
    for campaign_id, campaign in campaigns.items():
        start, end = date.fromisoformat(campaign["start"]), date.fromisoformat(campaign["end"])
        target_keys.extend((campaign_id, (start + timedelta(days=offset)).isoformat())
                           for offset in range((end - start).days + 1))
    target_key_set = set(target_keys)
    draft_ids = [row.get("draftRecordId") for row in audit]
    if None in draft_ids or len(draft_ids) != len(set(draft_ids)):
        raise ValueError("Missing or duplicate coverage audit draft ID")
    if any(row.get("canonicalMutationAuthorized") is not False for row in audit):
        raise ValueError("Coverage audit ledger cannot authorize canonical changes")

    by_day: dict[tuple[str, str], list[dict]] = defaultdict(list)
    unmatched: list[str] = []
    for evidence in audit[1:]:
        key = (evidence.get("campaignId"), evidence.get("date"))
        if key in target_key_set:
            by_day[key].append(evidence)
        elif evidence.get("date") is not None and evidence.get("campaignId") in header.get("targetCampaignIds", []):
            unmatched.append(evidence["draftRecordId"])

    discovery_days = archive_days(events)
    channels_by_day: dict[tuple[str, str], list[dict]] = defaultdict(list)
    observations_path = events / "benchmark/observations.jsonl.gz"
    with gzip.open(observations_path, "rt") as stream:
        for line in stream:
            item = json.loads(line)
            key = (item["campaignId"], item["date"])
            if key[0] in campaigns:
                channels_by_day[key].append(item)

    canonical_by_day: Counter[tuple[str, str]] = Counter()
    for campaign_id, campaign in campaigns.items():
        start, end = date.fromisoformat(campaign["start"]), date.fromisoformat(campaign["end"])
        occurrences = select_occurrences(events, campaign_id, start, end, supported_only=False)
        canonical_by_day.update((campaign_id, row["occurred"]["startDate"]) for row in occurrences)

    reconciled = []
    for key in sorted(target_keys):
        original = panel_index.get(key)
        rows = by_day.get(key, [])
        refs = []
        for item in rows:
            refs.append({field: item[field] for field in (
                "draftRecordId", "recordKind", "channel", "receiptId", "sourceRecordIds",
                "accessStatus", "insideFrozenOutletFrame", "dateAssociationBasis", "requestedUrl",
                "resolvedUrl", "httpStatus", "pageRevisionId", "cache", "priorLedger",
                "priorStatus", "evidenceUrls", "evidenceTier", "proposedEventId", "reviewQualification",
            ) if field in item})
        kinds = Counter(item["recordKind"] for item in rows)
        retrieval_statuses = Counter(item["accessStatus"] for item in rows if item.get("accessStatus"))
        frozen_pairs = sorted({(item.get("channel"), key[1]) for item in rows
                               if item.get("recordKind") == "publisher_article_day_association"
                               and item.get("articleAccessible") is True
                               and item.get("insideFrozenOutletFrame") is True})
        # Preserve reviewed completion fields when available; campaign days
        # outside that subset remain explicitly unknown and unreconciled.
        row = dict(original) if original else {
            "campaignId": key[0], "date": key[1], "weekIndex": (date.fromisoformat(key[1]) - date.fromisoformat(campaigns[key[0]]["start"])).days // 7,
            "policyId": counting_policy_id,
            "panelComplete": False, "completeObservedTotal": None, "reviewedZero": None,
            "coderId": None, "secondCoderId": None, "independentStatus": "pending",
            "sourceReceipts": [], "sourceFrameVerified": False, "searchStoppingRuleSatisfied": False,
            "sourcesChecked": [], "unverifiedSourceDomains": source_domains,
            "canonicalAnnotationLowerBound": canonical_by_day[key],
        }
        reconciled.append({**row,
            "completionPanelDay": original is not None,
            "evaluationWeekIndex": (date.fromisoformat(key[1]) - date.fromisoformat(campaigns[key[0]]["start"])).days // 7,
            "benchmarkDiscoveryChannels": channels_by_day.get(key, []),
            "wcepDiscoveryReceipts": discovery_days.get(key[1], []),
            "coverageEvidenceReconciliation": {
                "auditRunId": header["draftRunId"],
                "auditReviewer": header["reviewer"],
                "auditEvidenceCount": len(refs),
                "evidenceByKind": dict(sorted(kinds.items())),
                "retrievalStatusCounts": dict(sorted(retrieval_statuses.items())),
                "accessibleFrozenOutletDomains": sorted(domain for domain, _ in frozen_pairs if domain),
                "accessibleFrozenOutletDomainCount": len(frozen_pairs),
                "evidenceRefs": refs,
                "canSupportCompletePositiveCount": False,
                "canSupportPanelComplete": False,
                "canSupportZero": False,
                "reason": "Access and discovery evidence only; no exhaustive query/pagination proof or independently reconciled daily count.",
            }})

    targets = set(header["targetCampaignIds"])
    target_rows = reconciled
    day_count = Counter(row["campaignId"] for row in target_rows)
    audit_kind_counts = Counter(row["recordKind"] for row in audit[1:])
    accessible_pairs: dict[str, set[tuple[str, str]]] = {campaign: set() for campaign in targets}
    historical_alias_pairs: dict[str, set[tuple[str, str]]] = {campaign: set() for campaign in targets}
    for evidence in audit[1:]:
        campaign = evidence.get("campaignId")
        if campaign not in targets:
            continue
        if (evidence.get("recordKind") == "publisher_article_day_association"
                and evidence.get("articleAccessible") is True
                and evidence.get("insideFrozenOutletFrame") is True):
            accessible_pairs[campaign].add((evidence.get("channel"), evidence.get("date")))
        if evidence.get("recordKind") == "historical_domain_redirect_evidence":
            historical_alias_pairs[campaign].add((evidence.get("sourceDomain"), evidence.get("date")))
    summary = {
        "schemaVersion": 1,
        "status": "source_evidence_reconciled_panel_still_incomplete",
        "auditRunId": header["draftRunId"],
        "auditReviewer": header["reviewer"],
        "sourcePanelVerifiedOutletDayPairs": {campaign: 0 for campaign in sorted(targets)},
        "targetPanelDays": dict(sorted(day_count.items())),
        "daysInsideTwentyWeekCompletionSubset": {
            campaign: sum(row["campaignId"] == campaign and row["completionPanelDay"] for row in target_rows)
            for campaign in sorted(targets)},
        "targetDaysWithAnyAuditEvidence": {
            campaign: sum(row["campaignId"] == campaign and row["coverageEvidenceReconciliation"]["auditEvidenceCount"] > 0
                          for row in target_rows) for campaign in sorted(targets)},
        "targetDaysWithAccessibleFrozenOutletArticle": {
            campaign: sum(row["campaignId"] == campaign and row["coverageEvidenceReconciliation"]["accessibleFrozenOutletDomainCount"] > 0
                          for row in target_rows) for campaign in sorted(targets)},
        "accessibleFrozenOutletDomainDayPairs": {campaign: len(accessible_pairs[campaign]) for campaign in sorted(targets)},
        "historicalOutletAliasDomainDayPairs": {campaign: len(historical_alias_pairs[campaign]) for campaign in sorted(targets)},
        "sourceAuditEvidenceRowsByKind": dict(sorted(audit_kind_counts.items())),
        "sourceFrameCompleteDays": {campaign: 0 for campaign in sorted(targets)},
        "independentlyAcceptedDays": {campaign: 0 for campaign in sorted(targets)},
        "unmatchedTargetEvidenceRefs": unmatched,
        "scopeNote": "The evaluation policy targets full campaign intervals (485 days total). The existing completion work covers 280 pre-first-round days; the other 205 are now explicit rows with discovery receipts where available, but no publisher coverage reconciliation.",
        "countingNote": "Every reconciled target day retains its original null total, panelComplete=false, pending independent status and unverified source frame. No retrieval or discovery receipt is treated as proof of zero or complete incidence.",
        "output": str(OUTPUT_PATH),
        "auditedInputSHA256": dict(sorted(expected_inputs.items())),
        "liveInputSHA256": {relative: sha256((events / relative).read_bytes()).hexdigest()
                            for relative in sorted(LIVE_INPUTS)},
        "liveCodeSHA256": {relative: sha256((events.parents[3] / relative).read_bytes()).hexdigest()
                           for relative in sorted(CODE_INPUTS)},
    }
    output_dir = Path(output_dir) if output_dir is not None else events / OUTPUT_PATH.parent
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / OUTPUT_PATH.name
    write_lines(output_path, reconciled)
    summary["auditLedgerSHA256"] = sha256(audit_path.read_bytes()).hexdigest()
    summary["reconciledPanelSHA256"] = sha256(output_path.read_bytes()).hexdigest()
    report_path = output_dir / REPORT_PATH.name
    report_path.write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> None:
    result = reconcile()
    print(json.dumps({key: value for key, value in result.items() if key != "unmatchedTargetEvidenceRefs"}, indent=2))


if __name__ == "__main__":
    main()
