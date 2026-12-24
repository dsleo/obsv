"""Check whether local inputs match the recorded hashes of a scenario run."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULTS = {
    'baselineSha256': 'data/trajectories/impact-library/registered-baseline-2027-v1.json',
    'impactLibrarySha256': 'data/trajectories/impact-library/precomputed-impact-matched-monotonic-v2.json',
    'personaPanelSha256': 'data/trajectories/persona-panel/explorer-panel-200-v1.json',
    'exposurePlanSha256': 'data/trajectories/persona-panel/explorer-exposure-200-v1.json',
}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('summary', type=Path)
    for key in DEFAULTS:
        parser.add_argument('--' + key.removesuffix('Sha256'), type=Path, default=ROOT / DEFAULTS[key])
    args = parser.parse_args()
    summary = json.loads(args.summary.read_text())
    ok = True
    for key in DEFAULTS:
        path = getattr(args, key.removesuffix('Sha256'))
        expected = summary.get(key)
        raw = path.read_bytes() if path.is_file() else None
        if raw is not None and key == 'exposurePlanSha256':
            raw = json.dumps(json.loads(raw), sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
        actual = hashlib.sha256(raw).hexdigest() if raw is not None else None
        status = 'match' if expected and actual == expected else 'missing' if actual is None else 'mismatch'
        print(f'{key}: {status} ({path})')
        ok &= status == 'match'
    return 0 if ok else 1

if __name__ == '__main__':
    raise SystemExit(main())
