import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest

from scripts.trajectories.bootstrap_canonical_2027 import REL
from scripts.trajectories.canonical_archive_2027 import pack, unpack


class ArchiveTests(unittest.TestCase):
    def test_roundtrip_and_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / 'source'; (source / REL).mkdir(parents=True)
            (source / REL / 'x').write_bytes(b'data')
            files = {'x': hashlib.sha256(b'data').hexdigest()}
            a, b = root / 'a.tar', root / 'b.tar'
            pack(source, a, files); pack(source, b, files)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            unpack(a, root / 'target', files)
            self.assertEqual((root / 'target' / REL / 'x').read_bytes(), b'data')

    def test_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); archive = root / 'bad.tar'
            with tarfile.open(archive, 'w') as tar:
                info = tarfile.TarInfo('../evil'); info.size = 1
                tar.addfile(info, io.BytesIO(b'x'))
            with self.assertRaises(ValueError): unpack(archive, root / 'target', {'x': '0' * 64})
            self.assertFalse((root / 'evil').exists())
