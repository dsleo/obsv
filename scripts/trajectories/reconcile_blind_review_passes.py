"""Compare independent source-only coding proposals without accepting either."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.historical_events import DEFAULT_OUT


DRAFTS = Path("completion/agent-review-drafts")
FROZEN_REVIEW_INPUTS = {
    "fr-presidential-2017": {
        "completion/blind-review-inputs/fr-presidential-2017.jsonl": "99901ee254c75570b545dfa66dc5f8c56c0929357908abf19e17851cc9fc6d4a",
    },
    "fr-presidential-2022": {
        "completion/blind-review-inputs/fr-presidential-2022.jsonl": "03d1f854d5533378887ccdc2a1e45d33605e8c32cd6083504c0e38b150864e25",
    },
}
FROZEN_POLICY_INPUTS = {
    "benchmark/counting-policy-presidential-20-week-v2.json": "cc84d1853ecf622249a6a085bdce5c9b109b64b3c688198f2883abfdc16c2328",
    "benchmark/observation-protocol-v2.json": "f37e1548bab59c5ffc4a047549a29ea40ec1271b80a4fd1d73e0f966978e8b6c",
}
PASS_PAIRS = {
    "fr-presidential-2017": (
        "2017-gpt-6.2-astra.jsonl", "2017-gpt-6.1-sol-second.jsonl", "sourceRecordIds", "blindItemKey"),
    "fr-presidential-2022": (
        "2022-gpt-6.1-terra.jsonl", "2022-gpt-6.2-sol-second.jsonl", "sourceRecordIds", "sourceRecordId"),
}
OUTPUT = Path("completion/blind-coding-crosspass-reconciliation.json")


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def ids(row: dict, field: str) -> set[str]:
    value = row.get(field)
    if isinstance(value, str):
        return {value}
    return set(value or [])


def decision(row: dict) -> str:
    value = row.get("decision", row.get("proposalStatus", "uncertain"))
    if value in {"include", "provisional_include", "propose_include"}:
        return "include"
    if isinstance(value, str) and value.startswith("exclude"):
        return "exclude"
    return "uncertain"


def verify_frozen_inputs(events: Path, campaign_id: str) -> dict:
    expected = {**FROZEN_REVIEW_INPUTS[campaign_id], **FROZEN_POLICY_INPUTS}
    actual = {relative: sha256((events / relative).read_bytes()).hexdigest() for relative in expected}
    stale = [relative for relative, value in expected.items() if actual[relative] != value]
    if stale:
        raise ValueError(f"Blind coding inputs changed since review: {', '.join(stale)}")
    return actual


def proposal_signature(row: dict) -> dict:
    raw_decision = row.get("decision", row.get("proposalStatus", "uncertain"))
    if isinstance(raw_decision, str) and raw_decision.startswith("duplicate"):
        normalized_decision = "duplicate"
    else:
        normalized_decision = decision(row)
    date_value = row.get("proposedDate") or row.get("occurrenceDate") or row.get("proposedOccurrenceDate")
    interval = row.get("proposedInterval")
    if isinstance(interval, dict):
        date_value = interval.get("startDate") or interval.get("start") or date_value
        interval_end = interval.get("endDate") or interval.get("end")
    else:
        date_interval = row.get("dateInterval") if isinstance(row.get("dateInterval"), dict) else {}
        interval_end = row.get("proposedIntervalEnd") or date_interval.get("endDate")
    actors = row.get("actors") or []
    if isinstance(actors, str):
        actors = [actors]
    atomicity = row.get("atomicity") or row.get("atomicityAndUncertainty")
    if isinstance(atomicity, str):
        lower = atomicity.lower()
        atomicity = "compound" if "compound" in lower else "duplicate" if "duplicate" in lower else "single" if "one act" in lower or "one occurrence" in lower else None
    return {
        "decision": normalized_decision,
        "date": date_value,
        "intervalEnd": interval_end,
        "type": row.get("proposedType") or row.get("type") or row.get("eventType"),
        "actors": sorted(set(actors)),
        "atomicity": atomicity,
        "summary": row.get("proposedEvent") or row.get("occurrence") or row.get("summary"),
    }


def proposal_signatures(rows_for_source: list[dict]) -> list[dict]:
    proposals = []
    for row in rows_for_source:
        proposals.append(proposal_signature(row))
        nested = row.get("additionalOccurrenceProposals") or []
        for proposal in nested:
            inherited = {"actors": row.get("actors", [])}
            proposals.append(proposal_signature({**inherited, **proposal}))
    return sorted(proposals, key=lambda proposal: json.dumps(proposal, sort_keys=True, ensure_ascii=False))


def signature_key(proposal: dict) -> tuple:
    return (proposal["decision"], proposal["date"], proposal["intervalEnd"], proposal["type"],
            tuple(proposal["actors"]), proposal["atomicity"])


def packet_coverage(expected_ids: set[str], review_files: list[tuple[str, list[dict]]]) -> dict:
    covered: dict[str, list[str]] = {}
    unexpected = set()
    file_details = {}
    for name, file_rows in review_files:
        content_rows = [row for row in file_rows if row.get("recordKind") != "review_scope" and row.get("sourceRecordId")]
        raw_ids = {row["sourceRecordId"] for row in content_rows}
        unexpected.update(raw_ids - expected_ids)
        valid_rows = [row for row in content_rows if row["sourceRecordId"] in expected_ids]
        for row in valid_rows:
            covered.setdefault(row["sourceRecordId"], []).append(name)
        file_details[name] = {"rows": len(file_rows), "packetRows": len(valid_rows), "idsOutsidePacket": len(raw_ids - expected_ids)}
    missing = sorted(expected_ids - set(covered))
    return {
        "coveredUniqueSourceIds": len(covered),
        "missingSourceIds": missing,
        "unexpectedSourceIds": sorted(unexpected),
        "duplicateReviewSourceIds": sorted(source_id for source_id, files in covered.items() if len(files) > 1),
        "files": file_details,
        "completePacketTriage": len(missing) == 0 and not unexpected,
    }


def validate_review_file_scope(file_name: str, file_rows: list[dict], *, packet_sha256: str,
                               policy_sha256: str, require_policy_sha256: bool = True) -> None:
    scope = next((row for row in file_rows if row.get("recordKind") == "review_scope"), None)
    if scope is None:
        raise ValueError(f"Missing source-only review scope in {file_name}")
    if scope.get("inputSHA256") != packet_sha256:
        raise ValueError(f"Missing or stale packet binding in {file_name}")
    if require_policy_sha256 and scope.get("policySHA256") != policy_sha256:
        raise ValueError(f"Missing or stale policy binding in {file_name}")
    if (scope.get("canonicalAnnotationAccessed") is not False
            or scope.get("priorReviewFilesAccessed") is not False
            or scope.get("sourceOnly") is not True):
        raise ValueError(f"Invalid source-only independence scope in {file_name}")
    for row in file_rows:
        if (row.get("canonicalMutationAuthorized") is True
                or row.get("independentAcceptance") is True
                or row.get("countEligible") is True
                or row.get("coverageProof") is True
                or row.get("panelComplete") is True
                or row.get("independentStatus") == "accepted"):
            raise ValueError(f"Prohibited acceptance or coverage claim in {file_name}")


def compare(events: Path = DEFAULT_OUT, *, output_path: Path | None = None) -> dict:
    events = Path(events)
    campaigns = {}
    for campaign, (first_name, second_name, first_id_field, second_id_field) in PASS_PAIRS.items():
        first_path, second_path = events / DRAFTS / first_name, events / DRAFTS / second_name
        if not first_path.exists() or not second_path.exists():
            campaigns[campaign] = {"status": "second_independent_pass_pending",
                                   "availablePasses": [name for name, path in ((first_name, first_path), (second_name, second_path)) if path.exists()]}
            continue
        frozen_inputs = verify_frozen_inputs(events, campaign)
        packet_path = events / next(relative for relative in FROZEN_REVIEW_INPUTS[campaign])
        packet_rows = rows(packet_path)
        expected_packet_ids = {row["sourceRecordId"] for row in packet_rows}
        first_rows, second_rows = rows(first_path), rows(second_path)
        for draft_path, draft_rows in ((first_path, first_rows), (second_path, second_rows)):
            if any(row.get("canonicalMutationAuthorized") is True or row.get("independentAcceptance") is True
                   or row.get("countEligible") is True or row.get("coverageProof") is True for row in draft_rows):
                raise ValueError(f"Review draft makes a prohibited acceptance or coverage claim: {draft_path.name}")
        first: dict[str, list[dict]] = {}
        for row in first_rows:
            for source_id in sorted(ids(row, first_id_field)):
                first.setdefault(source_id, []).append(row)
        second: dict[str, list[dict]] = {}
        for row in second_rows:
            for source_id in sorted(ids(row, second_id_field)):
                second.setdefault(source_id, []).append(row)
        overlap = sorted(set(first) & set(second))
        disagreements = []
        exact_agreements = Counter()
        decision_label_agreements = Counter()
        for source_id in overlap:
            left_rows, right_rows = first[source_id], second[source_id]
            left_decisions = sorted({decision(row) for row in left_rows})
            right_decisions = sorted({decision(row) for row in right_rows})
            if left_decisions == right_decisions and len(left_decisions) == 1:
                decision_label_agreements[left_decisions[0]] += 1
            left_proposals = proposal_signatures(left_rows)
            right_proposals = proposal_signatures(right_rows)
            left_signature_counts = Counter(signature_key(proposal) for proposal in left_proposals)
            right_signature_counts = Counter(signature_key(proposal) for proposal in right_proposals)
            exact = left_signature_counts == right_signature_counts
            if exact:
                exact_agreements[left_decisions[0] if len(left_decisions) == 1 else "mixed"] += 1
            else:
                disagreements.append({
                    "sourceRecordId": source_id,
                    "firstPassDecisions": left_decisions,
                    "secondPassDecisions": right_decisions,
                    "firstPassOccurrenceProposals": left_proposals,
                    "secondPassOccurrenceProposals": right_proposals,
                    "firstPassRowCount": len(left_rows),
                    "secondPassRowCount": len(right_rows),
                    "firstPassReviewStatuses": sorted({row.get("reviewStatus", row.get("proposalStatus", "unspecified")) for row in left_rows}),
                    "secondPassReviewStatuses": sorted({row.get("reviewStatus", row.get("proposalStatus", "unspecified")) for row in right_rows}),
                })
        unexpected_ids = sorted((set(first) | set(second)) - expected_packet_ids)
        campaigns[campaign] = {
            "status": "cross_pass_proposals_compared_human_adjudication_pending",
            "firstPassFile": str((DRAFTS / first_name).as_posix()),
            "secondPassFile": str((DRAFTS / second_name).as_posix()),
            "firstPassSHA256": sha256(first_path.read_bytes()).hexdigest(),
            "secondPassSHA256": sha256(second_path.read_bytes()).hexdigest(),
            "frozenInputSHA256": frozen_inputs,
            "packetRows": len(packet_rows),
            "firstPassRows": len(first_rows), "secondPassRows": len(second_rows),
            "firstPassUniqueSourceIds": len(first), "secondPassUniqueSourceIds": len(second),
            "overlappingSourceIds": len(overlap),
            "decisionLabelAgreementsOnly": dict(sorted(decision_label_agreements.items())),
            "exactOccurrenceLevelAgreements": dict(sorted(exact_agreements.items())),
            "disagreements": disagreements,
            "crossPassSourceIdsOutsideFrozenPacket": unexpected_ids,
            "firstPassOnlySourceIds": sorted(set(first) - set(second)),
            "secondPassOnlySourceIds": sorted(set(second) - set(first)),
            "withinPassDuplicateIds": {
                "first": {key: len(first[key]) for key in sorted(first) if len(first[key]) > 1},
                "second": {key: len(second[key]) for key in sorted(second) if len(second[key]) > 1},
            },
            "canonicalMutationAuthorized": False,
            "acceptance": "No proposal is promoted; mismatches and agreements are evidence for later adjudication only.",
        }
    output = {"schemaVersion": 1, "status": "independent_proposals_reconciled_where_two_passes_exist",
              "campaigns": campaigns}
    packet_path = events / "completion/blind-review-inputs/fr-presidential-2022.jsonl"
    packet = rows(packet_path)
    expected_ids = {row["sourceRecordId"] for row in packet}
    frozen_2022 = verify_frozen_inputs(events, "fr-presidential-2022")
    policy_2022_sha = frozen_2022["benchmark/counting-policy-presidential-20-week-v2.json"]
    coverage_files = [
        events / DRAFTS / "2022-gpt-6.2-sol-second.jsonl",
        events / DRAFTS / "2022-gpt-6.2-astra-remaining.jsonl",
        events / DRAFTS / "2022-gpt-6.2-astra-gap19.jsonl",
    ]
    coverage_rows = []
    for path in coverage_files:
        if not path.exists():
            coverage_rows.append((path.name, []))
            continue
        file_rows = rows(path)
        if path.name in {"2022-gpt-6.2-astra-remaining.jsonl", "2022-gpt-6.2-astra-gap19.jsonl"}:
            validate_review_file_scope(path.name, file_rows,
                packet_sha256=frozen_2022["completion/blind-review-inputs/fr-presidential-2022.jsonl"],
                policy_sha256=policy_2022_sha,
                require_policy_sha256=path.name.endswith("gap19.jsonl"))
        coverage_rows.append((path.name, file_rows))
    coverage = packet_coverage(expected_ids, coverage_rows)
    coverage_file_details = {}
    for path in coverage_files:
        if path.exists():
            file_rows = rows(path)
            coverage_file_details[path.name] = {"exists": True, **coverage["files"][path.name],
                "sha256": sha256(path.read_bytes()).hexdigest()}
            report_path = path.with_name(path.stem + "-report.json")
            if report_path.exists():
                report = json.loads(report_path.read_text())
                if report.get("inputSHA256") and report["inputSHA256"] != frozen_2022["completion/blind-review-inputs/fr-presidential-2022.jsonl"]:
                    raise ValueError(f"Stale source packet binding in {report_path.name}")
        else:
            coverage_file_details[path.name] = {"exists": False}
    output["frPresidential2022PacketCoverage"] = {
        "packetRows": len(packet), "uniquePacketSourceIds": len(expected_ids),
        "coveredUniqueSourceIds": coverage["coveredUniqueSourceIds"],
        "missingSourceIds": coverage["missingSourceIds"],
        "unexpectedSourceIds": coverage["unexpectedSourceIds"],
        "duplicateReviewSourceIds": coverage["duplicateReviewSourceIds"],
        "files": coverage_file_details,
        "packetSHA256": frozen_2022[packet_path.relative_to(events).as_posix()],
        "policySHA256": frozen_2022["benchmark/counting-policy-presidential-20-week-v2.json"],
        "completePacketTriage": coverage["completePacketTriage"],
        "interpretation": "Coverage of source packet rows only; entries still have unresolved evidence, date, scope, identity and human-acceptance questions.",
    }
    primary_path = events / DRAFTS / "2022-gpt-6.2-sol-second.jsonl"
    remaining_path = events / DRAFTS / "2022-gpt-6.2-astra-remaining.jsonl"
    if primary_path.exists() and remaining_path.exists():
        primary = rows(primary_path)
        remaining = [row for row in rows(remaining_path) if row.get("sourceRecordId") in expected_ids]
        primary_by_id = {row["sourceRecordId"]: row for row in primary if row.get("sourceRecordId")}
        remaining_by_id = {row["sourceRecordId"]: row for row in remaining}
        common = sorted(set(primary_by_id) & set(remaining_by_id))
        output["frPresidential2022PrimaryVsRemainder"] = {
            "overlappingSourceIds": len(common),
            "remainderUncertainByPrimaryDecision": dict(sorted(Counter(
                decision(primary_by_id[source_id]) for source_id in common).items())),
            "overlapSourceIds": common,
            "interpretation": "The remainder reviewer marked no-date-anchor passages uncertain. Primary decisions that differ require source-level adjudication; no outcome is promoted.",
        }
    destination = Path(output_path) if output_path is not None else events / OUTPUT
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return output


def main() -> None:
    result = compare()
    print(json.dumps({campaign: {key: value for key, value in item.items()
                                if key in {"status", "firstPassRows", "secondPassRows", "overlappingSourceIds", "agreementsByDecision"}}
                      for campaign, item in result["campaigns"].items()}, indent=2))


if __name__ == "__main__":
    main()
