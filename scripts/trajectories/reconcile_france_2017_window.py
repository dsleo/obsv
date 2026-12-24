"""Reconcile source records into a cautious France-2017 occurrence ledger.

Verified WCEP facts may link to canonical occurrence annotations. GDELT rows
are collapsed only when date, URL, actor pair, CAMEO code and action location
all match; those clusters remain unclassified candidates because their source
rows lack article text.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import csv
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/trajectories/historical/events"
ANN = OUT / "annotations"
START, END = "2016-12-04", "2017-04-22"


def normalize_url(value: str) -> str:
    parsed = urlsplit(value)
    query = [(key, val) for key, val in parse_qsl(parsed.query, keep_blank_values=True)
             if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}]
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path, urlencode(query), ""))


def new_occurrences() -> list[dict]:
    base_review = {
        "status": "agent_checked", "reviewer": "codex",
        "method": "publisher page inspection plus WCEP source-record comparison",
        "reviewedOn": "2026-12-09", "independentStatus": "pending",
    }
    return [
        {
            "occurrenceId": "hist:fr-2017:lepen-beirut-visit",
            "campaignId": "fr-presidential-2017",
            "title": "Le Pen walks out of Beirut meeting during Lebanon visit",
            "observedType": "campaign_visit",
            "actorIds": ["marine-le-pen"], "targetIds": [],
            "occurred": {"startDate": "2017-02-21", "endDate": "2017-02-21", "precision": "day", "timezone": "Europe/Paris"},
            "publishedAt": None, "firstKnownAt": None,
            "evidence": [
                {"sourceRecordId": "wcep:99d9f050546a8835c17f78ec", "supportKind": "curated_daily_listing"},
                {"sourceRecordId": "verification:lepen-beirut-2017", "supportKind": "publisher_inspection"},
            ],
            "review": {
                **base_review,
                "notes": "Al Jazeera dates the meeting and walkout to 21 February. Model one campaign visit with an interrupted meeting; do not turn the controversy into a second occurrence.",
            },
            "mapping": {
                "eventType": "campaign_visit", "generationMode": "campaign_dependent", "status": "supported",
                "details": {"visit_id": "lepen-lebanon-visit-2017", "location_id": "beirut", "purpose": "foreign_policy_visit"},
                "threadId": None, "stage": None,
            },
            "sameDayOrder": None, "rateFitEligible": False,
        },
        {
            "occurrenceId": "hist:fr-2017:lepen-moscow-visit",
            "campaignId": "fr-presidential-2017",
            "title": "Le Pen meets Putin in Moscow",
            "observedType": "campaign_visit",
            "actorIds": ["marine-le-pen"], "targetIds": [],
            "occurred": {"startDate": "2017-03-24", "endDate": "2017-03-24", "precision": "day", "timezone": "Europe/Paris"},
            "publishedAt": None, "firstKnownAt": None,
            "evidence": [
                {"sourceRecordId": "wcep:88c4108841edb1c313b7701c", "supportKind": "curated_daily_listing"},
                {"sourceRecordId": "verification:lepen-moscow-2017", "supportKind": "publisher_inspection"},
            ],
            "review": {
                **base_review,
                "notes": "Reuters reprint dates the Kremlin meeting to 24 March. This is separate from Le Pen’s policy position stated after the meeting.",
            },
            "mapping": {
                "eventType": "campaign_visit", "generationMode": "campaign_dependent", "status": "supported",
                "details": {"visit_id": "lepen-moscow-putin-meeting-2017", "location_id": "moscow", "purpose": "foreign_policy_visit"},
                "threadId": None, "stage": None,
            },
            "sameDayOrder": 0, "rateFitEligible": False,
            "relatedOccurrenceIds": ["hist:fr-2017:lepen-russia-sanctions-position"],
        },
        {
            "occurrenceId": "hist:fr-2017:lepen-russia-sanctions-position",
            "campaignId": "fr-presidential-2017",
            "title": "Le Pen says she would consider lifting EU sanctions on Russia if elected",
            "observedType": "campaign_statement",
            "actorIds": ["marine-le-pen"], "targetIds": [],
            "occurred": {"startDate": "2017-03-24", "endDate": "2017-03-24", "precision": "day", "timezone": "Europe/Paris"},
            "publishedAt": None, "firstKnownAt": None,
            "evidence": [
                {"sourceRecordId": "wcep:88c4108841edb1c313b7701c", "supportKind": "curated_daily_listing"},
                {"sourceRecordId": "verification:lepen-moscow-2017", "supportKind": "publisher_inspection"},
            ],
            "review": {
                **base_review,
                "notes": "Reuters reprint states that after the meeting Le Pen said she would consider how to swiftly lift EU sanctions if elected. Mapped as a policy-position statement, not as an implemented policy or a definite promise to lift them.",
            },
            "mapping": {
                "eventType": "statement", "generationMode": "campaign_dependent", "status": "supported",
                "details": {"claim_id": "lepen-consider-eu-russia-sanctions", "statement_kind": "policy_position", "policy_area_id": "foreign_policy:russia_sanctions"},
                "threadId": None, "stage": None,
            },
            "sameDayOrder": 1, "rateFitEligible": False,
            "relatedOccurrenceIds": ["hist:fr-2017:lepen-moscow-visit"],
        },
        {
            "occurrenceId": "hist:fr-2017:marseille-election-attack-plot-foiled",
            "campaignId": "fr-presidential-2017",
            "title": "Police foil an attack plot in Marseille days before the first round",
            "observedType": "security_context",
            "actorIds": [], "targetIds": [],
            "occurred": {"startDate": "2017-04-18", "endDate": "2017-04-18", "precision": "day", "timezone": "Europe/Paris"},
            "publishedAt": None, "firstKnownAt": None,
            "evidence": [
                {"sourceRecordId": "wcep:2d883ec6c983917e7034e606", "supportKind": "curated_daily_listing"},
                {"sourceRecordId": "verification:marseille-election-plot-2017", "supportKind": "publisher_inspection"},
            ],
            "review": {
                **base_review,
                "notes": "The Guardian reports that police arrested two suspects and seized weapons and bomb-making materials, and that the Interior Minister described an imminent attack days before the first round. Treat this as one security-context occurrence; campaign teams receiving suspect photos are impacts/details, not additional plot events.",
            },
            "mapping": {
                "eventType": "context:security", "generationMode": "planned_sequence", "status": "supported",
                "details": {"context_id": "marseille-election-plot-foiled-2017", "geography_id": "marseille", "summary": "Police foil an imminent attack plot shortly before the first round"},
                "threadId": None, "stage": None,
            },
            "sameDayOrder": None, "rateFitEligible": False,
        },
        {
            "occurrenceId": "hist:fr-2017:leroux-preliminary-investigation",
            "campaignId": "fr-presidential-2017",
            "title": "Financial prosecutors open a preliminary investigation into Bruno Le Roux",
            "observedType": "justice_context",
            "actorIds": [], "targetIds": [],
            "occurred": {"startDate": "2017-03-21", "endDate": "2017-03-21", "precision": "day", "timezone": "Europe/Paris"},
            "publishedAt": None, "firstKnownAt": None,
            "evidence": [
                {"sourceRecordId": "wcep:20d7379e0f06e9e2d924b469", "supportKind": "curated_daily_listing"},
                {"sourceRecordId": "verification:leroux-resignation-2017", "supportKind": "publisher_inspection"},
            ],
            "review": {
                **base_review,
                "notes": "The Guardian reports that the financial prosecutor’s office placed Le Roux under preliminary investigation before his resignation. Record this procedural development separately from his later departure; allegations are not adjudicated here.",
            },
            "mapping": {
                "eventType": "context:justice", "generationMode": "planned_sequence", "status": "supported",
                "details": {"context_id": "leroux-preliminary-investigation-2017", "summary": "Preliminary investigation announced concerning parliamentary employment of family members"},
                "threadId": None, "stage": None,
            },
            "sameDayOrder": 0, "rateFitEligible": False,
            "relatedOccurrenceIds": ["hist:fr-2017:leroux-resigns"],
        },
        {
            "occurrenceId": "hist:fr-2017:leroux-resigns",
            "campaignId": "fr-presidential-2017",
            "title": "Bruno Le Roux resigns as Interior Minister amid jobs scandal",
            "observedType": "institutional_context",
            "actorIds": [], "targetIds": [],
            "occurred": {"startDate": "2017-03-21", "endDate": "2017-03-21", "precision": "day", "timezone": "Europe/Paris"},
            "publishedAt": None, "firstKnownAt": None,
            "evidence": [
                {"sourceRecordId": "wcep:20d7379e0f06e9e2d924b469", "supportKind": "curated_daily_listing"},
                {"sourceRecordId": "verification:leroux-resignation-2017", "supportKind": "publisher_inspection"},
            ],
            "review": {
                **base_review,
                "notes": "The Guardian dates Le Roux’s resignation to 21 March and reports that President Hollande accepted it. This is separate from the preliminary investigation announced earlier the same day.",
            },
            "mapping": {
                "eventType": "context:institutional", "generationMode": "planned_sequence", "status": "supported",
                "details": {"context_id": "leroux-resignation-2017", "summary": "Interior Minister resigns and is replaced during the presidential campaign"},
                "threadId": None, "stage": None,
            },
            "sameDayOrder": 1, "rateFitEligible": False,
            "relatedOccurrenceIds": ["hist:fr-2017:leroux-preliminary-investigation"],
        },
    ]


def integrate_annotations() -> None:
    occurrence_path = ANN / "occurrences.json"
    data = json.loads(occurrence_path.read_text(encoding="utf-8"))
    known = {row["occurrenceId"]: row for row in data["occurrences"]}
    for row in new_occurrences():
        if row["occurrenceId"] not in known:
            data["occurrences"].append(row)
        else:
            known[row["occurrenceId"]]["sameDayOrder"] = row["sameDayOrder"]
    attack = next(row for row in data["occurrences"] if row["occurrenceId"] == "hist:fr-2017:champs-elysees-attack")
    alias_source = "wcep:8bbd6c567ddc4c2ca9c31f2f"
    if not any(item["sourceRecordId"] == alias_source for item in attack["evidence"]):
        attack["evidence"].append({"sourceRecordId": alias_source, "supportKind": "next_day_recap_same_occurrence"})
        attack["review"]["notes"] += " The 21 April WCEP recap says the attack happened the previous day; linked here as corroboration, not counted as another security event."
    data["occurrences"].sort(key=lambda row: (row["campaignId"], row["occurred"]["startDate"], row["occurrenceId"]))
    occurrence_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    verification_path = ANN / "publisher-verifications.json"
    verifications = json.loads(verification_path.read_text(encoding="utf-8"))
    by_id = {row["sourceRecordId"]: row for row in verifications["records"]}
    additions = [
        {
            "sourceRecordId": "verification:lepen-beirut-2017", "kind": "publisher_verification",
            "campaignIds": ["fr-presidential-2017"],
            "url": "https://www.aljazeera.com/news/2017/2/21/marine-le-pen-stirs-headscarf-controversy-in-lebanon",
            "publisher": "Al Jazeera", "publicationDate": "2017-02-21",
            "shortExcerpt": "Le Pen walked away from a meeting with Lebanon’s top Sunni Muslim religious leader after refusing to wear a headscarf.",
            "verifiedClaims": ["Lebanon visit", "meeting walkout", "date"],
            "inspectionMethod": "Direct publisher page inspection; headline and dated story checked against WCEP listing.",
            "reviewedOn": "2026-12-09", "independentReviewStatus": "pending",
            "license": "Publisher rights reserved; short evidence excerpt only",
        },
        {
            "sourceRecordId": "verification:lepen-moscow-2017", "kind": "publisher_verification",
            "campaignIds": ["fr-presidential-2017"],
            "url": "https://uk.investing.com/news/world-news/le-pen-says,-if-elected,-will-mull-swift-lifting-of-russia-sanctions-163300",
            "publisher": "Reuters (republished by Investing.com)", "publicationDate": "2017-03-24",
            "shortExcerpt": "After meeting Putin, Le Pen said she would consider how to swiftly lift EU sanctions on Russia if elected.",
            "verifiedClaims": ["Moscow meeting with Putin", "post-meeting sanctions position", "date"],
            "inspectionMethod": "Direct Reuters-syndicated page inspection; dated text checked against the WCEP listing.",
            "reviewedOn": "2026-12-09", "independentReviewStatus": "pending",
            "license": "Publisher rights reserved; short evidence excerpt only",
        },
        {
            "sourceRecordId": "verification:marseille-election-plot-2017", "kind": "publisher_verification",
            "campaignIds": ["fr-presidential-2017"],
            "url": "https://www.theguardian.com/world/2017/apr/18/french-police-arrest-two-over-attack-plot-days-before-presidential-vote-marseille",
            "publisher": "The Guardian", "publishedAt": "2017-04-18T16:26:00+02:00", "publicationDate": "2017-04-18",
            "shortExcerpt": "Police in Marseille have seized guns and bomb-making materials after arresting two men suspected of planning an imminent and violent attack days before the first round.",
            "verifiedClaims": ["two arrests", "weapons and bomb-making materials seized", "imminent attack plot", "campaign-period relevance", "date"],
            "inspectionMethod": "Direct publisher page inspection; dated report and campaign-period context checked.",
            "reviewedOn": "2026-12-09", "independentReviewStatus": "pending",
            "license": "Publisher rights reserved; short evidence excerpt only",
        },
        {
            "sourceRecordId": "verification:leroux-resignation-2017", "kind": "publisher_verification",
            "campaignIds": ["fr-presidential-2017"],
            "url": "https://www.theguardian.com/world/2017/mar/21/french-interior-minister-resigns-holiday-jobs-daughters-bruno-le-roux",
            "publisher": "The Guardian", "publishedAt": "2017-03-21T19:08:00+01:00", "publicationDate": "2017-03-21",
            "shortExcerpt": "Bruno Le Roux stood down hours after the financial prosecutor’s office announced they were putting him under preliminary investigation.",
            "verifiedClaims": ["preliminary investigation announcement", "resignation", "temporal order", "date", "presidential campaign context"],
            "inspectionMethod": "Direct publisher page inspection; dated article checked for event sequence and election-period context.",
            "reviewedOn": "2026-12-09", "independentReviewStatus": "pending",
            "license": "Publisher rights reserved; short evidence excerpt only",
        },
    ]
    for row in additions:
        by_id.setdefault(row["sourceRecordId"], row)
    verifications["records"] = sorted(by_id.values(), key=lambda row: row["sourceRecordId"])
    verification_path.write_text(json.dumps(verifications, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    adjudication_path = ANN / "adjudications.json"
    adjudications = json.loads(adjudication_path.read_text(encoding="utf-8"))
    ids = {row["id"] for row in adjudications["decisions"]}
    decisions = [
        {
            "id": "lepen-beirut-visit-occurrence",
            "status": "agent_resolved_independent_review_pending",
            "sourceRecordIds": ["wcep:99d9f050546a8835c17f78ec", "verification:lepen-beirut-2017"],
            "occurrenceIds": ["hist:fr-2017:lepen-beirut-visit"],
            "decision": "Represent the 21 February trip/meeting as one campaign_visit. The walkout and headscarf dispute are details of that visit, not separate event arrivals.",
            "quarantinedClaim": "A separate walkout event type is needed for this occurrence.",
        },
        {
            "id": "lepen-moscow-meeting-and-position",
            "status": "agent_resolved_independent_review_pending",
            "sourceRecordIds": ["wcep:88c4108841edb1c313b7701c", "verification:lepen-moscow-2017"],
            "occurrenceIds": ["hist:fr-2017:lepen-moscow-visit", "hist:fr-2017:lepen-russia-sanctions-position"],
            "decision": "Split the 24 March Moscow meeting from Le Pen’s post-meeting statement about considering a lift of EU sanctions if elected. Preserve the shared source and date; do not claim a definite implemented policy.",
            "quarantinedClaim": "WCEP wording alone establishes a binding promise to lift sanctions.",
        },
        {
            "id": "champs-elysees-next-day-recap-dedup",
            "status": "agent_resolved_independent_review_pending",
            "sourceRecordIds": ["wcep:1193ee09bd173a810246d273", "wcep:8bbd6c567ddc4c2ca9c31f2f"],
            "occurrenceIds": ["hist:fr-2017:champs-elysees-attack"],
            "decision": "The 21 April summary explicitly refers to the previous day’s Champs-Élysées attack. Link it to the 20 April occurrence and do not count a second attack; interruption of campaigning remains an impact annotation, not a second arrival.",
            "quarantinedClaim": "The next-day report is a distinct security incident.",
        },
        {
            "id": "marseille-election-plot-context-occurrence",
            "status": "agent_resolved_independent_review_pending",
            "sourceRecordIds": ["wcep:2d883ec6c983917e7034e606", "verification:marseille-election-plot-2017"],
            "occurrenceIds": ["hist:fr-2017:marseille-election-attack-plot-foiled"],
            "decision": "Represent the 18 April arrests and seizure of plot materials as one security-context occurrence. Campaign teams receiving photos of the suspects are consequences and details of the same plot, not separate occurrences. Keep it separate from the 20 April Champs-Élysées attack because the date, suspects and incident differ.",
            "quarantinedClaim": "The two-day proximity to the Champs-Élysées attack makes these reports one occurrence.",
        },
        {
            "id": "leroux-investigation-and-resignation-split",
            "status": "agent_resolved_independent_review_pending",
            "sourceRecordIds": ["wcep:20d7379e0f06e9e2d924b469", "verification:leroux-resignation-2017"],
            "occurrenceIds": ["hist:fr-2017:leroux-preliminary-investigation", "hist:fr-2017:leroux-resigns"],
            "decision": "Split the preliminary investigation announcement from Le Roux’s resignation later on 21 March. The Guardian explicitly orders the two developments; both share one report but represent separate justice and institutional context occurrences.",
            "quarantinedClaim": "The WCEP summary's single sentence should count as one indivisible event.",
        },
    ]
    adjudications["decisions"].extend(row for row in decisions if row["id"] not in ids)
    adjudication_path.write_text(json.dumps(adjudications, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_gdelt_clusters() -> dict:
    source_path = OUT / "gdelt-candidate-actor-review-2017-window.jsonl"
    groups: dict[tuple, list[dict]] = {}
    code_counts = Counter()
    actor_hit_counts = Counter()
    source_urls = set()
    source_dates = set()
    for line in source_path.open(encoding="utf-8"):
        row = json.loads(line)
        code_counts[row["eventCode"]] += 1
        actor_hit_counts.update(row.get("candidateActorHits", []))
        source_urls.add(row["sourceUrl"])
        source_dates.add(row["eventDate"])
        key = tuple(row[field] for field in ("eventDate", "sourceUrl", "actor1Name", "actor2Name", "eventCode", "actionGeoFullName"))
        groups.setdefault(key, []).append(row)
    wcep_urls = set()
    for line in (OUT / "france-candidates.jsonl").open(encoding="utf-8"):
        candidate = json.loads(line)
        if candidate.get("date") and START <= candidate["date"] <= END and "fr-presidential-2017" in candidate.get("campaignIds", []):
            wcep_urls.update(normalize_url(value) for value in candidate.get("sourceUrls", []))
    normalized_actor_urls = {normalize_url(value) for value in source_urls}
    cluster_path = OUT / "gdelt-candidate-actor-clusters-2017-window.jsonl"
    count_by_members = Counter()
    with cluster_path.open("w", encoding="utf-8") as handle:
        for key, rows in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1], item[0][2], item[0][3], item[0][4])):
            digest = sha256(json.dumps(key, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()
            cluster = {
                "clusterId": "gdelt-cluster:" + digest[:24],
                "status": "metadata_reviewed_source_candidate_not_canonical_occurrence",
                "reviewedOn": "2026-12-09",
                "reviewDisposition": "retain_for_article_text_review; do_not_add_to_historical_counts",
                "eventDate": key[0], "sourceUrl": key[1],
                "actor1Name": key[2], "actor2Name": key[3], "eventCode": key[4],
                "actionGeoFullName": key[5],
                "candidateActorHits": sorted({name for row in rows for name in row.get("candidateActorHits", [])}, key=str.casefold),
                "sourceGlobalEventIds": sorted(row["globalEventId"] for row in rows),
                "sourceArchives": sorted({row["sourceArchive"] for row in rows}),
                "memberCount": len(rows),
                "rowMetrics": [{"globalEventId": row["globalEventId"], "numMentions": row["numMentions"], "numSources": row["numSources"], "numArticles": row["numArticles"]} for row in rows],
                "ontologyEventType": None,
                "reviewNote": "Metadata review is complete for actor names, event code, date, location and URL equality. This source cluster has no article title/text and no exact URL link to a WCEP source summary; it cannot yet be mapped to a canonical campaign/context event or counted. CAMEO actor interaction is not itself a project campaign occurrence.",
            }
            handle.write(json.dumps(cluster, ensure_ascii=False, sort_keys=True) + "\n")
            count_by_members[len(rows)] += 1
    result = {
        "schemaVersion": 1,
        "datasetId": "gdelt-actor-clusters-fr-presidential-2017-20w",
        "status": "metadata_reviewed_source_candidates_not_canonical_occurrences",
        "window": {"start": START, "end": END, "inclusiveDays": 140, "weeks": 20},
        "sourceDataset": source_path.name,
        "sourceSha256": sha256(source_path.read_bytes()).hexdigest(),
        "inputRows": sum(count * members for members, count in count_by_members.items()),
        "clusterCount": sum(count_by_members.values()),
        "sourceRowsCollapsedAsExactMetadataRepeats": sum((members - 1) * count for members, count in count_by_members.items()),
        "repeatedClusters": sum(count for members, count in count_by_members.items() if members > 1),
        "maximumClusterSize": max(count_by_members) if count_by_members else 0,
        "clusterMembersFrequency": {str(k): v for k, v in sorted(count_by_members.items())},
        "metadataReview": {
            "reviewedClusters": sum(count_by_members.values()),
            "clustersPromotedToCanonicalOccurrences": 0,
            "reason": "GDELT actor rows contain coded actor interactions and source URLs but not titles or article text; candidate actor participation and code/date coincidences cannot prove a campaign occurrence.",
            "uniqueSourceUrls": len(source_urls),
            "uniqueEventDates": len(source_dates),
            "eventCodeValueCount": len(code_counts),
            "eventCodeRowCounts": dict(sorted(code_counts.items())),
            "candidateActorHitRowCounts": dict(sorted(actor_hit_counts.items())),
            "exactWcepSourceUrlMatchesAfterTrackingCleanup": len(wcep_urls & normalized_actor_urls),
        },
        "groupingKey": ["eventDate", "sourceUrl", "actor1Name", "actor2Name", "eventCode", "actionGeoFullName"],
        "output": {"file": cluster_path.name, "sha256": sha256(cluster_path.read_bytes()).hexdigest(), "bytes": cluster_path.stat().st_size},
        "limitations": ["Metadata equality is a conservative record-dedup rule, not proof of a shared real-world occurrence.", "The retained rows have no article titles or text, so none receives an accepted ontology event type.", "Candidate actor coding omits many campaign participants and includes non-campaign interactions."],
    }
    (OUT / "gdelt-candidate-actor-clusters-2017-window.manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def build_wcep_crosswalk() -> dict:
    occurrence_data = json.loads((ANN / "occurrences.json").read_text(encoding="utf-8"))
    by_source: dict[str, list[str]] = {}
    for occurrence in occurrence_data["occurrences"]:
        if occurrence["campaignId"] != "fr-presidential-2017" or not START <= occurrence["occurred"]["startDate"] <= END:
            continue
        for evidence in occurrence["evidence"]:
            by_source.setdefault(evidence["sourceRecordId"], []).append(occurrence["occurrenceId"])
    manual = {
        "wcep:8bbd6c567ddc4c2ca9c31f2f": ["hist:fr-2017:champs-elysees-attack"],
    }
    for source_id, ids in manual.items():
        by_source[source_id] = sorted(set(by_source.get(source_id, []) + ids))
    triage_path = OUT / "benchmark/wcep-2017-20-week-ontology-review.csv"
    source_rows = {row["sourceRecordId"]: row for row in (json.loads(line) for line in (OUT / "france-candidates.jsonl").open(encoding="utf-8"))
                   if row["date"] and START <= row["date"] <= END and "fr-presidential-2017" in row["campaignIds"]}
    queue_path = OUT / "benchmark/wcep-2017-20-week-canonical-crosswalk.jsonl"
    disposition_counts = Counter()
    context_candidates = []
    context_decision_path = OUT / "benchmark/wcep-context-review-decisions-2017-window.json"
    context_decision_data = json.loads(context_decision_path.read_text(encoding="utf-8")) if context_decision_path.exists() else {}
    reviewed_exclusions = {row["sourceRecordId"]: row["decision"] for row in context_decision_data.get("exclusions", [])}

    def context_type(row: dict) -> str:
        text = row["summary"].casefold()
        category = row["sourceCategory"].casefold()
        if category == "business and economy":
            return "context:economy"
        if category == "international relations":
            return "context"
        if category == "politics and elections":
            return "context:institutional"
        if category == "law and crime":
            return "context:justice" if any(term in text for term in ("trial", "stand trial", "resigns", "scandal")) else "context:security"
        if category == "armed conflicts and attacks":
            return "context:security"
        return "context"

    with triage_path.open(encoding="utf-8-sig", newline="") as handle, queue_path.open("w", encoding="utf-8") as out:
        for row in csv.DictReader(handle):
            ids = sorted(set(by_source.get(row["sourceRecordId"], [])))
            source = source_rows.get(row["sourceRecordId"], {})
            if ids:
                disposition = "linked_to_canonical_occurrence" if len(ids) == 1 else "source_supports_multiple_canonical_occurrences"
            elif row["triageStatus"] == "measurement_not_occurrence":
                disposition = "excluded_poll_measurement"
            elif row["triageStatus"] == "standing_rule_not_occurrence":
                disposition = "excluded_standing_rule"
            elif row["triageStatus"] == "outside_campaign_scope":
                disposition = "excluded_from_campaign_trail"
            elif row["sourceRecordId"] in reviewed_exclusions:
                disposition = "excluded_from_campaign_trail"
            elif row["triageStatus"] == "possible_ontology_gap":
                disposition = "separate_gap_or_phase_boundary_review"
            else:
                disposition = "unresolved_context_occurrence_candidate"
            record = {
                "sourceRecordId": row["sourceRecordId"], "listingDate": row["date"],
                "summary": row["summary"], "sourceUrls": source.get("sourceUrls", []),
                "triageStatus": row["triageStatus"], "ontologySuggestion": row["ontologySuggestion"],
                "canonicalOccurrenceIds": ids, "disposition": disposition,
                "occurrenceDateBasis": "WCEP listing day; verify against publisher source for unresolved candidates",
                "reviewStatus": ("linked_source_review_pending_independent_review" if ids
                                 else "agent_reviewed_scope_exclusion" if row["sourceRecordId"] in reviewed_exclusions
                                 else "triage_only"),
                "reviewDecision": reviewed_exclusions.get(row["sourceRecordId"]),
            }
            out.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            disposition_counts[disposition] += 1
            if disposition == "unresolved_context_occurrence_candidate":
                source = source_rows.get(row["sourceRecordId"], {})
                candidate_id = "wcep-context-candidate:" + sha256(row["sourceRecordId"].encode()).hexdigest()[:20]
                context_candidates.append({
                    "candidateOccurrenceId": candidate_id,
                    "sourceRecordId": row["sourceRecordId"],
                    "campaignId": "fr-presidential-2017",
                    "listingDate": row["date"],
                    "eventTypeSuggestion": context_type({**row, **source}),
                    "generationModeSuggestion": "planned_sequence",
                    "summary": row["summary"],
                    "sourceUrls": source.get("sourceUrls", []),
                    "status": "unverified_context_candidate_not_counted_as_canonical",
                    "dateBasis": "WCEP daily listing date; compare linked publisher date before replay or count fitting",
                    "actorIds": [],
                    "dedupLinks": [],
                })
    candidate_path = OUT / "benchmark/wcep-context-occurrence-candidates-2017-window.jsonl"
    candidate_path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in context_candidates), encoding="utf-8")
    context_manifest = {
        "schemaVersion": 1,
        "datasetId": "wcep-fr-context-candidates-fr-presidential-2017-20w",
        "status": "unverified_occurrence_candidates_not_scoring_targets",
        "window": {"start": START, "end": END, "inclusiveDays": 140, "weeks": 20},
        "candidateCount": len(context_candidates),
        "eventTypeSuggestionCounts": dict(Counter(row["eventTypeSuggestion"] for row in context_candidates)),
        "sourceWcepRecords": [row["sourceRecordId"] for row in context_candidates],
        "output": {"file": candidate_path.name, "sha256": sha256(candidate_path.read_bytes()).hexdigest(), "bytes": candidate_path.stat().st_size},
        "limitations": ["These are editor-selected WCEP summaries, not a complete context-event census.", "The listing day is not independently checked against each publisher article.", "Context relevance and duplicate identity still need adjudication; suggestions are not event labels."],
    }
    (OUT / "benchmark/wcep-context-occurrence-candidates-2017-window.manifest.json").write_text(json.dumps(context_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "recordCount": sum(disposition_counts.values()),
        "dispositions": dict(disposition_counts),
        "contextCandidateCount": len(context_candidates),
        "contextTypeSuggestions": context_manifest["eventTypeSuggestionCounts"],
        "output": queue_path.name,
        "outputSha256": sha256(queue_path.read_bytes()).hexdigest(),
    }


def main() -> None:
    integrate_annotations()
    clusters = build_gdelt_clusters()
    crosswalk = build_wcep_crosswalk()
    print(json.dumps({"gdeltClusters": {k: clusters[k] for k in ("inputRows", "clusterCount", "sourceRowsCollapsedAsExactMetadataRepeats", "repeatedClusters", "maximumClusterSize")}, "wcepCrosswalk": crosswalk}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
