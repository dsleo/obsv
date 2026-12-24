import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.trajectories.coupled_simulation import ensure_active_responses
from scripts.trajectories.persona_panel import PanelResponseUnavailable
from scripts.trajectories.run_2027 import provider_cache_context


class ActiveResponseAndCacheTests(unittest.TestCase):
    def test_inactive_mass_is_rejected_for_all_response_sources(self):
        ensure_active_responses({'p': {'withdrawn': 0, 'active': 1}}, {'withdrawn'})
        with self.assertRaises(PanelResponseUnavailable):
            ensure_active_responses({'p': {'withdrawn': .1, 'active': .9}}, {'withdrawn'})

    def test_cache_context_changes_with_code_and_persona_index(self):
        with tempfile.TemporaryDirectory() as directory:
            index = Path(directory) / 'index'
            index.write_text('one')
            with patch('scripts.trajectories.run_2027.subprocess.check_output', return_value=json.dumps({'codeVersion': 'v1', 'promptSha256': 'p'})):
                first = provider_cache_context(index, 'simplex-transfer', 4, 4)
                index.write_text('two')
                second = provider_cache_context(index, 'simplex-transfer', 4, 4)
            self.assertNotEqual(first['personaIndexSha256'], second['personaIndexSha256'])
            with patch('scripts.trajectories.run_2027.subprocess.check_output', return_value=json.dumps({'codeVersion': 'v2', 'promptSha256': 'p'})):
                third = provider_cache_context(index, 'simplex-transfer', 4, 4)
            self.assertNotEqual(second['codeVersion'], third['codeVersion'])

    def test_cache_context_changes_with_generated_chart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); chart = root / 'data/generated/chart.json'
            chart.parent.mkdir(parents=True); chart.write_text('one')
            index = root / 'index'; index.write_text('index')
            with patch('scripts.trajectories.run_2027.ROOT', root), patch('scripts.trajectories.run_2027.subprocess.check_output', return_value=json.dumps({'codeVersion': 'v1', 'promptSha256': 'p'})):
                first = provider_cache_context(index, 'simplex-transfer', 4, 4)
                chart.write_text('two')
                second = provider_cache_context(index, 'simplex-transfer', 4, 4)
            self.assertNotEqual(first['chartDataSha256'], second['chartDataSha256'])
