import unittest
import json
from pathlib import Path
from scripts.trajectories.configured_run_2027 import prepare, coverage_status

class ConfiguredRunTests(unittest.TestCase):
    def test_canonical_aggregate_avoids_panel_only_settings(self):
        root = Path(__file__).resolve().parents[2]
        args = json.loads((root / 'configs/trajectories/2027-synthetic-v1.json').read_text())['arguments']
        self.assertNotIn('stateful-panel', args)
        self.assertNotIn('impact-gain', args)
        self.assertNotIn('persuasion-weekly-retention', args)
    def test_coverage_is_explicit_and_missing_count_is_rejected(self):
        self.assertEqual(coverage_status({'coverage': {'unavailableImpactCount': 31}})['status'], 'incomplete_impact_coverage')
        self.assertEqual(coverage_status({'coverage': {'unavailableImpactCount': 0}})['status'], 'complete_impact_coverage')
        with self.assertRaises(ValueError):
            coverage_status({'coverage': {}})
    def test_preflight_reports_missing_and_handles_flags(self):
        command, inputs, missing = prepare({'schemaVersion': 1, 'arguments': {'impact-library': '/nonexistent/impact.json', 'baseline': '/nonexistent/baseline.json', 'fixed-event-path': True, 'allow-unavailable': False}})
        self.assertEqual(missing, ['/nonexistent/impact.json', '/nonexistent/baseline.json'])
        self.assertIn('--fixed-event-path', command)
        self.assertNotIn('--allow-unavailable', command)
        self.assertFalse(inputs)

    def test_rejects_unknown_argument(self):
        with self.assertRaises(ValueError):
            prepare({'schemaVersion': 1, 'arguments': {'impact-library': 'x', 'baseline': 'y', 'output': 'bad'}})

    def test_baseline_must_be_explicit(self):
        with self.assertRaises(ValueError):
            prepare({'schemaVersion': 1, 'arguments': {'impact-library': 'x'}})
