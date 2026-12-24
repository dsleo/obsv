"""Inventory exact-context gaps on saved 2027 paths without inferring effects."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.scenario_sensitivity_2027 import load_path
from scripts.trajectories.coupled_simulation import _hash_json


def build(paths: list[Path]) -> dict:
    if not paths:
        raise ValueError('at least one saved path is required')
    inputs, gaps, seen = [], [], set()
    totals = Counter()
    for path in paths:
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        if digest in seen:
            raise ValueError('duplicate saved path')
        seen.add(digest)
        record, verified_digest = load_path(path)
        if digest != verified_digest:
            raise ValueError('saved path hash mismatch')
        payload = json.loads(gzip.decompress(raw) if path.suffix == '.gz' else raw)
        selected = payload['selected']
        if _hash_json({k: v for k, v in payload.items() if k != 'recordHash'}) != payload.get('recordHash'):
            raise ValueError('saved pair record hash mismatch')
        if _hash_json({k: v for k, v in selected.items() if k != 'recordHash'}) != selected.get('recordHash'):
            raise ValueError('selected path record hash mismatch')
        events = {row['occurrenceId']: row for row in record['eventPath']}
        trace = selected['eventTrace']
        if len(events) != len(record['eventPath']) or len(trace) != len(events):
            raise ValueError('path event or trace identifiers are not unique')
        if {row['occurrenceId'] for row in trace} != set(events):
            raise ValueError('path trace and events differ')
        inputs.append({'path': str(path), 'sha256': digest, 'seed': payload.get('seed'), 'eventCount': len(events)})
        for row in trace:
            event = events[row['occurrenceId']]
            status = row['response']['status']
            totals[status] += 1
            if status != 'impact_unavailable':
                continue
            response = row['response']
            reason = response.get('reason') or 'not recorded'
            gaps.append({'sourcePath': str(path), 'sourcePathSha256': digest,
                         'occurrenceId': row['occurrenceId'], 'eventType': event['eventType'],
                         'intensity': event.get('impactIntensity'), 'weekIndex': event.get('weekIndex'),
                         'actors': event['actors'], 'targets': event['targets'], 'eventDate': event.get('eventDate'),
                         'subjectId': event.get('subjectId'), 'details': event['details'], 'reason': reason,
                         'reviewStatus': 'needs_context_and_response_review',
                         'instruction': 'Review the exact generated event and specify a faithful hypothetical narrative before collection; do not infer missing facts or reuse other contexts.'})
    return {'schemaVersion': 1, 'status': 'exploratory_coverage_queue', 'releaseReady': False,
            'claimBoundary': 'Saved paths are scenario samples, not an estimate of future campaign incidence. Exact context binding limits transfer to other paths; coverage is not validation of voter effects.',
            'paths': inputs, 'responseStatuses': dict(totals), 'unavailableCount': len(gaps),
            'unavailableByType': dict(sorted(Counter(row['eventType'] for row in gaps).items())), 'queue': gaps}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--path', type=Path, action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = build(args.path)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')
    print(f"{len(result['paths'])} paths, {result['unavailableCount']} unavailable event impacts: {args.output}")


if __name__ == '__main__':
    main()
