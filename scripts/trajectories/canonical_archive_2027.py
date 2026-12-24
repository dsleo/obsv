"""Pack or import the pinned canonical inputs in a deterministic offline tar archive."""
import argparse
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile

from .bootstrap_canonical_2027 import FILES, REL, ROOT, bootstrap, digest


def pack(source, archive, files=FILES):
    folder = source / REL
    for name, expected in files.items():
        if not (folder / name).is_file() or digest(folder / name) != expected:
            raise ValueError(f'missing or mismatched source: {name}')
    with archive.open('xb') as out:
        try:
            with tarfile.open(fileobj=out, mode='w', format=tarfile.USTAR_FORMAT) as tar:
                manifest = json.dumps({'schemaVersion': 1, 'files': files}, sort_keys=True, separators=(',', ':')).encode()
                info = tarfile.TarInfo('manifest.json'); info.size = len(manifest); info.mode = 0o644; info.mtime = 0
                tar.addfile(info, io.BytesIO(manifest))
                for name in sorted(files):
                    path = folder / name
                    info = tarfile.TarInfo(name); info.size = path.stat().st_size; info.mode = 0o644; info.mtime = 0
                    with path.open('rb') as f: tar.addfile(info, f)
        except Exception:
            out.close(); archive.unlink(missing_ok=True); raise


def unpack(archive, destination, files=FILES):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); folder = root / REL; folder.mkdir(parents=True)
        with tarfile.open(archive, 'r:') as tar:
            members = tar.getmembers()
            expected = set(files) | {'manifest.json'}
            if len(members) != len(expected) or {m.name for m in members} != expected:
                raise ValueError('archive entries differ from expected canonical inputs')
            if any(not m.isfile() or m.size > 1024**3 for m in members):
                raise ValueError('invalid archive entry type or size')
            manifest = tar.extractfile('manifest.json').read()
            if json.loads(manifest) != {'schemaVersion': 1, 'files': files}:
                raise ValueError('archive manifest does not match pinned inputs')
            for name in files:
                with tar.extractfile(name) as src, (folder / name).open('xb') as dst:
                    shutil.copyfileobj(src, dst)
        bootstrap(root, destination, files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['pack', 'unpack'])
    parser.add_argument('archive', type=Path)
    parser.add_argument('--workspace', type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        if args.action == 'pack': pack(args.workspace, args.archive)
        else: unpack(args.archive, args.workspace)
    except (OSError, ValueError, tarfile.TarError) as exc:
        parser.exit(1, f'archive operation failed: {exc}\n')
    print('Canonical archive verified.')


if __name__ == '__main__': main()
