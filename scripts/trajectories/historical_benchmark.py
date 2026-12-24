"""Build and validate a historical evidence bundle before generator evaluation.

No fitting or simulator scoring happens here. Readiness is derived from evidence,
review and observation fields, never from row count or a user-supplied override.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from scripts.trajectories.event_priors import EventGenerationMode, EventOccurrence
from scripts.trajectories.historical_enrichment import read_jsonl, write_jsonl
from scripts.trajectories.historical_events import DEFAULT_OUT
from scripts.trajectories.ontology import CandidateStatus, EVENT_FAMILIES, EVENT_SCHEMAS, LEGAL_EVENT_FLOW, PLANNED_SEQUENCE_FAMILIES, build_event, same_event_identity


class EvidenceContractError(ValueError):
    pass


class BenchmarkNotReady(ValueError):
    pass


OBSERVED_MAPPINGS = {
    "nomination_result": "primary_result", "candidacy_announcement": "candidacy",
    "primary_candidacy_announcement": "primary_candidacy", "non_candidacy": "non_candidacy",
    "endorsement": "endorsement", "withdrawal_with_endorsement": "withdrawal_with_endorsement",
    "allegation_publication": "context:justice", "legal_case_opened": "judicial_matter_opened",
    "campaign_statement": "statement", "legal_formal_investigation": "investigation_opened",
    "agreement_ratification": "agreement_ratified", "legal_charge": "charge_issued", "debate": "debate",
    "policy_proposal": "proposal", "security_context": "context:security",
    "institutional_context": "context:institutional", "justice_context": "context:justice",
    "economic_context": "context:economy", "social_context": "context:social",
    "withdrawal": "withdrawal", "broadcast_interviews": "campaign_interview",
    "campaign_visit": "campaign_visit", "policy_announced_by_surrogate": "proposal",
}

REVIEWED_PANEL = Path("completion/reviewed-daily-panel.jsonl")
VERIFIED_RISK = Path("completion/verified-risk-exposure.jsonl")
COUNTING_POLICY = Path("benchmark/counting-policy-presidential-20-week-v2.json")
CAMPAIGN_RISK_TYPES = frozenset(
    kind for kind, family in EVENT_FAMILIES.items()
    if family not in PLANNED_SEQUENCE_FAMILIES
)


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def checked_index(rows: list[dict], key: str) -> dict[str, dict]:
    result = {}
    for row in rows:
        value = row.get(key)
        if not isinstance(value, str) or not value:
            raise EvidenceContractError(f"Missing {key}")
        if value in result:
            raise EvidenceContractError(f"Duplicate {key}: {value}")
        result[value] = row
    return result


def campaign_phase(stamp: str, campaign: dict) -> str:
    if stamp > campaign["firstRound"]:
        return "runoff"
    if stamp < campaign["firstRound"][:4] + "-02-01":
        return "nomination"
    return "first_round"


def week_index(stamp: str, campaign: dict) -> int:
    return (date.fromisoformat(stamp) - date.fromisoformat(campaign["start"])).days // 7


def occurrence_coordinates(row: dict, campaign: dict) -> dict:
    start, end = row["occurred"]["startDate"], row["occurred"]["endDate"]
    weeks = [week_index(start, campaign), week_index(end, campaign)]
    phases = [campaign_phase(start, campaign), campaign_phase(end, campaign)]
    return {"weekIndex": weeks[0] if weeks[0] == weeks[1] else None, "weekIndexRange": weeks,
            "phase": phases[0] if phases[0] == phases[1] else "uncertain", "phaseRange": phases}


def article_identity(url: str) -> tuple[str, str]:
    """Remove only known tracking keys and fragments; never equate publishers."""
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise EvidenceContractError(f"Invalid publisher URL: {url}")
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}]
    # Keep scheme, path, unknown query parameters and their ordering unchanged.
    normalized = urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path, urlencode(query), ""))
    return "article:" + sha256(normalized.encode()).hexdigest()[:24], normalized


def normalize_sources(out: Path, occurrences: list[dict]) -> list[dict]:
    source_rows = read_jsonl(out / "france-candidates.jsonl")
    required = {e["sourceRecordId"] for r in occurrences for e in r["evidence"]}
    existing = {r["sourceRecordId"] for r in source_rows}
    # Explicitly selected international context is allowed without a France match.
    source_rows.extend(r for r in read_jsonl(out / "global-context.jsonl.gz")
                       if r["sourceRecordId"] in required and r["sourceRecordId"] not in existing)
    normalized = [{
        "sourceRecordId": r["sourceRecordId"], "kind": "wcep_listing", "campaignIds": r["campaignIds"],
        "listingDate": r["date"], "occurredAt": None, "publishedAt": None, "firstKnownAt": None,
        "text": r["summary"], "context": r["context"], "sourceUrls": r["sourceUrls"],
        "provenanceUrl": r["pageUrl"], "pageRevisionId": r["pageRevisionId"],
        "license": r["license"], "reviewStatus": "unreviewed",
    } for r in source_rows]
    for r in read_jsonl(out / "gdelt-probe-articles.jsonl"):
        normalized.append({
            "sourceRecordId": r["sourceRecordId"], "kind": "gdelt_article_metadata", "campaignIds": [],
            "upstreamRecordId": r["upstreamRecordId"], "sourceArchiveMember": r["sourceArchiveMember"],
            "processingTimestamp": r["gkgObservedAt"], "occurredAt": None, "publishedAt": None,
            "firstKnownAt": None, "text": r["title"], "sourceUrls": [r["url"]],
            "provenanceUrl": r["url"], "reviewStatus": "unreviewed",
        })
    for r in read_jsonl(out / "evidence-passages.jsonl.gz"):
        normalized.append({
            **r, "sourceRecordId": r["passageId"], "kind": "wikipedia_passage",
            "occurredAt": None, "publishedAt": None, "firstKnownAt": None,
            "sourceUrls": r["citedPublisherUrls"], "provenanceUrl": r["pageUrl"],
        })
    for r in json.loads((out / "annotations/publisher-verifications.json").read_text())["records"]:
        normalized.append({**r, "text": r["shortExcerpt"], "sourceUrls": [r["url"]],
                           "provenanceUrl": r["url"], "reviewStatus": "agent_checked"})
    return sorted(normalized, key=lambda r: r["sourceRecordId"])


def validate_occurrences(rows: list[dict], actors: list[dict], sources: list[dict], campaigns: list[dict]):
    checked_index(rows, "occurrenceId")
    actor_index = checked_index(actors, "actorId")
    source_index = checked_index(sources, "sourceRecordId")
    campaign_index = checked_index(campaigns, "id")
    identities = {}
    known_occurrence_ids = {row["occurrenceId"] for row in rows}
    for row in rows:
        rid = row["occurrenceId"]
        if row.get("campaignId") not in campaign_index:
            raise EvidenceContractError(f"Unknown campaign on {rid}")
        campaign = campaign_index[row["campaignId"]]
        occurred = row["occurred"]
        start, end = occurred["startDate"], occurred["endDate"]
        date.fromisoformat(start)
        date.fromisoformat(end)
        if not campaign["start"] <= start <= end <= campaign["end"]:
            raise EvidenceContractError(f"Occurrence outside observation window: {rid}")
        if occurred["precision"] not in {"day", "day_interval"} or (occurred["precision"] == "day" and start != end):
            raise EvidenceContractError(f"Inconsistent date precision: {rid}")
        for field in ("actorIds", "targetIds"):
            if len(row[field]) != len(set(row[field])) or set(row[field]) - actor_index.keys():
                raise EvidenceContractError(f"Unknown or duplicate actors on {rid}")
        if set(row["actorIds"]) & set(row["targetIds"]):
            raise EvidenceContractError(f"Self-targeting occurrence: {rid}")
        if not row.get("evidence"):
            raise EvidenceContractError(f"Missing supporting evidence: {rid}")
        if set(row.get("relatedOccurrenceIds", [])) - known_occurrence_ids or rid in row.get("relatedOccurrenceIds", []):
            raise EvidenceContractError(f"Dangling or self-related occurrence: {rid}")
        refs = [e["sourceRecordId"] for e in row["evidence"]]
        if len(refs) != len(set(refs)) or set(refs) - source_index.keys():
            raise EvidenceContractError(f"Unknown or duplicate evidence: {rid}")
        for ref in refs:
            src = source_index[ref]
            if src.get("campaignIds") and row["campaignId"] not in src["campaignIds"]:
                raise EvidenceContractError(f"Evidence campaign mismatch: {rid} / {ref}")
        review = row["review"]
        if review["status"] not in {"agent_checked", "independently_accepted", "excluded", "unreviewed"}:
            raise EvidenceContractError(f"Unknown review status: {rid}")
        if review["status"] == "independently_accepted" and (
            review.get("independentStatus") != "accepted" or not review.get("independentReviewer")
            or review["independentReviewer"] == review.get("reviewer")
        ):
            raise EvidenceContractError(f"Independent review cannot be self-certified: {rid}")
        if row.get("rateFitEligible"):
            raise EvidenceContractError(f"Rate eligibility must be derived by the training loader, not authored: {rid}")
        for field in ("publishedAt", "firstKnownAt"):
            value = row.get(field)
            if value is not None:
                stamp = datetime.fromisoformat(value)
                if stamp.tzinfo is None:
                    raise EvidenceContractError(f"Timezone missing on {field}: {rid}")
                if not row.get("availabilityEvidenceIds") or set(row["availabilityEvidenceIds"]) - set(refs):
                    raise EvidenceContractError(f"Unsupported availability time: {rid}")
        mapping = row["mapping"]
        kind = mapping.get("eventType")
        fixture_key = None
        if row["observedType"] not in OBSERVED_MAPPINGS or OBSERVED_MAPPINGS[row["observedType"]] != kind:
            raise EvidenceContractError(f"Observed semantics conflict with ontology mapping: {rid}")
        if row.get("sameDayOrder") is not None and (type(row["sameDayOrder"]) is not int or row["sameDayOrder"] < 0):
            raise EvidenceContractError(f"Invalid same-day ordering: {rid}")
        if mapping["status"] == "supported":
            if kind not in EVENT_SCHEMAS:
                raise EvidenceContractError(f"Unknown ontology mapping: {rid}")
            announcer = mapping["details"].get("announcer_id")
            if announcer is not None and announcer not in actor_index:
                raise EvidenceContractError(f"Unknown proposal announcer: {rid}")
            if row["observedType"] == "policy_announced_by_surrogate" and (
                announcer is None or announcer in row["actorIds"] or row["targetIds"]
            ):
                raise EvidenceContractError(f"Surrogate proposal must identify the candidate actors and a separate announcer: {rid}")
            if kind in LEGAL_EVENT_FLOW and (
                not mapping.get("threadId") or mapping["threadId"] != mapping["details"].get("matter_id")
                or mapping.get("stage") not in {after for _, after in LEGAL_EVENT_FLOW[kind]}
            ):
                raise EvidenceContractError(f"Legal mapping must identify its case and registered resulting stage: {rid}")
            expected_mode = "planned_sequence" if EVENT_FAMILIES[kind] in PLANNED_SEQUENCE_FAMILIES else "campaign_dependent"
            if mapping["generationMode"] != expected_mode:
                raise EvidenceContractError(f"Generation scope mismatch: {rid}")
            template = build_event(kind, actors=row["actorIds"], targets=row["targetIds"],
                        details=mapping["details"], occurrence_id=rid,
                        generation_key="historical:" + rid,
                        week_index=week_index(start, campaign))
            fixture_key, _ = same_event_identity(template)
        elif mapping["status"] == "ontology_gap":
            if kind is not None or mapping["generationMode"] != "unclassified":
                raise EvidenceContractError(f"Ontology gap cannot carry an executable mapping: {rid}")
        else:
            raise EvidenceContractError(f"Unknown mapping status: {rid}")
        context_id = mapping.get("details", {}).get("context_id") if isinstance(kind, str) and kind.startswith("context:") else None
        identity = (row["campaignId"], fixture_key) if fixture_key else (
            row["campaignId"], row["observedType"], start, end, tuple(sorted(row["actorIds"])), tuple(sorted(row["targetIds"])), context_id
        )
        if identity in identities:
            raise EvidenceContractError(f"Possible duplicate occurrence: {rid} / {identities[identity]}")
        identities[identity] = rid


def observation_ledger(campaigns: list[dict], wcep_manifest: dict, probes: dict) -> list[dict]:
    coverage = {c["id"]: c for c in wcep_manifest["campaigns"]}
    probe_windows = defaultdict(list)
    for p in probes["gdelt"]["probes"]:
        stamp = Path(p["file"]).name[:14]
        instant = datetime.strptime(stamp, "%Y%m%d%H%M%S")
        probe_windows[instant.date().isoformat()].append({"startUtc": instant.isoformat() + "Z", "feed": p["feed"], "sha256": p["sha256"]})
    rows = []
    for campaign in campaigns:
        start, end = date.fromisoformat(campaign["start"]), date.fromisoformat(campaign["end"])
        missing = set(coverage[campaign["id"]]["missingContainerDays"])
        for offset in range((end - start).days + 1):
            day = (start + timedelta(days=offset)).isoformat()
            common = {"campaignId": campaign["id"], "date": day, "phase": campaign_phase(day, campaign),
                      "weekIndex": offset // 7, "eligibleExposureDays": None, "reviewedZero": False, "panelComplete": False}
            rows.append({**common, "channel": "wcep", "collectionStatus": "missing_daily_container" if day in missing else "parsed_daily_container",
                         "observationStatus": "unknown" if day in missing else "curated_selection_only", "completeEventCensus": False})
            windows = probe_windows.get(day, [])
            rows.append({**common, "channel": "gdelt", "collectionStatus": "partial_archive_probe" if windows else "not_collected",
                         "observationStatus": "partial" if windows else "unknown", "completeEventCensus": False, "probeWindows": windows})
    return rows


def _reviewers_and_receipts(row: dict, first: str, second: str, label: str) -> None:
    reviewers = (row.get(first), row.get(second))
    if any(not isinstance(value, str) or not value.strip() for value in reviewers) or reviewers[0] == reviewers[1]:
        raise EvidenceContractError(f"{label} requires two distinct named reviewers")
    receipts = row.get("sourceReceipts")
    if not isinstance(receipts, list) or not receipts or any(not isinstance(value, str) or not value.strip() for value in receipts):
        raise EvidenceContractError(f"{label} requires non-empty source receipt IDs")
    if len(receipts) != len(set(receipts)):
        raise EvidenceContractError(f"{label} contains duplicate source receipt IDs")


def reviewed_observation_rows(out: Path, campaigns: list[dict], occurrences: list[dict], policy: dict) -> list[dict]:
    """Accept only independently coded, source-frame-complete target days.

    The reviewed file is an optional authored input. WCEP/GDELT discovery rows
    remain separate and never acquire a complete-panel flag by inheritance.
    """
    path = out / REVIEWED_PANEL
    if not path.exists():
        return []
    campaign_index = {row["id"]: row for row in campaigns}
    targets = set(policy["targetCampaignIds"])
    domains = {row["domain"] for row in json.loads((out / "source-panel.json").read_text())["sources"]}
    counting_policy = json.loads((out / COUNTING_POLICY).read_text())["policyId"]
    accepted_counts = Counter(
        (row["campaignId"], row["occurred"]["startDate"])
        for row in occurrences
        if row["campaignId"] in targets and row["review"]["status"] == "independently_accepted"
        and row["review"].get("independentStatus") == "accepted"
        and row["occurred"]["startDate"] == row["occurred"]["endDate"]
    )
    result = []
    seen = set()
    for row in read_jsonl(path):
        if not isinstance(row, dict):
            raise EvidenceContractError("Reviewed daily panel rows must be objects")
        if row.get("campaignId") not in targets:
            continue  # Other review windows are owned by the multiwindow comparison.
        campaign_id, stamp = row["campaignId"], row.get("date")
        key = (campaign_id, stamp)
        if key in seen:
            raise EvidenceContractError(f"Duplicate reviewed daily panel day: {key}")
        seen.add(key)
        campaign = campaign_index[campaign_id]
        try:
            parsed = date.fromisoformat(stamp)
        except (TypeError, ValueError) as exc:
            raise EvidenceContractError(f"Invalid reviewed daily panel date: {key}") from exc
        if parsed.isoformat() != stamp or not campaign["start"] <= stamp <= campaign["end"]:
            raise EvidenceContractError(f"Reviewed daily panel day outside target campaign: {key}")
        total = row.get("completeObservedTotal")
        if (row.get("policyId") != counting_policy or row.get("panelComplete") is not True
            or row.get("independentStatus") != "accepted" or type(total) is not int or total < 0
            or row.get("reviewedZero") is not (total == 0)):
            raise EvidenceContractError(f"Unaccepted or inconsistent reviewed daily count: {key}")
        _reviewers_and_receipts(row, "coderId", "secondCoderId", f"Reviewed day {key}")
        checked = row.get("sourcesChecked")
        if (row.get("sourceFrameVerified") is not True or row.get("searchStoppingRuleSatisfied") is not True
            or not isinstance(checked, list) or any(not isinstance(value, str) for value in checked)
            or len(checked) != len(domains)
            or set(checked) != domains or row.get("unverifiedSourceDomains") != []):
            raise EvidenceContractError(f"Declared source frame is incomplete for reviewed day: {key}")
        if total != accepted_counts[key]:
            raise EvidenceContractError(f"Reviewed count disagrees with accepted occurrences: {key}")
        result.append({**row, "channel": "reviewed_declared_source_frame",
                       "observationStatus": "complete_declared_panel", "completeEventCensus": True,
                       "phase": campaign_phase(stamp, campaign), "weekIndex": week_index(stamp, campaign),
                       "eligibleExposureDays": 1})
    return result


def _validated_status_history(history: object, campaign: dict, label: str) -> None:
    if not isinstance(history, list) or not history:
        raise EvidenceContractError(f"{label} requires a complete dated status history")
    next_day = date.fromisoformat(campaign["start"])
    end = date.fromisoformat(campaign["end"])
    for interval in history:
        if not isinstance(interval, dict):
            raise EvidenceContractError(f"{label} has an invalid status interval")
        try:
            first = date.fromisoformat(interval["startDate"])
            last = date.fromisoformat(interval["endDate"])
            CandidateStatus(interval["status"])
        except (KeyError, TypeError, ValueError) as exc:
            raise EvidenceContractError(f"{label} has an invalid status interval") from exc
        if (first.isoformat() != interval["startDate"] or last.isoformat() != interval["endDate"]
            or first != next_day or last < first or last > end):
            raise EvidenceContractError(f"{label} status history has a gap, overlap or out-of-window day")
        next_day = last + timedelta(days=1)
    if next_day != end + timedelta(days=1):
        raise EvidenceContractError(f"{label} status history does not cover the campaign")


def apply_verified_risk_rows(out: Path, risk: list[dict], campaigns: list[dict], policy: dict) -> list[dict]:
    """Replace generated unknown risk rows only with reviewed, complete evidence."""
    path = out / VERIFIED_RISK
    if not path.exists():
        return risk
    campaign_index = {row["id"]: row for row in campaigns}
    expected = {(row["campaignId"], row["actorId"]): row for row in risk}
    supplied = {}
    for row in read_jsonl(path):
        if not isinstance(row, dict):
            raise EvidenceContractError("Verified risk rows must be objects")
        key = (row.get("campaignId"), row.get("actorId"))
        if key not in expected or key in supplied:
            raise EvidenceContractError(f"Unknown or duplicate verified risk row: {key}")
        if row.get("policyId") != policy["policyId"] or row.get("statusHistoryComplete") is not True:
            raise EvidenceContractError(f"Unaccepted verified risk row: {key}")
        _reviewers_and_receipts(row, "reviewerId", "independentReviewerId", f"Risk row {key}")
        _validated_status_history(row.get("statusHistory"), campaign_index[key[0]], f"Risk row {key}")
        exposure = row.get("verifiedAtRiskExposure")
        duration = (date.fromisoformat(campaign_index[key[0]]["end"]) - date.fromisoformat(campaign_index[key[0]]["start"])).days + 1
        if (not isinstance(exposure, dict) or set(exposure) != CAMPAIGN_RISK_TYPES
            or any(type(days) is not int or not 0 <= days <= duration for days in exposure.values())):
            raise EvidenceContractError(f"Risk row {key} needs eligible days for every campaign event type")
        supplied[key] = {**row, "reason": "Independently reviewed dated status history and type exposure"}
    return [{**row, **supplied.get((row["campaignId"], row["actorId"]), {})} for row in risk]


def derive_readiness(occurrences: list[dict], observations: list[dict], policy: dict, risk: list[dict]) -> dict:
    target = set(policy["targetCampaignIds"])
    eligible = [r for r in occurrences if r["campaignId"] in target and r["review"]["status"] != "excluded"]
    mapping_gaps = [r["occurrenceId"] for r in eligible if r["mapping"]["status"] != "supported"]
    independent = [r["occurrenceId"] for r in eligible if r["review"].get("independentStatus") != "accepted" or r["review"]["status"] != "independently_accepted"]
    availability = [r["occurrenceId"] for r in eligible if r.get("firstKnownAt") is None]
    uncertain_dates = [r["occurrenceId"] for r in eligible if r["occurred"]["startDate"] != r["occurred"]["endDate"]]
    # Every target day needs at least one explicitly complete observation channel.
    by_day = defaultdict(list)
    for r in observations:
        if r["campaignId"] in target:
            by_day[(r["campaignId"], r["date"])].append(r)
    incomplete_days = sum(not any(
        r.get("panelComplete") is True and r.get("observationStatus") == "complete_declared_panel"
        and r.get("independentStatus") == "accepted" and r.get("sourceFrameVerified") is True
        and r.get("searchStoppingRuleSatisfied") is True and r.get("sourceReceipts")
        and type(r.get("completeObservedTotal")) is int
        for r in rows)
                          for rows in by_day.values())
    risk_missing = sum(not isinstance(r["verifiedAtRiskExposure"], dict)
                       or set(r["verifiedAtRiskExposure"]) != CAMPAIGN_RISK_TYPES
                       or not r["statusHistoryComplete"] or not r.get("statusHistory")
                       for r in risk if r["campaignId"] in target)
    blockers = []
    if not eligible:
        blockers.append("no_reviewed_occurrences")
    if independent:
        blockers.append("independent_occurrence_review_pending")
    if mapping_gaps:
        blockers.append("unresolved_ontology_gaps")
    if uncertain_dates:
        blockers.append("occurrence_date_intervals_unresolved_for_current_fitter")
    if incomplete_days or not by_day:
        blockers.append("continuous_observation_panel_incomplete")
    if risk_missing or not risk:
        blockers.append("actor_and_type_risk_exposure_unverified")
    return {
        "contractValid": True, "preparedMappedOccurrences": sum(r["mapping"]["status"] == "supported" and r["review"]["status"] in {"agent_checked", "independently_accepted"} and r["occurred"]["startDate"] == r["occurred"]["endDate"] for r in eligible),
        "countReady": not [b for b in blockers if b != "actor_and_type_risk_exposure_unverified"],
        "countBlockers": [b for b in blockers if b != "actor_and_type_risk_exposure_unverified"],
        "incidenceReady": not blockers, "incidenceBlockers": blockers,
        "asOfReady": not blockers and not availability,
        "asOfBlockers": blockers + (["first_known_times_unverified"] if availability else []),
        "mappingGapOccurrenceIds": mapping_gaps, "independentReviewPending": len(independent),
        "uncertainOccurrenceDateIds": uncertain_dates,
        "unverifiedAvailabilityTimes": len(availability), "incompleteTargetDays": incomplete_days,
        "unverifiedRiskRows": risk_missing,
        "claims": "Prepared retrospective evidence and executable input shapes only; no frequency fit, simulator score, complete campaign replay or blinded holdout claim.",
    }


def build(out: Path = DEFAULT_OUT) -> dict:
    campaigns = json.loads((out / "campaigns.json").read_text())["campaigns"]
    policy = json.loads((out / "evaluation-policy.json").read_text())
    actors = json.loads((out / "annotations/actors.json").read_text())["actors"]
    occurrences = json.loads((out / "annotations/occurrences.json").read_text())["occurrences"]
    sources = normalize_sources(out, occurrences)
    validate_occurrences(occurrences, actors, sources, campaigns)
    document_ids = {d["id"] for d in read_jsonl(out / "source-documents.jsonl")}
    for actor in actors:
        if set(actor.get("ballotEvidenceDocumentIds", [])) - document_ids:
            raise EvidenceContractError(f"Unknown actor evidence document: {actor['actorId']}")
    enrichment = json.loads((out / "enrichment-manifest.json").read_text())
    if enrichment["configSha256"] != digest(out / "enrichment-sources.json"):
        raise EvidenceContractError("Enrichment inventory changed; rebuild source passages")
    for manifest_name in ("manifest.json", "source-probes.json", "enrichment-manifest.json"):
        manifest = json.loads((out / manifest_name).read_text())
        for name, metadata in manifest["artifacts"].items():
            if digest(out / name) != metadata["sha256"]:
                raise EvidenceContractError(f"Stale source artifact: {name}")
        if manifest.get("failures"):
            raise EvidenceContractError(f"Resolve retrieval failures in {manifest_name}")
    observations = observation_ledger(campaigns, json.loads((out / "manifest.json").read_text()), json.loads((out / "source-probes.json").read_text()))
    observations.extend(reviewed_observation_rows(out, campaigns, occurrences, policy))
    campaign_index = {c["id"]: c for c in campaigns}
    compiled, risk = [], []
    evidence_links = []
    for row in occurrences:
        campaign = campaign_index[row["campaignId"]]
        row = {**row, **occurrence_coordinates(row, campaign)}
        for e in row["evidence"]:
            evidence_links.append({"occurrenceId": row["occurrenceId"], **e})
        if row["mapping"]["status"] == "supported" and row["review"]["status"] in {"agent_checked", "independently_accepted"} and row["occurred"]["startDate"] == row["occurred"]["endDate"]:
            kind = row["mapping"]["eventType"]
            # This is an explicit local scenario condition, not an inferred
            # campaign-wide state history or an at-risk denominator.
            required = {}
            if kind in {"candidacy", "non_candidacy"}:
                required = {a: "standby" for a in row["actorIds"]}
            elif kind in {"withdrawal", "withdrawal_with_endorsement", "debate", "campaign_visit", "campaign_interview", "proposal"}:
                required = {a: "active" for a in row["actorIds"]}
            if kind in {"endorsement", "withdrawal_with_endorsement", "agreement_ratified"}:
                required.update({a: "active" for a in row["targetIds"]})
            compiled.append({"occurrenceId": row["occurrenceId"], "campaignId": row["campaignId"], "weekIndex": row["weekIndex"], "phase": row["phase"],
                             "occurred": row["occurred"], "sameDayOrder": row["sameDayOrder"],
                             "eventType": kind, "actors": row["actorIds"], "targets": row["targetIds"], "details": row["mapping"]["details"],
                             "generationMode": row["mapping"]["generationMode"], "requiredLocalStatuses": required,
                             "localStateBasis": "explicit model preconditions; full historical state not reconstructed", "evidenceSourceRecordIds": [e["sourceRecordId"] for e in row["evidence"]],
                             "threadId": row["mapping"]["threadId"], "stage": row["mapping"]["stage"],
                             "sequenceRole": "follow_up" if kind in {"investigation_opened", "charge_issued", "decision_issued", "appeal_filed"} else ("arrival" if row["mapping"]["generationMode"] == "planned_sequence" else "campaign_action"),
                             "rateFitEligible": False, "independentReviewStatus": row["review"]["independentStatus"]})
    for campaign in campaigns:
        if campaign["id"] not in policy["targetCampaignIds"]:
            continue
        for actor in actors:
            relevant = [r for r in occurrences if r["campaignId"] == campaign["id"] and actor["actorId"] in r["actorIds"] + r["targetIds"]]
            if relevant or campaign["id"] in actor["ballotCampaignIds"]:
                risk.append({"campaignId": campaign["id"], "actorId": actor["actorId"], "verifiedAtRiskExposure": None,
                             "statusHistoryComplete": False, "observedOccurrenceIds": [r["occurrenceId"] for r in relevant],
                             "reason": "A retrospective actor registry and selected milestones do not establish continuous eligibility or nomination/elimination history."})
    risk = apply_verified_risk_rows(out, risk, campaigns, policy)
    # Article grouping preserves source-record lineage and does not merge events.
    articles, article_links = {}, []
    for source in sources:
        for url in sorted(set(source.get("sourceUrls", []))):
            article_id, normalized = article_identity(url)
            article = articles.setdefault(article_id, {"articleId": article_id, "resourceType": "unverified_reference_url", "normalizedUrl": normalized, "originalUrls": [], "publishedAt": None, "firstKnownAt": None, "publicationClaims": []})
            if url not in article["originalUrls"]:
                article["originalUrls"].append(url)
            if source.get("publishedAt"):
                article["publicationClaims"].append({"sourceRecordId": source["sourceRecordId"], "publishedAt": source["publishedAt"]})
            article_links.append({"sourceRecordId": source["sourceRecordId"], "articleId": article_id, "originalUrl": url})
    adjudications = json.loads((out / "annotations/adjudications.json").read_text())["decisions"]
    checked_index(adjudications, "id")
    known_sources = {r["sourceRecordId"] for r in sources}
    known_occurrences = {r["occurrenceId"] for r in occurrences}
    for decision in adjudications:
        if set(decision["sourceRecordIds"]) - known_sources or set(decision["occurrenceIds"]) - known_occurrences:
            raise EvidenceContractError(f"Dangling adjudication: {decision['id']}")
    readiness = derive_readiness(occurrences, observations, policy, risk)
    panel = json.loads((out / "source-panel.json").read_text())
    bnf = read_jsonl(out / "bnf-source-catalogue.jsonl.gz")
    panel_audit = []
    for campaign in campaigns:
        if campaign["id"] not in policy["targetCampaignIds"]:
            continue
        year = int(campaign["firstRound"][:4])
        for source in panel["sources"]:
            matches = [r for r in bnf if r["year"] == year and ((urlsplit(r["url"]).hostname or "").lower() == source["domain"] or (urlsplit(r["url"]).hostname or "").lower().endswith("." + source["domain"]))]
            panel_audit.append({"campaignId": campaign["id"], **source, "bnfMatchedSourceRecords": len(matches),
                                "exampleUrls": sorted({r["url"] for r in matches})[:3], "archiveCoverageVerified": False,
                                "status": "historical_source_selected" if matches else "historical_domain_alias_review_needed"})
    destination = out / "benchmark"
    destination.mkdir(exist_ok=True)
    outputs = {
        "sources.jsonl.gz": sources, "articles.jsonl.gz": sorted(articles.values(), key=lambda r: r["articleId"]),
        "source-article-links.jsonl.gz": article_links, "occurrences.jsonl": [{**r, **occurrence_coordinates(r, campaign_index[r["campaignId"]])} for r in occurrences],
        "occurrence-evidence-links.jsonl": evidence_links, "observations.jsonl.gz": observations,
        "source-panel-audit.jsonl": panel_audit,
        "risk-register.jsonl": risk, "prepared-replay-inputs.jsonl": compiled,
        "review-queue.jsonl.gz": [{"sourceRecordId": r["sourceRecordId"], "kind": r["kind"], "campaignIds": r.get("campaignIds", []),
                                    "priority": "linked_occurrence" if any(e["sourceRecordId"] == r["sourceRecordId"] for e in evidence_links) else "untriaged",
                                    "independentReviewStatus": "pending", "textPreview": (r.get("text") or "")[:300]} for r in sources],
    }
    for name, records in outputs.items():
        write_jsonl(destination / name, records)
    source_index = {r["sourceRecordId"]: r for r in sources}
    actor_index = {r["actorId"]: r["name"] for r in actors}
    sheet = ["# Historical occurrence review sheet", "",
             f"{len(occurrences)} deliberately selected occurrences. Agent source inspection completed; independent coding pending. This is not a complete campaign log or a frequency sample.", "",
             "Edit the authoritative [occurrence annotations](../annotations/occurrences.json), not this generated sheet. Supporting passages and publication receipts retain separate source IDs in `sources.jsonl.gz`.", "",
             "| Day | Actors → targets | Occurrence | Model mapping | Evidence |",
             "| --- | --- | --- | --- | --- |"]
    for row in occurrences:
        who = ", ".join(actor_index[a] for a in row["actorIds"]) or "Public context"
        if row["targetIds"]:
            who += " → " + ", ".join(actor_index[a] for a in row["targetIds"])
        links = " ".join(f"[{i + 1}]({source_index[e['sourceRecordId']]['provenanceUrl']})" for i, e in enumerate(row["evidence"]))
        mapping = row["mapping"]["eventType"] or "**ontology gap**"
        title = row["title"].replace("|", "\\|")
        sheet.append(f"| {row['occurred']['startDate']} | {who} | {title} | {mapping} | {links} |")
    (destination / "review-sheet.md").write_text("\n".join(sheet) + "\n")
    inputs = ["campaigns.json", "evaluation-policy.json", "source-panel.json", "enrichment-sources.json", "annotations/actors.json", "annotations/occurrences.json", "annotations/adjudications.json", "annotations/publisher-verifications.json", "manifest.json", "source-probes.json", "enrichment-manifest.json", "source-documents.jsonl", "france-candidates.jsonl", "global-context.jsonl.gz", "gdelt-probe-articles.jsonl", "evidence-passages.jsonl.gz", "bnf-source-catalogue.jsonl.gz"]
    report = {
        "schemaVersion": 1, "policyId": policy["policyId"], "builderSha256": digest(Path(__file__)),
        "ontologySha256": digest(Path(__file__).with_name("ontology.py")),
        "codeDependencies": {name: digest(Path(__file__).with_name(name)) for name in ("historical_events.py", "historical_source_probes.py", "historical_enrichment.py")},
        "inputs": {name: digest(out / name) for name in inputs},
        "reviewInputs": {str(name): digest(out / name) if (out / name).exists() else None
                         for name in (REVIEWED_PANEL, VERIFIED_RISK, COUNTING_POLICY)},
        "counts": {"sources": len(sources), "referenceUrls": len(articles), "actors": len(actors), "occurrences": len(occurrences), "evidenceLinks": len(evidence_links),
                   "preparedReplayInputs": len(compiled), "observations": len(observations), "riskRows": len(risk),
                   "byCampaign": dict(Counter(r["campaignId"] for r in occurrences)), "byObservedType": dict(Counter(r["observedType"] for r in occurrences))},
        "readiness": readiness,
        "artifacts": {name: {"sha256": digest(destination / name), "records": len(records)} for name, records in outputs.items()},
    }
    report["artifacts"]["review-sheet.md"] = {"sha256": digest(destination / "review-sheet.md"), "records": len(occurrences)}
    (destination / "readiness.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


def check_bundle(out: Path = DEFAULT_OUT) -> dict:
    """Verify a saved bundle without rewriting any files or trusting readiness flags."""
    destination = out / "benchmark"
    report = json.loads((destination / "readiness.json").read_text())
    if report["builderSha256"] != digest(Path(__file__)) or report["ontologySha256"] != digest(Path(__file__).with_name("ontology.py")):
        raise EvidenceContractError("Builder or ontology changed; rebuild the benchmark")
    for name, expected in report["codeDependencies"].items():
        if digest(Path(__file__).with_name(name)) != expected:
            raise EvidenceContractError(f"Source builder changed: {name}")
    for name, expected in report["inputs"].items():
        if digest(out / name) != expected:
            raise EvidenceContractError(f"Benchmark input changed: {name}")
    for name in (REVIEWED_PANEL, VERIFIED_RISK, COUNTING_POLICY):
        path = out / name
        current = digest(path) if path.exists() else None
        if report.get("reviewInputs", {}).get(str(name)) != current:
            raise EvidenceContractError(f"Benchmark review input changed: {name}")
    for name, expected in report["artifacts"].items():
        if digest(destination / name) != expected["sha256"]:
            raise EvidenceContractError(f"Benchmark output changed: {name}")
    rows = read_jsonl(destination / "occurrences.jsonl")
    policy = json.loads((out / "evaluation-policy.json").read_text())
    recalculated = derive_readiness(rows, read_jsonl(destination / "observations.jsonl.gz"), policy, read_jsonl(destination / "risk-register.jsonl"))
    if recalculated != report["readiness"]:
        raise EvidenceContractError("Readiness flags disagree with saved evidence")
    return report


def load_training_occurrences(out: Path = DEFAULT_OUT, *, scope: str = "campaign_dependent") -> list[EventOccurrence]:
    """Only a fully reviewed, observed and exposure-qualified bundle may fit rates."""
    if scope not in {"campaign_dependent", "planned_sequence"}:
        raise ValueError("Training scope must be campaign_dependent or planned_sequence")
    report = build(out)  # Recompute gates and provenance; do not trust a stale flag.
    if not report["readiness"]["incidenceReady"]:
        raise BenchmarkNotReady("Historical incidence data not ready: " + ", ".join(report["readiness"]["incidenceBlockers"]))
    targets = set(json.loads((out / "evaluation-policy.json").read_text())["targetCampaignIds"])
    return [EventOccurrence(r["occurrenceId"], r["phase"], r["eventType"], EventGenerationMode(r["generationMode"]))
            for r in read_jsonl(out / "benchmark/prepared-replay-inputs.jsonl")
            if r["campaignId"] in targets and r["generationMode"] == scope and r["sequenceRole"] != "follow_up"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--require-incidence-ready", action="store_true")
    parser.add_argument("--check", action="store_true", help="Verify saved bundle without rewriting")
    args = parser.parse_args()
    report = check_bundle(args.out) if args.check else build(args.out)
    print(json.dumps({"counts": report["counts"], "readiness": report["readiness"]}, ensure_ascii=False, indent=2))
    if args.require_incidence_ready and not report["readiness"]["incidenceReady"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
