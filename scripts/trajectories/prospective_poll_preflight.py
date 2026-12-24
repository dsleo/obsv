"""Check a prospective polling case's freeze inventory before evaluator submission.

This checks submitted file hashes and claimed timestamps, not the authenticity of
receipts, actual publication times, polling methodology, or a predictive score.
"""
from datetime import date, datetime, timezone
from hashlib import sha256
import argparse
import json
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
PARIS = ZoneInfo("Europe/Paris")
REQUIRED_CODE_FILES = frozenset({
    "scripts/trajectories/evaluate_opinion_impacts.py",
    "scripts/trajectories/prospective_poll_preflight.py",
    "scripts/trajectories/opinion_scenario.py",
    "scripts/trajectories/event_threads.py",
    "scripts/trajectories/ontology.py",
    "scripts/trajectories/obsv_runtime.py",
    "scripts/trajectories/impact_context.py",
    "scripts/trajectories/opinion_baseline.py",
    "scripts/trajectories/opinion_transition.py",
})


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def instant(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None else None
    except ValueError:
        return None


def day(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def inspect(plan, *, root=ROOT):
    blockers = []
    if plan.get("schemaVersion") != 1 or plan.get("purpose") != "prospective_held_out_poll_pair":
        raise ValueError("Invalid prospective polling plan schema")
    artifact = plan.get("impactArtifact") or {}
    path = artifact.get("path")
    expected = artifact.get("sha256")
    if not isinstance(path, str) or not path or not isinstance(expected, str) or len(expected) != 64:
        blockers.append("impact_artifact_path_or_hash_missing")
    else:
        file = Path(path)
        file = file if file.is_absolute() else root / file
        if not file.is_file() or sha256(file.read_bytes()).hexdigest() != expected:
            blockers.append("impact_artifact_missing_or_hash_mismatch")
        else:
            try:
                frozen = json.loads(file.read_text())
                if (frozen.get("metadata", {}).get("dataCutoff") != artifact.get("dataCutoff")
                        or frozen.get("choiceUniverseVersion") != artifact.get("choiceUniverseVersion")):
                    blockers.append("impact_artifact_metadata_mismatch")
            except (ValueError, AttributeError):
                blockers.append("impact_artifact_metadata_invalid")
    cutoff = day(artifact.get("dataCutoff"))
    if not cutoff:
        blockers.append("impact_data_cutoff_missing")
    freeze = plan.get("impactFreeze") or {}
    freeze_at = instant(freeze.get("claimedFrozenAt"))
    if not freeze_at or not nonempty(freeze.get("independentReceiptReference")):
        blockers.append("impact_freeze_timestamp_or_independent_receipt_missing")
    if freeze_at and cutoff and freeze_at.astimezone(PARIS).date() < cutoff:
        blockers.append("impact_freeze_precedes_declared_data_cutoff")
    protocol = plan.get("protocolFreeze") or {}
    protocol_at = instant(protocol.get("claimedFrozenAt"))
    if not protocol_at or not nonempty(protocol.get("independentReceiptReference")):
        blockers.append("protocol_freeze_timestamp_or_independent_receipt_missing")
    protocol_path, protocol_sha = protocol.get("path"), protocol.get("sha256")
    if not isinstance(protocol_path, str) or not protocol_path or not isinstance(protocol_sha, str) or len(protocol_sha) != 64:
        blockers.append("protocol_path_or_hash_missing")
    else:
        file = Path(protocol_path)
        file = file if file.is_absolute() else root / file
        if not file.is_file() or sha256(file.read_bytes()).hexdigest() != protocol_sha:
            blockers.append("protocol_missing_or_hash_mismatch")
    manifest = plan.get("codeManifest") or {}
    manifest_path, manifest_hash = manifest.get("path"), manifest.get("sha256")
    code_at = instant(manifest.get("claimedFrozenAt"))
    if not code_at or not nonempty(manifest.get("independentReceiptReference")):
        blockers.append("code_freeze_timestamp_or_independent_receipt_missing")
    if not nonempty(manifest_path) or not isinstance(manifest_hash, str) or len(manifest_hash) != 64:
        blockers.append("code_manifest_path_or_hash_missing")
    else:
        file = Path(manifest_path)
        file = file if file.is_absolute() else root / file
        if not file.is_file() or sha256(file.read_bytes()).hexdigest() != manifest_hash:
            blockers.append("code_manifest_missing_or_hash_mismatch")
        else:
            try:
                content = json.loads(file.read_text(encoding="utf-8"))
                files = content["files"]
                if content.get("schemaVersion") != 1 or not isinstance(files, list):
                    raise ValueError
                names = set()
                for entry in files:
                    name, digest = entry["path"], entry["sha256"]
                    if not nonempty(name) or name in names or Path(name).is_absolute() or ".." in Path(name).parts:
                        raise ValueError
                    names.add(name)
                    source = root / name
                    if not isinstance(digest, str) or len(digest) != 64 or not source.is_file() or sha256(source.read_bytes()).hexdigest() != digest:
                        blockers.append("code_file_missing_or_hash_mismatch")
                if not REQUIRED_CODE_FILES.issubset(names):
                    blockers.append("required_code_files_missing_from_manifest")
            except (ValueError, KeyError, TypeError, AttributeError):
                blockers.append("code_manifest_invalid")
    baseline = plan.get("baselinePoll") or {}
    start, end = day(baseline.get("fieldStart")), day(baseline.get("fieldEnd"))
    release = instant(baseline.get("claimedReleasedAt"))
    if not start or not end or end < start or not release or not nonempty(baseline.get("sourceReference")):
        blockers.append("baseline_fieldwork_release_or_source_missing")
    if release and end and release.astimezone(PARIS).date() < end:
        blockers.append("baseline_release_precedes_fieldwork_end")
    if start and cutoff and start <= cutoff:
        blockers.append("baseline_fieldwork_not_after_impact_cutoff")
    if start and freeze_at and freeze_at.astimezone(PARIS).date() >= start:
        blockers.append("impact_freeze_not_before_baseline_fieldwork")
    if start and protocol_at and protocol_at.astimezone(PARIS).date() >= start:
        blockers.append("protocol_freeze_not_before_baseline_fieldwork")
    if start and code_at and code_at.astimezone(PARIS).date() >= start:
        blockers.append("code_freeze_not_before_baseline_fieldwork")
    prediction = plan.get("scenarioFreeze") or {}
    prediction_at = instant(prediction.get("claimedFrozenAt"))
    if not prediction_at or not nonempty(prediction.get("independentReceiptReference")):
        blockers.append("scenario_freeze_timestamp_or_independent_receipt_missing")
    scenario_path, scenario_sha = prediction.get("path"), prediction.get("sha256")
    if not isinstance(scenario_path, str) or not scenario_path or not isinstance(scenario_sha, str) or len(scenario_sha) != 64:
        blockers.append("scenario_record_path_or_hash_missing")
    else:
        file = Path(scenario_path)
        file = file if file.is_absolute() else root / file
        if not file.is_file() or sha256(file.read_bytes()).hexdigest() != scenario_sha:
            blockers.append("scenario_record_missing_or_hash_mismatch")
    if release and prediction_at and prediction_at < release:
        blockers.append("scenario_freeze_precedes_baseline_release")
    follow = plan.get("followupPoll") or {}
    follow_start = day(follow.get("fieldStart"))
    follow_end = day(follow.get("fieldEnd"))
    if not follow_start or not follow_end or (follow_start and follow_end and follow_end < follow_start) or not nonempty(follow.get("sourceReference")):
        blockers.append("followup_fieldwork_or_source_missing")
    if follow_start and prediction_at and prediction_at.astimezone(PARIS).date() >= follow_start:
        blockers.append("scenario_not_frozen_before_followup_fieldwork")
    if follow_start and end and follow_start <= end:
        blockers.append("followup_fieldwork_overlaps_baseline")
    if not baseline.get("pollster") or baseline.get("pollster") != follow.get("pollster"):
        blockers.append("pollster_missing_or_mismatch")
    if not baseline.get("pollId") or not follow.get("pollId") or baseline.get("pollId") == follow.get("pollId"):
        blockers.append("poll_ids_missing_or_identical")
    if not baseline.get("choiceUniverseVersion") or baseline.get("choiceUniverseVersion") != follow.get("choiceUniverseVersion") or baseline.get("choiceUniverseVersion") != artifact.get("choiceUniverseVersion"):
        blockers.append("choice_universe_missing_or_mismatch")
    if baseline.get("shareBasis") not in {"registered_voters", "valid_votes"} or baseline.get("shareBasis") != follow.get("shareBasis"):
        blockers.append("share_basis_missing_or_mismatch")
    return {"status": "blocked" if blockers else "inventory_checks_passed_not_evaluation_approval", "blockers": blockers,
            "limitations": ["Claimed times and receipt references require independent authenticity and content review.",
                            "This does not validate poll denominators, raw event dates, scenario replay, model quality, or evidence of predictive performance.",
                            "Submit a complete case to the existing evaluation contract; no score is produced here."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    report = inspect(json.loads(args.plan.read_text()))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["blockers"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
