from datetime import date
import json
from pathlib import Path
from contextlib import redirect_stderr
import io
import tempfile
import gzip
import unittest
from unittest.mock import patch

from scripts.trajectories.campaign_preflight_2027 import inspect
from scripts.trajectories.run_2027 import BASELINE
from scripts.trajectories import run_2027

ROOT = Path(__file__).resolve().parents[2]
LIBRARY = ROOT / "data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json"
DIAGNOSTIC = ROOT / "data/trajectories/runs/fr-2027-incomplete-diagnostic-2026-12-16/summary.json"


# The saved diagnostics below were generated under v4; these tests exercise the checks, not the version.
FIXTURE_POLICY = patch("scripts.trajectories.campaign_preflight_2027.POLICY_VERSION", "fr-2027-conditional-v4")


class CampaignPreflightTests(unittest.TestCase):
    def test_portable_cache_context_rejects_code_and_batch_mismatches(self):
        value = {'codeVersion': 'code', 'promptSha256': 'b' * 64, 'personaIndexSha256': 'a' * 64,
                 'responseFormat': 'simplex-transfer', 'rosterSha256': None, 'batch': 4, 'concurrency': 4,
                 'environment': {}, 'envFileSha256': {}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'context.json'; path.write_text(json.dumps(value))
            with patch('scripts.trajectories.run_2027.bridge_source_fingerprint', return_value='code'):
                self.assertEqual(run_2027.portable_cache_context(path, 'simplex-transfer', 4, 4), value)
                with self.assertRaisesRegex(ValueError, 'batching'):
                    run_2027.portable_cache_context(path, 'simplex-transfer', 2, 4)
            with patch('scripts.trajectories.run_2027.bridge_source_fingerprint', return_value='changed'):
                with self.assertRaisesRegex(ValueError, 'bridge and prompt source'):
                    run_2027.portable_cache_context(path, 'simplex-transfer', 4, 4)

    def test_cache_only_rejects_missing_cache_or_online_mode(self):
        cases = [
            ['--obsv-cache-only'],
            ['--stateful-panel', '--panel', 'panel.json', '--exposure-plan', 'exposure.json', '--obsv-cache-only', '--obsv-cache-dir', 'cache', '--online-obsv'],
        ]
        for extra in cases:
            with self.subTest(extra=extra), patch('sys.argv', ['run_2027', '--impact-library', 'impact.json', '--output', 'unused', *extra]), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    run_2027.main()
                self.assertEqual(error.exception.code, 2)

    @FIXTURE_POLICY
    def test_preflight_rejects_tampered_path_trace(self):
        summary = json.loads(DIAGNOSTIC.read_text())
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            path = target / summary['paths'][0]['file']
            source = DIAGNOSTIC.parent / path.name
            with gzip.open(source, 'rt') as handle:
                pair = json.load(handle)
            pair['selected']['eventTrace'][0]['response']['status'] = 'impact_unavailable'
            with gzip.open(path, 'wt') as handle:
                json.dump(pair, handle)
            summary_path = target / 'summary.json'
            summary_path.write_text(json.dumps(summary))
            result = inspect(BASELINE, LIBRARY, as_of=date(2026, 12, 16), diagnostic_path=summary_path)
        self.assertIn('diagnostic_path_verification_failed', result['blockers'])
        self.assertFalse(result['diagnostic']['pathCoverageVerified'])

    @FIXTURE_POLICY
    def test_incomplete_coverage_is_visible_and_not_release_ready(self):
        result = inspect(BASELINE, LIBRARY, as_of=date(2026, 12, 16), diagnostic_path=DIAGNOSTIC)
        self.assertIn("diagnostic_contains_unavailable_impacts", result["warnings"])
        self.assertFalse(result["releaseReady"])
        self.assertEqual(result["diagnostic"]["coverage"]["selectedNonzeroIntensityImpactCount"], 0)

    @FIXTURE_POLICY
    def test_context_library_supports_an_explicit_matching_audit(self):
        library = ROOT / "data/trajectories/impact-library/precomputed-context-debate-2042-v3.json"
        audit = ROOT / "data/trajectories/impact-library/impact-audit-context-debate-2042-v3.json"
        batch = ROOT / "data/trajectories/impact-library/paired-context-debate-2042-v3.json"
        diagnostic = ROOT / "data/trajectories/runs/fr-2027-context-pilot-applied-2026-12-16-v4/summary.json"
        result = inspect(BASELINE, library, as_of=date(2026, 12, 16), diagnostic_path=diagnostic,
                         impact_audit=audit, impact_batch=batch)
        self.assertEqual(result["blockers"], [])
        self.assertIn("diagnostic_contains_unavailable_impacts", result["warnings"])
        self.assertEqual(result["diagnostic"]["coverage"]["selectedNonzeroIntensityImpactCount"], 1)

    def test_stale_baseline_and_wrong_diagnostic_are_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            diagnostic = json.loads(DIAGNOSTIC.read_text())
            diagnostic["impactLibrarySha256"] = "wrong"
            path.write_text(json.dumps(diagnostic))
            result = inspect(BASELINE, LIBRARY, as_of=date(2027, 3, 1), diagnostic_path=path)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("diagnostic_inputs_or_policy_mismatch", result["blockers"])
        self.assertIn("baseline_fieldwork_older_than_configured_limit", result["warnings"])
        self.assertIn("scenario_start_is_in_the_past", result["warnings"])

    def test_rolling_start_is_explicit_and_warns_about_missing_history(self):
        result = inspect(BASELINE, LIBRARY, as_of=date(2027, 1, 4), start_date=date(2027, 1, 4))
        self.assertEqual(result["scenarioCalendar"]["start"], "2027-01-04")
        self.assertIn("rolling_start_does_not_restore_prior_legal_threads", result["warnings"])

    def test_runner_rejects_baseline_from_after_policy_start(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "baseline.json"
            baseline = json.loads(BASELINE.read_text())
            baseline["metadata"]["asOf"] = "2027-01-01"
            path.write_text(json.dumps(baseline))
            output = Path(directory) / "out"
            args = ["run_2027", "--baseline", str(path), "--impact-library", str(LIBRARY), "--output", str(output)]
            with patch("sys.argv", args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                run_2027.main()
            self.assertEqual(caught.exception.code, 2)
            self.assertFalse(output.exists())

    def test_runner_rejects_impact_inputs_from_after_policy_start(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out"
            baseline = json.loads(BASELINE.read_text())
            artifact = {"coverage": {"runtimeReady": True}, "metadata": {"dataCutoff": "2027-01-01"},
                        "choiceUniverseVersion": baseline["choiceUniverseVersion"]}
            args = ["run_2027", "--impact-library", str(LIBRARY), "--output", str(output)]
            with patch("sys.argv", args), patch.object(run_2027, "load_precompute_artifact", return_value=artifact), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                run_2027.main()
            self.assertEqual(caught.exception.code, 2)
            self.assertFalse(output.exists())

    def test_runner_rejects_future_source_and_field_dates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "baseline.json"
            baseline = json.loads(BASELINE.read_text())
            baseline["metadata"]["sourceDates"] = ["2027-01-05"]
            path.write_text(json.dumps(baseline))
            artifact = {"coverage": {"runtimeReady": True}, "metadata": {"dataCutoff": "2026-12-15"},
                        "choiceUniverseVersion": baseline["choiceUniverseVersion"]}
            output = Path(directory) / "out"
            args = ["run_2027", "--baseline", str(path), "--impact-library", str(LIBRARY), "--output", str(output)]
            with patch("sys.argv", args), patch.object(run_2027, "load_precompute_artifact", return_value=artifact), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                run_2027.main()
            self.assertEqual(caught.exception.code, 2)
            self.assertFalse(output.exists())

    def test_runner_rejects_context_review_after_start_in_paris_time(self):
        with tempfile.TemporaryDirectory() as directory:
            baseline = json.loads(BASELINE.read_text())
            artifact = {"coverage": {"runtimeReady": True}, "metadata": {"dataCutoff": "2026-12-15"},
                        "choiceUniverseVersion": baseline["choiceUniverseVersion"],
                        "cases": [{"contextBinding": {"reviewedAt": "2026-12-21T23:30:00Z"}}]}
            output = Path(directory) / "out"
            args = ["run_2027", "--impact-library", str(LIBRARY), "--output", str(output)]
            with patch("sys.argv", args), patch.object(run_2027, "load_precompute_artifact", return_value=artifact), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                run_2027.main()
            self.assertEqual(caught.exception.code, 2)
            self.assertFalse(output.exists())

    def test_runner_passes_rolling_calendar_and_shortened_horizon(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "baseline.json"
            baseline = json.loads(BASELINE.read_text())
            baseline["metadata"]["asOf"] = "2027-01-04"
            path.write_text(json.dumps(baseline))
            artifact = {"coverage": {"runtimeReady": True}, "metadata": {"dataCutoff": "2026-12-15"},
                        "choiceUniverseVersion": baseline["choiceUniverseVersion"]}
            totals = {"eventCount": 0, "selectedImpactCount": 0, "unavailableImpactCount": 0}
            selected = {"impactCoverage": totals, "weekly": [{"sharesAfter": {"x": 1}}], "eventTrace": []}
            pair = {"selected": selected, "zeroPersuasion": selected, "recordHash": "fixture", "pathComparison": {"samePath": True}}
            output = Path(directory) / "out"
            args = ["run_2027", "--paths", "1", "--start-date", "2027-01-04", "--baseline", str(path),
                    "--impact-library", str(LIBRARY), "--output", str(output)]
            with patch("sys.argv", args), patch.object(run_2027, "load_precompute_artifact", return_value=artifact), \
                 patch.object(run_2027, "impact_quality", return_value={"status": "exploratory_only"}), \
                 patch.object(run_2027, "run_coupled_demo", return_value=pair) as runner:
                run_2027.main()
            self.assertEqual(runner.call_args.kwargs["calendar_week_offset"], 2)
            self.assertEqual(runner.call_args.kwargs["weeks"], 15)
            summary = json.loads((output / "summary.json").read_text())
            self.assertEqual(summary["start"], "2027-01-04")
            self.assertEqual(summary["policyWeekOffset"], 2)

    def test_partial_impact_inventory_requires_explicit_diagnostic_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            baseline = json.loads(BASELINE.read_text())
            artifact = {"coverage": {"runtimeReady": False}, "metadata": {"dataCutoff": "2026-12-15"},
                        "choiceUniverseVersion": baseline["choiceUniverseVersion"]}
            output = Path(directory) / "out"
            args = ["run_2027", "--paths", "1", "--impact-library", str(LIBRARY), "--output", str(output)]
            with patch("sys.argv", args), patch.object(run_2027, "load_precompute_artifact", return_value=artifact), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                run_2027.main()
            self.assertFalse(output.exists())
            totals = {"eventCount": 1, "selectedImpactCount": 0, "unavailableImpactCount": 1}
            selected = {"impactCoverage": totals, "weekly": [{"sharesAfter": {"x": 1}}], "eventTrace": []}
            pair = {"selected": selected, "zeroPersuasion": selected, "recordHash": "fixture", "pathComparison": {"samePath": True}}
            with patch("sys.argv", args + ["--allow-unavailable"]), patch.object(run_2027, "load_precompute_artifact", return_value=artifact), \
                 patch.object(run_2027, "impact_quality", return_value={"status": "exploratory_only"}), \
                 patch.object(run_2027, "run_coupled_demo", return_value=pair):
                run_2027.main()
            summary = json.loads((output / "summary.json").read_text())
            self.assertEqual(summary["status"], "incomplete_impact_coverage_diagnostic")
            self.assertFalse(summary["releaseReady"])


if __name__ == "__main__":
    unittest.main()
