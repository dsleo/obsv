import hashlib
from pathlib import Path
import tempfile
import unittest
from scripts.trajectories.bootstrap_canonical_2027 import REL, bootstrap


class BootstrapTests(unittest.TestCase):
    def test_import_idempotent_and_reject_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, dest = Path(tmp) / 'source', Path(tmp) / 'dest'
            (source / REL).mkdir(parents=True)
            (source / REL / 'x').write_bytes(b'correct')
            files = {'x': hashlib.sha256(b'correct').hexdigest()}
            bootstrap(source, dest, files)
            bootstrap(source, dest, files)
            self.assertEqual((dest / REL / 'x').read_bytes(), b'correct')
            (dest / REL / 'x').write_bytes(b'other')
            with self.assertRaises(ValueError):
                bootstrap(source, dest, files)
            self.assertEqual((dest / REL / 'x').read_bytes(), b'other')

    def test_invalid_source_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                bootstrap(root / 'missing', root / 'dest', {'x': '0' * 64})
            self.assertFalse((root / 'dest').exists())
