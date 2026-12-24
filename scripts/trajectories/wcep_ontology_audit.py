"""Create a review-only ontology triage sheet for the 2017, 20-week WCEP slice."""
from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/trajectories/historical/events/france-candidates.jsonl"
OUT = ROOT / "data/trajectories/historical/events/benchmark/wcep-2017-20-week-ontology-review.csv"
START, END = "2016-12-04", "2017-04-22"


def triage(row: dict) -> tuple[str, str, str]:
    text = row["summary"].casefold()
    category = row["sourceCategory"].casefold()
    if "campaign period officially ends" in text:
        return "possible_ontology_gap", "campaign_phase_closed", "A scheduled campaign-phase boundary is not an ordinary event arrival; poll reporting in the same summary is a separate measurement."
    if "pledges to temporarily suspend all immigration" in text:
        return "campaign_event_existing_type", "proposal", "Campaign policy commitment; the poll context in the same summary is not the event being tagged."
    if "poll" in text:
        return "measurement_not_occurrence", "", "Opinion-poll results belong in the observation stream, not event-arrival counts."
    if "voting takes place in the first round" in text:
        return "possible_ontology_gap", "primary_vote_opened", "A voting event is distinct from primary_result; the current ontology has no primary-round-opening event."
    if "protected from a barrage" in text:
        return "standing_rule_not_occurrence", "", "A standing legal communication rule; the blackout date is a phase constraint, not a new news event occurrence."
    if "announces his candidacy for the socialist party nomination" in text:
        return "campaign_event_existing_type", "primary_candidacy", "Candidacy is for the party primary, not the presidential ballot."
    if "first round of voting" in text and "hamon" in text and "wins" in text:
        return "campaign_event_existing_type", "primary_result", "Primary result."
    if "topped former prime minister manuel valls" in text or "hamon wins the french socialist primary" in text:
        return "campaign_event_existing_type", "primary_result", "Primary result."
    if "bayrou drops out" in text:
        return "compound_existing_types", "non_candidacy + endorsement", "Separate public non-candidacy/alliance acts; do not encode as a withdrawal from an active candidacy."
    if "jadot drops out" in text:
        return "campaign_event_existing_type", "withdrawal_with_endorsement", "Withdrawal and support for Hamon are linked but retain the consultation/ratification timing distinction."
    if "announces his support for emmanuel macron" in text or "announces he is backing emmanuel macron" in text:
        return "campaign_event_existing_type", "endorsement", "Public endorsement."
    if "candidate marine le pen" in text and "leaves before her scheduled meeting" in text:
        return "campaign_event_existing_type", "campaign_visit", "Candidate campaign-related diplomatic visit; assess relevance and exact occurrence."
    if "meets with russian president vladimir putin" in text:
        return "compound_existing_types", "campaign_visit + proposal/statement", "Split the visit from the expressed policy position if both are modeled."
    if "manuel valls" in text and "rather than for his own party's nominee" in text:
        return "campaign_event_existing_type", "endorsement", "Public endorsement by a former primary competitor."
    if "attack disrupts campaigning" in text or "disrupts campaigning for the elections" in text:
        return "possible_ontology_gap", "campaign_interruption", "The security context fits; an explicit campaign interruption/state effect is not represented."
    if category in {"law and crime", "armed conflicts and attacks", "disasters and accidents"}:
        return "context_existing_type", "context (security/justice/social as applicable)", "Broad external shock; campaign relevance and deduplication require review."
    if category == "business and economy":
        return "context_existing_type", "context:economy", "Not automatically a campaign event."
    if category == "international relations":
        return "context_existing_type", "context", "Foreign-policy context; current generic context can carry a context identifier."
    if category in {"sports", "arts and culture", "science"}:
        return "outside_campaign_scope", "", "No clear presidential-campaign event in the summary."
    if "resigns" in text:
        return "context_existing_type", "context:institutional", "Government personnel event; campaign relevance needs review."
    if "promises €1 billion" in text:
        return "context_existing_type", "context:institutional/social", "Government response to unrest, rather than a candidate campaign proposal."
    if "begins handing over" in text:
        return "context_existing_type", "context:security", "Security event; not automatically campaign-linked."
    if "pledges" in text or "announces" in text or "agree" in text:
        return "needs_review", "", "The summary alone does not establish an ontology mapping."
    return "context_existing_type", "context", "Generic contextual occurrence; campaign relevance requires review."


def build() -> int:
    rows = [json.loads(line) for line in SOURCE.open(encoding="utf-8")]
    rows = [row for row in rows if START <= row["date"] <= END and "fr-presidential-2017" in row["campaignIds"]]
    with OUT.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = ["sourceRecordId", "date", "sourceCategory", "summary", "sourceUrls", "triageStatus", "ontologySuggestion", "reviewNote", "reviewStatus"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            status, suggestion, note = triage(row)
            writer.writerow({
                "sourceRecordId": row["sourceRecordId"],
                "date": row["date"],
                "sourceCategory": row["sourceCategory"],
                "summary": row["summary"],
                "sourceUrls": " | ".join(row.get("sourceUrls", [])),
                "triageStatus": status,
                "ontologySuggestion": suggestion,
                "reviewNote": note,
                "reviewStatus": "agent_triage_unverified",
            })
    return len(rows)


if __name__ == "__main__":
    print(f"Wrote {build()} WCEP source rows to {OUT.relative_to(ROOT)}")
