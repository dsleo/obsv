import gzip
import json
from pathlib import Path
import tempfile
import unittest

from scripts.trajectories.context_coverage_queue import build


class ContextCoverageQueueTest(unittest.TestCase):
    def test_exact_gaps_and_tampered_trace(self):
        path = Path('data/trajectories/runs/fr-2027-coverage-exploration-seeds2050-2053/path-2050.json.gz')
        result = build([path])
        self.assertGreater(result['unavailableCount'], 0)
        self.assertEqual(result['unavailableCount'], len(result['queue']))
        self.assertTrue(all(row['sourcePathSha256'] == result['paths'][0]['sha256'] for row in result['queue']))
        with self.assertRaises(ValueError):
            build([path, path])
        payload = json.loads(gzip.decompress(path.read_bytes()))
        payload['selected']['eventTrace'][0]['response']['status'] = 'selected_hierarchical_impact'
        with tempfile.TemporaryDirectory() as directory:
            tampered = Path(directory) / 'tampered.json.gz'
            tampered.write_bytes(gzip.compress(json.dumps(payload).encode()))
            with self.assertRaises(ValueError):
                build([tampered])


if __name__ == '__main__':
    unittest.main()
