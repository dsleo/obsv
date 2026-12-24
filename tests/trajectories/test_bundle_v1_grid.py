import gzip
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from scripts.trajectories.bundle_v1_grid import bundle, verify
from scripts.trajectories.sweep_panel_2027 import event_path_hash


class GridBundleTests(unittest.TestCase):
    def test_verifier_rejects_unsafe_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'unsafe.tar.gz'
            manifest = json.dumps({'schemaVersion': 1, 'files': {'grid/../../escape': 'x'}}).encode()
            with tarfile.open(path, 'w:gz') as archive:
                for name, payload in [('manifest.json', manifest), ('grid/../../escape', b'data')]:
                    entry = tarfile.TarInfo(name); entry.size = len(payload)
                    archive.addfile(entry, io.BytesIO(payload))
            with self.assertRaisesRegex(ValueError, 'unsafe'):
                verify(path)

    def test_completed_grid_roundtrip_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); grid = root / 'grid'; cache = root / 'cache'
            case = grid / 'case-0000'; case.mkdir(parents=True); cache.mkdir()
            path = case / 'path-2027.json.gz'
            with gzip.open(path, 'wt', encoding='utf-8') as stream:
                json.dump({'selected': {'eventPath': [{'event': 'fictional'}]}}, stream)
            (case / 'summary.json').write_text('{}')
            (case / 'provider-attempts.jsonl').write_text('')
            (cache / 'response.json').write_text('{}')
            (grid / 'sweep.json').write_text(json.dumps({'cases': [{}], 'runs': [{'seed': 2027, 'returnCode': 0, 'eventPathSha256': event_path_hash(path)}]}))
            output = root / 'bundle.tar.gz'
            bundle(grid, cache, output)
            self.assertEqual(verify(output), 5)
            original = output.read_bytes()
            with self.assertRaises(FileExistsError):
                bundle(grid, cache, output)
            self.assertEqual(output.read_bytes(), original)
            with gzip.open(path, 'wt', encoding='utf-8') as stream:
                json.dump({'selected': {'eventPath': [{'event': 'changed'}]}}, stream)
            with self.assertRaises(ValueError):
                bundle(grid, cache, root / 'invalid.tar.gz')
