"""Package a completed 2027 sensitivity grid and its response cache offline."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile

from .sweep_panel_2027 import event_path_hash


def bundle(grid, cache, output, context=None):
    sweep = json.loads((grid / 'sweep.json').read_text(encoding='utf-8'))
    runs = sweep['runs']
    if not runs or len(runs) != len(sweep['cases']) or any(r['returnCode'] != 0 for r in runs):
        raise ValueError('grid is incomplete or contains failed cases')
    files = {'grid/sweep.json': grid / 'sweep.json'}
    for i, record in enumerate(runs):
        case = grid / f'case-{i:04d}'
        path = case / f"path-{record['seed']}.json.gz"
        if event_path_hash(path) != record['eventPathSha256']:
            raise ValueError(f'event path mismatch: {path}')
        for name in ('summary.json', 'provider-attempts.jsonl', path.name):
            files[f'grid/{case.name}/{name}'] = case / name
    entries = sorted(cache.glob('*.json'))
    if not entries:
        raise ValueError('response cache is empty')
    for entry in entries:
        files[f'cache/{entry.name}'] = entry
    if context is not None:
        value = json.loads(context.read_text(encoding='utf-8'))
        if not isinstance(value, dict) or not value.get('codeVersion') or not value.get('personaIndexSha256'):
            raise ValueError('invalid portable cache context')
        files['cache-context.json'] = context
    digests = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in sorted(files.items())}
    manifest = json.dumps({'schemaVersion': 1, 'files': digests}, sort_keys=True, separators=(',', ':')).encode()
    created = False
    try:
        with output.open('xb') as raw:
            created = True
            with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as compressed:
                with tarfile.open(fileobj=compressed, mode='w') as archive:
                    info = tarfile.TarInfo('manifest.json'); info.size = len(manifest); info.mode = 0o644; info.mtime = 0
                    archive.addfile(info, io.BytesIO(manifest))
                    for name, path in sorted(files.items()):
                        info = tarfile.TarInfo(name); info.size = path.stat().st_size; info.mode = 0o644; info.mtime = 0
                        with path.open('rb') as stream: archive.addfile(info, stream)
    except Exception:
        if created:
            output.unlink(missing_ok=True)
        raise
    return digests


def verify(archive_path):
    with tarfile.open(archive_path, 'r:gz') as archive:
        members = archive.getmembers()
        names = [entry.name for entry in members]
        if len(set(names)) != len(names) or any(not entry.isfile() or entry.size > 100_000_000 for entry in members):
            raise ValueError('invalid or duplicate bundle entry')
        if 'manifest.json' not in names:
            raise ValueError('bundle manifest is missing')
        manifest_entry = archive.getmember('manifest.json')
        if manifest_entry.size > 1_000_000:
            raise ValueError('bundle manifest is too large')
        manifest = json.load(archive.extractfile(manifest_entry))
        if not isinstance(manifest, dict):
            raise ValueError('invalid bundle manifest')
        files = manifest.get('files')
        if manifest.get('schemaVersion') != 1 or not isinstance(files, dict) or set(names) != set(files) | {'manifest.json'}:
            raise ValueError('bundle entries do not match manifest')
        for name, expected in files.items():
            parts = Path(name).parts
            if not parts or (name != 'cache-context.json' and parts[0] not in ('grid', 'cache')) or '..' in parts or Path(name).is_absolute():
                raise ValueError('unsafe bundle path')
            stream = archive.extractfile(name)
            digest = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
            if digest.hexdigest() != expected:
                raise ValueError(f'bundle file hash mismatch: {name}')
        return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--grid', type=Path)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--context', type=Path, help='recorded nonsecret cache identity for portable replay')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--verify', type=Path, help='verify a previously created bundle without extracting it')
    args = parser.parse_args()
    if args.verify:
        if args.grid or args.cache or args.output or args.context: parser.error('--verify cannot be combined with pack arguments')
        try:
            print(json.dumps({'filesVerified': verify(args.verify), 'sha256': hashlib.sha256(args.verify.read_bytes()).hexdigest()}))
        except (OSError, ValueError, KeyError, tarfile.TarError) as error:
            parser.exit(1, f'bundle verification failed: {error}\n')
        return
    if not (args.grid and args.cache and args.output): parser.error('packing requires --grid, --cache and --output')
    try:
        files = bundle(args.grid, args.cache, args.output, args.context)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f'bundle failed: {error}\n')
    print(json.dumps({'files': len(files), 'sha256': hashlib.sha256(args.output.read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
