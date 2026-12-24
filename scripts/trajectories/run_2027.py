"""Generate reproducible conditional 2027 paths with paired zero comparators."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import statistics
import subprocess
from contextlib import nullcontext
from datetime import date
from zoneinfo import ZoneInfo

from scripts.trajectories.release_gate import current_release_gate
from scripts.trajectories.coupled_demo import run_coupled_demo
from scripts.trajectories.obsv_runtime import DEFAULT_PRECOMPUTE, load_precompute_artifact, _parse_timestamp
from scripts.trajectories.policy_2027 import POLICY_VERSION, START_DATE, FIRST_ROUND_DATE, WEEKS
from scripts.trajectories.persona_panel import (
    ExposurePlan, ObsvNodeBridge, PanelResponseUnavailable, load_panel_artifact,
)

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
IMPACT_AUDIT = ROOT / "data/trajectories/impact-library/impact-audit-2027-v1.json"
LEGACY_BATCH = ROOT / "data/trajectories/impact-library/paired-opinion-batch-v1.json"
MATCHED_AUDIT = ROOT / "data/trajectories/impact-library/impact-audit-matched-v2.json"
MATCHED_BATCH = ROOT / "data/trajectories/impact-library/paired-opinion-batch-matched-v2.json"


SIMPLEX_BRIDGE_COMMAND = ["node", "--env-file-if-exists=.env", "--env-file-if-exists=.env.local", "--import", "tsx",
                          str(ROOT / "scripts/trajectories/obsv-panel-bridge.ts"), "--diagnostic-simplex"]

def provider_cache_context(persona_index, response_format, batch, concurrency):
    command = ["node", "--env-file-if-exists=.env", "--env-file-if-exists=.env.local", "--import", "tsx", str(ROOT / "scripts/trajectories/obsv-panel-bridge.ts"), "--describe-code"]
    code = json.loads(subprocess.check_output(command, cwd=ROOT, text=True))
    def filehash(path): return sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    keys = ('OPENAI_MODEL', 'ANALYZE_BASELINE', 'ANALYZE_PERSONA', 'OBSV_DROP_PANEL_ZERO_CHOICES', 'RADAR_PROMPT_VARIANT', 'RADAR_PERSONA_INDEX', 'OBSV_ROSTER_JSON', 'OBSV_LOCAL_CONTEXT_ELECTIONS')
    return {'codeVersion': code['codeVersion'], 'promptSha256': code['promptSha256'],
            'personaIndexSha256': filehash(persona_index), 'responseFormat': response_format,
            'chartDataSha256': filehash(ROOT / 'data/generated/chart.json'),
            'rosterSha256': filehash(Path(os.environ['OBSV_ROSTER_JSON'])) if os.environ.get('OBSV_ROSTER_JSON') else None,
            'batch': batch, 'concurrency': concurrency, 'environment': {k: os.environ.get(k) for k in keys},
            'envFileSha256': {name: filehash(ROOT / name) for name in ('.env', '.env.local')}}


def bridge_source_fingerprint():
    # Match the bridge's codeFingerprint() without importing its Node modules,
    # generated chart data, provider credentials or the 1.8 GB persona index.
    roots = ['pipeline/radar', 'src/lib/radar', 'src/data/chartData.ts',
             'scripts/trajectories/obsv-panel-bridge.ts', 'package-lock.json', 'tsconfig.json']
    paths = []
    for root in roots:
        value = ROOT / root
        paths.extend(p for p in value.rglob('*') if p.is_file()) if value.is_dir() else paths.append(value)
    entries = [{'path': p.relative_to(ROOT).as_posix(), 'sha256': sha256(p.read_bytes()).hexdigest()}
               for p in sorted(paths, key=lambda p: p.relative_to(ROOT).as_posix())]
    return sha256(json.dumps(entries, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def portable_cache_context(path, response_format, batch, concurrency):
    """Use recorded, nonsecret cache identity offline without the provider index or credentials."""
    context = json.loads(path.read_text(encoding='utf-8'))
    keys = {'codeVersion', 'promptSha256', 'personaIndexSha256', 'responseFormat', 'rosterSha256', 'batch', 'concurrency', 'environment', 'envFileSha256'}
    if not isinstance(context, dict) or set(context) not in (keys, keys | {'chartDataSha256'}):
        raise ValueError('invalid portable cache context')
    if context['codeVersion'] != bridge_source_fingerprint() or not isinstance(context['promptSha256'], str) or len(context['promptSha256']) != 64:
        raise ValueError('portable cache context does not match local bridge and prompt source')
    if (context['responseFormat'], context['batch'], context['concurrency']) != (response_format, batch, concurrency):
        raise ValueError('portable cache context does not match response format or batching')
    if not isinstance(context['personaIndexSha256'], str) or len(context['personaIndexSha256']) != 64:
        raise ValueError('portable cache context lacks a persona index digest')
    return context

def quantile(values, probability):
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def coverage_by_event_type(traces, groups=None):
    """Describe context coverage without treating unavailable impacts as zero."""
    groups = {} if groups is None else groups
    for event in traces:
        kind = event["eventType"]
        group = groups.setdefault(kind, {"eventCount": 0, "statuses": Counter(), "intensities": Counter(), "statusesByIntensity": {}})
        group["eventCount"] += 1
        status = event["response"]["status"]
        intensity = event.get("impactIntensity") or "unspecified"
        group["statuses"][status] += 1
        group["intensities"][intensity] += 1
        group["statusesByIntensity"].setdefault(intensity, Counter())[status] += 1
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", type=int, default=20)
    parser.add_argument("--seed", type=int, default=2027)
    parser.add_argument("--parameter-mode", choices=("point", "posterior"), default="posterior")
    parser.add_argument("--output", type=Path, required=True, help="new directory for compressed path records")
    parser.add_argument("--impact-library", type=Path, required=True, help="explicit frozen impact artifact")
    parser.add_argument("--baseline", type=Path, default=BASELINE, help="versioned registered-voter baseline (default: frozen 2026-12-15 example)")
    parser.add_argument("--start-date", type=date.fromisoformat, default=date.fromisoformat(START_DATE), help="scenario start on a Monday in the policy calendar")
    parser.add_argument("--impact-audit", type=Path, help="audit for the selected artifact; matched audits also require --impact-batch")
    parser.add_argument("--impact-batch", type=Path, help="frozen paired batch for verifying a matched audit")
    parser.add_argument("--allow-unavailable", action="store_true", help="write incomplete-coverage diagnostic paths; never interpret unavailable impacts as evidence of zero")
    parser.add_argument("--stateful-panel", action="store_true", help="run the persistent persona-panel mechanism instead of aggregate-delta opinion updates")
    parser.add_argument("--panel", type=Path, help="frozen persona-panel artifact bound to the baseline")
    parser.add_argument("--exposure-plan", type=Path, help="reviewed exposure plan or explicit reach-sensitivity scenario plan")
    parser.add_argument("--exposure-scenario", help="scenario-assumption reach case, for example none, half, or full")
    parser.add_argument("--online-obsv", action="store_true", help="call the local TypeScript OBSV provider for exposed personas without exact precomputed matches")
    parser.add_argument("--obsv-cache-only", action="store_true", help="replay cached provider responses only; never call the provider")
    parser.add_argument("--obsv-cache-context", type=Path, help="recorded nonsecret cache identity for portable cache-only replay")
    parser.add_argument("--persona-index", type=Path, default=ROOT / "data/radar/complete-communes-calibrated-v5.jsonl", help="persona index used by online OBSV; must match the panel")
    parser.add_argument("--obsv-response-format", choices=("vector", "simplex-transfer"), default="vector",
                        help="simplex-transfer: experimental one-transfer responses, valid by construction; "
                             "vector: original full-vector prompt (returned identity in the 2026-12-17 studies)")
    parser.add_argument("--obsv-cache-dir", type=Path, help="reuse provider responses for byte-identical event and persona states")
    parser.add_argument("--fixed-event-path", action="store_true",
                        help="weight actor selection by baseline shares, so every reach case and the zero comparator share one event path")
    parser.add_argument("--impact-gain", type=float, default=0.5,
                        help="scales the panel update size; 0.5 is the 2022 backtest fit (held-out median 0.53)")
    parser.add_argument("--persuasion-weekly-retention", type=float, default=1.0,
                        help="share of each persona's simulated persuasion kept from one week to the next (1 = effects never fade)")
    parser.add_argument("--obsv-batch", type=int, default=4)
    parser.add_argument("--obsv-concurrency", type=int, default=4)
    parser.add_argument("--obsv-max-attempts", type=int, default=1000, help="hard process-wide provider HTTP attempt limit, including retries")
    parser.add_argument("--obsv-deadline-seconds", type=float, default=300, help="end-to-end provider bridge session deadline")
    args = parser.parse_args()
    if args.paths < 1:
        parser.error("--paths must be positive")
    if args.obsv_batch < 1 or args.obsv_concurrency < 1 or args.obsv_max_attempts < 1 or not 0 < args.obsv_deadline_seconds < float("inf"):
        parser.error("OBSV batch, concurrency, attempt budget and finite deadline must be positive")
    if args.stateful_panel and (not args.panel or not args.exposure_plan):
        parser.error("--stateful-panel requires both --panel and --exposure-plan")
    if not args.stateful_panel and (args.panel or args.exposure_plan):
        parser.error("--panel and --exposure-plan require --stateful-panel")
    if args.online_obsv and not args.stateful_panel:
        parser.error("--online-obsv requires --stateful-panel")
    if args.obsv_cache_only and (not args.stateful_panel or not args.obsv_cache_dir or args.online_obsv):
        parser.error("--obsv-cache-only requires a stateful panel and cache directory, and cannot be combined with --online-obsv")
    if args.obsv_cache_context and not args.obsv_cache_only:
        parser.error("--obsv-cache-context is only allowed with --obsv-cache-only")
    if args.exposure_scenario and not args.stateful_panel:
        parser.error("--exposure-scenario requires --stateful-panel")
    original_start, first_round = date.fromisoformat(START_DATE), date.fromisoformat(FIRST_ROUND_DATE)
    elapsed = (args.start_date - original_start).days
    if elapsed < 0 or elapsed % 7 or args.start_date > first_round:
        parser.error("start-date must be an aligned Monday within the policy calendar")
    week_offset = elapsed // 7
    horizon_weeks = ((first_round - args.start_date).days // 7) + 1
    if not args.impact_library.is_file():
        parser.error("generate the paired impact precompute before running 2027 paths")
    artifact = load_precompute_artifact(args.impact_library)
    if not artifact["coverage"]["runtimeReady"] and not args.allow_unavailable:
        parser.error("the impact precompute has missing runtime cells; use --allow-unavailable only for incomplete diagnostics")
    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    if date.fromisoformat(baseline["metadata"]["asOf"]) > args.start_date:
        parser.error("baseline asOf is after the scenario start")
    for key in ("sourceDates", "fieldDates"):
        values = baseline["metadata"].get(key, [])
        if not isinstance(values, list) or any(date.fromisoformat(value) > args.start_date for value in values):
            parser.error(f"baseline {key} must not fall after the scenario start")
    if date.fromisoformat(str(artifact["metadata"]["dataCutoff"])[:10]) > args.start_date:
        parser.error("impact data cutoff is after the scenario start")
    for cell in artifact.get("cases", []):
        binding = cell.get("contextBinding")
        if binding and _parse_timestamp(binding["reviewedAt"], "impact review").astimezone(ZoneInfo("Europe/Paris")).date() > args.start_date:
            parser.error("impact context review is after the scenario start")
    if artifact["choiceUniverseVersion"] != baseline["choiceUniverseVersion"]:
        parser.error("baseline and impact library choice universes differ")
    panel = None
    exposure_plan = None
    panel_sha256 = None
    if args.stateful_panel:
        try:
            panel, panel_sha256 = load_panel_artifact(
                args.panel, baseline["shares"], baseline["choiceUniverseVersion"],
                sha256(args.baseline.read_bytes()).hexdigest(),
            )
            exposure_value = json.loads(args.exposure_plan.read_text(encoding="utf-8"))
            exposure_plan = ExposurePlan(
                exposure_value, panel, panel_sha256, start_date=args.start_date,
                choice_universe_version=baseline["choiceUniverseVersion"],
                scenario_name=args.exposure_scenario,
            )
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
            parser.error(f"stateful panel preflight failed: {error}")
    quality = impact_quality(args.impact_library, audit_path=args.impact_audit, batch_path=args.impact_batch)
    if quality.get("status") != "exploratory_only":
        parser.error(f"a verified matching impact audit is required: {quality.get('status')}")
    args.output.mkdir(parents=True, exist_ok=False)
    marker = args.output / "INCOMPLETE.json"
    marker.write_text(json.dumps({"status": "incomplete_run_do_not_interpret"}) + "\n")
    finals, differences, coverage = [], [], Counter()
    impact_groups = {}
    files = []
    if args.obsv_response_format == "simplex-transfer":
        os.environ["OBSV_DROP_PANEL_ZERO_CHOICES"] = "0"  # active roster is passed explicitly
    cache_context = (portable_cache_context(args.obsv_cache_context, args.obsv_response_format, args.obsv_batch, args.obsv_concurrency)
                     if args.obsv_cache_context else provider_cache_context(args.persona_index, args.obsv_response_format, args.obsv_batch, args.obsv_concurrency)
                     if (args.online_obsv or args.obsv_cache_only) and args.obsv_cache_dir else None)
    provider_context = (ObsvNodeBridge(persona_index=args.persona_index, batch=args.obsv_batch,
                                       concurrency=args.obsv_concurrency,
                                       command=SIMPLEX_BRIDGE_COMMAND if args.obsv_response_format == "simplex-transfer" else None,
                                       max_provider_attempts=args.obsv_max_attempts,
                                       deadline_seconds=args.obsv_deadline_seconds,
                                       audit_path=args.output / "provider-attempts.jsonl")
                        if args.online_obsv else nullcontext(None))
    with provider_context as bridge:
        def panel_response(item, states):
            if bridge is None and not args.obsv_cache_only:
                raise PanelResponseUnavailable("online OBSV is disabled and no exact paired precompute matched")
            event = exposure_plan.obsv_event(item, start_date=args.start_date)
            inactive = sorted(set(baseline["shares"]) - set(item.active_after) - {"abstention", "other"})
            if inactive and args.obsv_response_format != "simplex-transfer":
                raise PanelResponseUnavailable("withdrawn roster requires simplex-transfer response format")
            if args.obsv_response_format == "simplex-transfer":
                event["inactiveChoices"] = inactive
            # Exact-input disk cache: an interrupted run can be repeated without paying for the same calls again.
            cached = None
            if args.obsv_cache_dir:
                key = sha256(json.dumps([cache_context, event, states], sort_keys=True).encode()).hexdigest()
                cached = args.obsv_cache_dir / f"{key}.json"
                if cached.exists():
                    saved = json.loads(cached.read_text())
                    if saved.get("responseSha256") != sha256(json.dumps(saved.get("response"), sort_keys=True, allow_nan=False).encode()).hexdigest():
                        raise PanelResponseUnavailable("corrupt provider response cache entry")
                    panel_response.last_provenance = saved["provenance"]
                    return saved["response"]
            if bridge is None:
                raise PanelResponseUnavailable("provider response cache miss; cache-only mode cannot call provider")
            response = bridge(event, states)
            panel_response.last_provenance = bridge.last_provenance
            if cached:
                args.obsv_cache_dir.mkdir(parents=True, exist_ok=True)
                import tempfile
                payload = json.dumps({"response": response, "responseSha256": sha256(json.dumps(response, sort_keys=True, allow_nan=False).encode()).hexdigest(), "provenance": bridge.last_provenance})
                with tempfile.NamedTemporaryFile(mode="w", dir=cached.parent, delete=False) as temp:
                    temp.write(payload)
                    name = temp.name
                os.replace(name, cached)
            return response

        for index in range(args.paths):
            seed = args.seed + index
            pair = run_coupled_demo(seed=seed, weeks=horizon_weeks, parameter_mode=args.parameter_mode,
                                    compare_zero=True, baseline_path=args.baseline, policy_2027=True, fixed_selection_shares=args.fixed_event_path, persuasion_retention=args.persuasion_weekly_retention, impact_gain=args.impact_gain,
                                    impact_library_path=args.impact_library, calendar_start=args.start_date.isoformat(),
                                    calendar_week_offset=week_offset, persona_panel=panel,
                                    panel_exposure_policy=exposure_plan.exposure_for if exposure_plan else None,
                                    panel_response=panel_response if panel is not None else None)
            selected, zero = pair["selected"], pair["zeroPersuasion"]
            counts = selected["impactCoverage"]
            if counts["unavailableImpactCount"] and not args.allow_unavailable:
                raise RuntimeError(f"path {seed} has {counts['unavailableImpactCount']} unavailable impacts")
            coverage.update({key: value for key, value in counts.items() if isinstance(value, int)})
            coverage_by_event_type(selected["eventTrace"], impact_groups)
            end, counterfactual = selected["weekly"][-1]["sharesAfter"], zero["weekly"][-1]["sharesAfter"]
            finals.append(end)
            differences.append({choice: end[choice] - counterfactual[choice] for choice in end})
            filename = f"path-{seed}.json.gz"
            with gzip.open(args.output / filename, "wt", encoding="utf-8") as handle:
                json.dump(pair, handle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            files.append({"file": filename, "seed": seed, "recordHash": pair["recordHash"],
                          "samePathAsZero": pair["pathComparison"]["samePath"]})
            print(f"Generated {index + 1}/{args.paths}", flush=True)

    def summaries(rows):
        return {choice: {"mean": statistics.fmean(row[choice] for row in rows),
                         "p05": quantile([row[choice] for row in rows], .05),
                         "p50": quantile([row[choice] for row in rows], .5),
                         "p95": quantile([row[choice] for row in rows], .95)}
                for choice in rows[0]}

    summary = {
        "schemaVersion": 1, "policyVersion": POLICY_VERSION,
        "status": "incomplete_impact_coverage_diagnostic" if coverage["unavailableImpactCount"] else "exploratory_scenario",
        "releaseReady": False, "releaseGate": current_release_gate(), "analyticalReadiness": "not_established",
        "label": "Conditional scenario simulation, not an election forecast",
        "start": args.start_date.isoformat(), "firstRoundScenarioDate": FIRST_ROUND_DATE, "weeks": horizon_weeks,
        "policyWeekOffset": week_offset,
        "parameterMode": args.parameter_mode, "pathCount": args.paths,
        "baselineSha256": sha256(args.baseline.read_bytes()).hexdigest(),
        "impactLibrarySha256": sha256(args.impact_library.read_bytes()).hexdigest(),
        "impactResponseAdjustment": artifact.get("responseAdjustment", "none"),
        "impactInventoryReady": artifact["coverage"]["runtimeReady"],
        "impactInventoryMissingCellCount": len(artifact["coverage"].get("missingOntologyIntensityCells", [])),
        "opinionStateMode": "stateful_persona_panel" if args.stateful_panel else "aggregate_precomputed_delta",
        "personaPanelSha256": panel_sha256,
        "exposurePlanSha256": exposure_plan.sha256 if exposure_plan else None,
        "exposurePlanStatus": exposure_plan.status if exposure_plan else None,
        "exposureScenario": exposure_plan.scenario_name if exposure_plan else None,
        "exposureAssumedReachRate": exposure_plan.scenario_rate if exposure_plan else None,
        "exposureSamplingUnit": "event_occurrence" if exposure_plan and exposure_plan.status == "scenario_assumption" else None,
        "exposureInterpretation": (
            "The none/half/full reach rate is fixed for each path; an independently reproducible weighted subset is selected per event occurrence. Reach is unmeasured."
            if exposure_plan and exposure_plan.status == "scenario_assumption" else None
        ),
        "panelWeighting": panel.weight_basis if panel is not None else None,
        "fixedEventPath": args.fixed_event_path, "persuasionWeeklyRetention": args.persuasion_weekly_retention, "impactGain": args.impact_gain,
        "onlineObsvEnabled": args.online_obsv,
        "obsvCacheOnly": args.obsv_cache_only,
        "obsvCacheContextSha256": sha256(args.obsv_cache_context.read_bytes()).hexdigest() if args.obsv_cache_context else None,
        "obsvResponseFormat": args.obsv_response_format if (args.online_obsv or args.obsv_cache_only) else None,
        "providerAttemptBudget": args.obsv_max_attempts if args.online_obsv else None,
        "providerDeadlineSeconds": args.obsv_deadline_seconds if args.online_obsv else None,
        "providerAttemptAudit": "provider-attempts.jsonl" if args.online_obsv else None,
        "coverage": dict(coverage), "impactCoverageByEventType": dict(sorted(impact_groups.items())),
        "finalRegisteredShares": summaries(finals),
        "differenceFromZeroPath": summaries(differences), "paths": files,
        "impactQuality": quality,
        "limitations": [
            "Event rates are provisional 2017 annotation proxies and scenario assumptions.",
            "Anonymous synthetic impacts do not identify effects for particular candidates.",
            "Paired paths can diverge when opinion changes affect actor selection.",
            "Percentiles describe simulated path variation under these assumptions.",
            "Withdrawals follow a per-candidate hazard assumption table and use the proportional structural transfer.",
            "Impacts incompatible with the active roster are unavailable; infeasible effects are rejected.",
            "Unavailable impacts do not imply zero effects; paths with unavailable impacts are incomplete diagnostics.",
            "Registered voter turnout conversion is a scenario assumption.",
            "Rolling starts reset legal threads and use baseline roster statuses; earlier campaign state is not reconstructed.",
        ],
    }
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                                              encoding="utf-8")
    marker.unlink()
    print(f"Summary: {args.output / 'summary.json'}")


def impact_quality(library_path: Path = DEFAULT_PRECOMPUTE, *, audit_path: Path | None = None, batch_path: Path | None = None):
    artifact = json.loads(library_path.read_text(encoding="utf-8"))
    artifact_hash = artifact.get("hashes", {}).get("pairedBatchSha256")
    if audit_path is None:
        for candidate in (IMPACT_AUDIT, MATCHED_AUDIT):
            if candidate.exists():
                candidate_data = json.loads(candidate.read_text(encoding="utf-8"))
                if candidate_data.get("batchCanonicalSha256") == artifact_hash:
                    audit_path, batch_path = candidate, LEGACY_BATCH
                    break
                if candidate == MATCHED_AUDIT and MATCHED_BATCH.exists():
                    raw = MATCHED_BATCH.read_bytes()
                    canonical = json.dumps(json.loads(raw), sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
                    if sha256(canonical).hexdigest() == artifact_hash and candidate_data.get("current", {}).get("sha256") == sha256(raw).hexdigest():
                        audit_path, batch_path = candidate, MATCHED_BATCH
                        break
    if audit_path is None or not audit_path.exists():
        return {"status": "not_audited"}
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    if "current" in audit:
        if batch_path is None or not batch_path.is_file():
            return {"status": "audit_requires_frozen_batch"}
        raw = batch_path.read_bytes()
        canonical = json.dumps(json.loads(raw), sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
        if audit["current"].get("sha256") != sha256(raw).hexdigest() or sha256(canonical).hexdigest() != artifact_hash:
            return {"status": "audit_does_not_match_library"}
        from scripts.trajectories.audit_matched_responses import read_audit, TOL, MATERIAL_TV
        if audit.get("toleranceTV") != TOL or audit.get("materialTVThreshold") != MATERIAL_TV or audit["current"] != read_audit(batch_path):
            return {"status": "audit_content_does_not_match_batch"}
        return {"status": "exploratory_only", "auditSha256": sha256(audit_path.read_bytes()).hexdigest(),
                "auditScope": "raw_paired_batch_before_any_monotonic_adjustment",
                "artifactAdjustment": artifact.get("responseAdjustment", "none"),
                "counts": audit["current"].get("byScope", {}).get("global"),
                "warning": "Audit counts describe the raw batch, not any adjusted artifact; synthetic responses remain unvalidated and require reviewed actor/target bindings."}
    if audit.get("batchCanonicalSha256") != artifact_hash:
        return {"status": "audit_does_not_match_library"}
    if batch_path is None or not batch_path.is_file():
        return {"status": "audit_requires_frozen_batch"}
    from scripts.trajectories.audit_2027_impacts import audit_batch
    if audit != audit_batch(json.loads(batch_path.read_text(encoding="utf-8"))):
        return {"status": "audit_content_does_not_match_batch"}
    return {"status": "exploratory_only", "auditSha256": sha256(audit_path.read_bytes()).hexdigest(),
            "counts": audit["counts"],
            "warning": "Most modeled cells equal control. Anonymous responses do not identify effects for event actors."}


if __name__ == "__main__":
    main()
