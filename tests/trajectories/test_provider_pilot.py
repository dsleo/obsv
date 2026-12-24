import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.trajectories import provider_pilot


class FakeBridge:
    def __init__(self, *, audit_path, **_kwargs):
        self.audit_path = audit_path
        audit_path.touch(mode=0o600)
        self.last_provenance = None
    def __enter__(self): return self
    def __exit__(self, *_args): pass
    def __call__(self, _event, states):
        with self.audit_path.open('a') as file:
            file.write(json.dumps({'type': 'attempt_started'}) + '\n')
        self.last_provenance = {'model': 'snapshot', 'promptSha256': 'p', 'codeVersion': 'c',
            'diagnostics': [{'resolvedModel': 'snapshot', 'promptSha256': 'p', 'requestSha256': 'r', 'responseId': 'id'}]}
        return states


class ProviderPilotTests(unittest.TestCase):
    def test_dry_run_and_bounded_cache_workflow(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            index = root / 'index'; index.write_text('fixture')
            panel = root / 'panel.json'
            panel.write_text(json.dumps({'personaIndexSha256': sha256(index.read_bytes()).hexdigest(),
                'choices': ['a', 'b', 'abstention', 'other'],
                'states': {'p': {'a': .4, 'b': .3, 'abstention': .2, 'other': .1}}}))
            event = root / 'event.json'; event.write_text(json.dumps({'title': 'event', 'description': 'fixture event', 'occurredAt': '2027-01-01'}))
            out = root / 'out'
            argv = ['pilot', '--panel', str(panel), '--persona-index', str(index), '--event', str(event), '--output', str(out), '--personas', '1']
            with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
                provider_pilot.main()
            self.assertFalse(out.exists())
            with patch.object(sys, 'argv', [*argv, '--execute']), patch.object(provider_pilot, 'ObsvNodeBridge', FakeBridge), contextlib.redirect_stdout(io.StringIO()):
                provider_pilot.main()
            report = json.loads((out / 'pilot.json').read_text())
            self.assertEqual(report['status'], 'completed_operational_pilot')
            self.assertEqual(report['providerAttempts'], 3)
            self.assertEqual(report['cacheHitProviderAttempts'], 0)
            self.assertTrue(report['simulatedFailurePreservedState'])
            self.assertFalse(report['releaseReady'])
            self.assertEqual(out.stat().st_mode & 0o777, 0o700)
            self.assertEqual((out / 'pilot.json').stat().st_mode & 0o777, 0o600)


if __name__ == '__main__': unittest.main()
