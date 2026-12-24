"""One reviewed-occurrence selection contract for development and validated counts."""
from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path

from scripts.trajectories.ontology import EVENT_SCHEMAS, EVENT_FAMILIES, PLANNED_SEQUENCE_FAMILIES, build_event
from scripts.trajectories.historical_benchmark import OBSERVED_MAPPINGS

CAMPAIGN_TYPES = (
    "campaign_visit", "campaign_interview", "proposal", "withdrawal", "withdrawal_with_endorsement",
    "endorsement", "debate", "agreement_ratified", "primary_candidacy",
    "primary_result", "statement", "non_candidacy", "candidacy",
)
PLANNED_TYPES = ("context:economy", "context:institutional", "context:justice",
                 "context:security", "context:social", "judicial_matter_opened")
FOLLOW_UP = {"investigation_opened", "charge_issued", "decision_issued", "appeal_filed"}
ACCEPTED = {"agent_checked", "independently_accepted"}


def select_occurrences(events: Path, campaign_id: str, start: date, end: date, *,
                       supported_only: bool = True, mode: str = "development",
                       panel: list[dict] | None = None) -> list[dict]:
    if mode not in {"development", "validated_counts"}:
        raise ValueError("Unknown fitting mode")
    raw = json.loads((events / "annotations/occurrences.json").read_text())["occurrences"]
    known_actors = {r["actorId"] for r in json.loads((events / "annotations/actors.json").read_text())["actors"]}
    ids = [r["occurrenceId"] for r in raw]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate canonical occurrence ID")
    selected = []
    for row in raw:
        if row["campaignId"] != campaign_id:
            continue
        first = date.fromisoformat(row["occurred"]["startDate"])
        last = date.fromisoformat(row["occurred"]["endDate"])
        if last < first:
            raise ValueError(f"Reversed occurrence interval: {row['occurrenceId']}")
        if not start <= first <= end:
            continue
        review = row["review"]
        if review["status"] not in ACCEPTED | {"excluded", "unreviewed"}:
            raise ValueError("Unknown review status")
        if review["status"] not in ACCEPTED:
            continue
        if review["status"] == "independently_accepted" and (
            review.get("independentStatus") != "accepted" or not review.get("independentReviewer")
            or review["independentReviewer"] == review.get("reviewer")
        ):
            raise ValueError("Independent review cannot be self-certified")
        mapping = row["mapping"]
        if set(row["actorIds"] + row["targetIds"]) - known_actors:
            raise ValueError(f"Unknown canonical actor: {row['occurrenceId']}")
        if row.get("observedType") not in OBSERVED_MAPPINGS or OBSERVED_MAPPINGS[row["observedType"]] != mapping.get("eventType"):
            raise ValueError("Observed semantics conflict with ontology mapping")
        if mapping["status"] == "supported":
            kind = mapping["eventType"]
            if kind not in EVENT_SCHEMAS:
                raise ValueError(f"Unknown event type: {kind}")
            expected = "planned_sequence" if EVENT_FAMILIES[kind] in PLANNED_SEQUENCE_FAMILIES else "campaign_dependent"
            if mapping["generationMode"] != expected:
                raise ValueError("Generation mode conflicts with ontology")
            if kind not in set(CAMPAIGN_TYPES) | set(PLANNED_TYPES) | FOLLOW_UP:
                raise ValueError(f"Type has no declared calibration role: {kind}")
            build_event(kind, actors=row["actorIds"], targets=row["targetIds"], details=mapping["details"],
                        occurrence_id=row["occurrenceId"], generation_key="selection:" + row["occurrenceId"],
                        week_index=(first - start).days // 7)
        elif mapping["status"] == "ontology_gap":
            if mapping["eventType"] is not None or mapping["generationMode"] != "unclassified":
                raise ValueError("Ontology gap carries an executable mapping")
            if mode == "validated_counts":
                raise ValueError("Validated counts require resolved ontology gaps")
            if supported_only:
                continue
        else:
            raise ValueError("Unknown mapping status")
        if mode == "validated_counts":
            if review["status"] != "independently_accepted":
                raise ValueError("Validated counts require independent occurrence review")
            if first != last:
                raise ValueError("Validated counts require resolved onset dates")
        selected.append(row)
    if mode == "validated_counts":
        require_complete_count_panel(selected, panel or [], campaign_id, start, end)
    return sorted(selected, key=lambda r: (r["occurred"]["startDate"],
                  r.get("sameDayOrder") if r.get("sameDayOrder") is not None else -1, r["occurrenceId"]))


def require_complete_count_panel(rows, panel, campaign_id, start, end):
    """Count-only gate: source-frame coverage and reviewed zeros, no actor-risk gate."""
    expected_dates = {(start + timedelta(days=i)).isoformat() for i in range((end-start).days+1)}
    by_day = {}
    for item in panel:
        if item.get("campaignId") == campaign_id and item.get("date") in expected_dates:
            if item["date"] in by_day:
                raise ValueError("Duplicate daily count-panel row")
            by_day[item["date"]] = item
    if set(by_day) != expected_dates:
        raise ValueError("Count observation panel is incomplete")
    for day, item in by_day.items():
        total = item.get("completeObservedTotal")
        if (type(total) is not int or total < 0 or item.get("panelComplete") is not True
            or item.get("independentStatus") != "accepted" or not item.get("sourceReceipts")
            or not item.get("policyId") or not item.get("coderId") or not item.get("secondCoderId")
            or item["coderId"] == item["secondCoderId"] or (total == 0 and item.get("reviewedZero") is not True)):
            raise ValueError(f"Unverified daily count target: {day}")
        if total != sum(r["occurred"]["startDate"] == day for r in rows):
            raise ValueError(f"Count panel and selected occurrences disagree: {day}")
