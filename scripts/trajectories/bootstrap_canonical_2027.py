"""Import verified frozen canonical inputs from another workspace, offline."""
import argparse
import hashlib
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
REL = Path('data/trajectories/impact-library')
FILES = {
    'registered-baseline-2027-v1.json': 'f5c3108d1804f33013cf06ee0150d41b0d06d7dc46c8bb9c673e9242a2d8d5f0',
    'precomputed-impact-matched-monotonic-v2.json': 'ebeb323adfef46e92c39a462ebf53e365ac9fff503925e1f0fe7d0a1b23a5d62',
    'impact-audit-matched-v2.json': 'a8a5de6c868bb00a840959598a288f69ee8db24e5b3586782729ed3f61b39eb3',
    'paired-opinion-batch-matched-v2.json': '424824a257da20b5fe6b0e6d4fa4362562e1b36d014e1f339cd09291b569bac4',
}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def bootstrap(source, destination, files=FILES):
    src, dst = source / REL, destination / REL
    # Validate the entire source and any existing destinations before writing.
    for name, expected in files.items():
        if not (src / name).is_file() or digest(src / name) != expected:
            raise ValueError(f'missing or mismatched source: {src / name}')
        if (dst / name).exists() and digest(dst / name) != expected:
            raise ValueError(f'destination exists with different contents: {dst / name}')
    dst.mkdir(parents=True, exist_ok=True)
    for name, expected in files.items():
        target = dst / name
        if target.exists():
            continue
        created = False
        try:
            with (src / name).open('rb') as inp, target.open('xb') as out:
                created = True
                shutil.copyfileobj(inp, out)
            if digest(target) != expected:
                raise ValueError(f'copied file failed verification: {target}')
        except Exception:
            if created:
                target.unlink(missing_ok=True)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-workspace', type=Path, required=True)
    args = parser.parse_args()
    try:
        bootstrap(args.source_workspace, ROOT)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'bootstrap failed: {exc}\n')
    print('Canonical inputs verified and imported.')


if __name__ == '__main__':
    main()
