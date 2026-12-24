import unittest
import gzip
import json
import tempfile
from pathlib import Path
from scripts.trajectories.sweep_panel_2027 import build_cases, summarize, event_path_hash


class PanelSweepTests(unittest.TestCase):
    def test_grid(self):
        cases = build_cases([1, 2], [0.3, 0.5], [0.5, 1], ['none', 'full'])
        self.assertEqual(len(cases), 16)
        self.assertEqual(cases[0], {'seed': 1, 'gain': 0.3, 'retention': 0.5, 'reach': 'none'})

    def test_invalid_grid(self):
        for args in [([1, 1], [1], [1], ['none']), ([1], [-1], [1], ['none']),
                     ([1], [1], [float('nan')], ['none'])]:
            with self.assertRaises(ValueError):
                build_cases(*args)

    def test_summary_groups_only_successful_seeds(self):
        def case(seed, value):
            return {'seed': seed, 'gain': .5, 'retention': 1, 'reach': 'half', 'returnCode': 0,
                    'finalRegisteredShares': {'a': {'p50': value}}, 'coverage': {'unavailableImpactCount': seed}}
        grouped = summarize([case(1, .2), case(2, .4), {'returnCode': 1}])
        self.assertAlmostEqual(grouped[0]['finalRegisteredShares']['a']['mean'], .3)
        self.assertEqual(grouped[0]['unavailableImpactCounts'], [1, 2])

    def test_hash_depends_on_event_path_not_outcome(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'path.json.gz'
            def write(event, outcome):
                with gzip.open(path, 'wt', encoding='utf-8') as f:
                    json.dump({'selected': {'eventPath': [event], 'result': outcome}}, f)
            write({'id': 1}, 'a')
            first = event_path_hash(path)
            write({'id': 1}, 'b')
            self.assertEqual(first, event_path_hash(path))
            write({'id': 2}, 'b')
            self.assertNotEqual(first, event_path_hash(path))
