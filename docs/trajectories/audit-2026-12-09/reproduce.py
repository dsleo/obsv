"""Verify post-audit repairs without rewriting canonical artifacts.

The original pre-fix evidence remains evidence.json; reproduce-before.py expects
that earlier implementation. This script checks the current run manifest and
repeats the negative probes against the repaired implementation.
"""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))


def main():
    import argparse
    from scripts.trajectories.calibrate_france_2017 import EVENTS, check_calibration
    from scripts.trajectories.event_demo import _valid_events, load_configuration, run_demo
    from scripts.trajectories.event_priors import SampledEventParameters
    from scripts.trajectories.historical_parameter_fit import build_report
    from scripts.trajectories.ontology import CampaignState, apply_event, build_event
    from scripts.trajectories.sequential_events import simulate_campaign_week
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    manifest = check_calibration()
    profile = load_configuration()
    params = SampledEventParameters(profile["campaignDependent"]["eventsPerWeek"],
                                    profile["campaignDependent"]["eventTypeProbabilities"])
    initial = CampaignState.initial({"ada": "active", "benoit": "active", "chloe": "standby"})
    failures = []
    totals = {"requested": 0, "emitted": 0, "unavailableType": 0, "exhaustedSlots": 0}
    for seed in range(200):
        state = initial
        rng = random.Random(seed)
        for week in range(20):
            try:
                outcome = simulate_campaign_week(state, params, _valid_events,
                    lambda _s, _k, choices, r: r.choice(list(choices)), rng, week_index=week)
                state = outcome.state
                for key in totals:
                    totals[key] += outcome.diagnostics()[key]
            except ValueError as exc:
                failures.append({"seed": seed, "week": week, "error": str(exc)})
                break
    assert not failures, failures
    assert totals["requested"] == totals["emitted"] + totals["unavailableType"] + totals["exhaustedSlots"]
    pairs = sorted((e.actors, e.targets) for e in _valid_events(initial, 0)
                   if str(e.event_type) == "withdrawal_with_endorsement")
    assert len(pairs) == 2
    endorsed = apply_event(initial, build_event("endorsement", actors=("ada",), targets=("benoit",),
        occurrence_id="prior", generation_key="prior", week_index=0))
    for option in _valid_events(endorsed, 1):
        apply_event(endorsed, option)
    with tempfile.TemporaryDirectory() as temp:
        events = Path(temp)
        (events / "annotations").mkdir()
        (events / "annotations/actors.json").symlink_to(EVENTS / "annotations/actors.json")
        payload = json.loads((EVENTS / "annotations/occurrences.json").read_text())
        next(r for r in payload["occurrences"] if r["occurrenceId"].endswith(":valls-primary-entry"))["review"]["status"] = "excluded"
        (events / "annotations/occurrences.json").write_text(json.dumps(payload))
        fitted = build_report(events=events, output=events / "profile.json")
        assert fitted["observation"]["campaignDependentAnnotations"] == 19
    probe = """from pathlib import Path
+original = Path.read_text
+def read(self, *args, **kwargs):
+    if self.name == 'france-2017-20-week-fitted-parameters.json':
+        raise FileNotFoundError('missing profile')
+    return original(self, *args, **kwargs)
+Path.read_text = read
+import scripts.trajectories.calibrate_france_2017
+""".replace("\n+", "\n")
    child = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, cwd=ROOT)
    assert child.returncode == 0, child.stderr
    result = {"auditDate": "2026-12-09", "status": "implementation_repairs_verified",
        "historicallyValidated": False,
        "checkedOutputCount": len(manifest["outputs"]), "inputSha256": manifest["inputs"], "codeSha256": manifest["code"],
        "campaignSamplerStressProbe": {"seeds": 200, "weeksPerPath": 20, "failedPaths": 0, "samplingTotals": totals},
        "directedWithdrawalOptions": pairs, "alreadyEndorsedOptionsAllApplicable": True,
        "excludedReviewProbe": {"campaignCountAfterExclusion": 19, "expected": 19},
        "cleanBuildImportProbe": {"exitCode": child.returncode},
        "emissionDiagnostic": json.loads((EVENTS / "benchmark/france-2017-20-week-emission-diagnostic.json").read_text()),
        "remainingEvidenceRequirements": ["independent source/occurrence coding", "complete count observation frame", "resolved interview ontology", "legal cohort exposures", "held-out campaigns"]}
    content = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(content)
    else:
        print(content, end="")


if __name__ == "__main__":
    main()
