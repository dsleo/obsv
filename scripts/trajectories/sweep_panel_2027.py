"""Plan or run synthetic panel sensitivity cases. Online calls require explicit opt-in.

Each case uses a fixed event path for its seed. A provider budget applies to
each case, so the total worst-case attempts are cases times that budget.
"""
import argparse
import gzip
import hashlib
import itertools
import json
import math
import statistics
from pathlib import Path
import subprocess
import sys


def event_path_hash(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        value = json.load(stream)['selected']['eventPath']
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def build_cases(seeds, gains, retentions, reaches):
    if len(set(seeds)) != len(seeds):
        raise ValueError('seeds must be unique')
    if any(not math.isfinite(x) or x < 0 for x in gains):
        raise ValueError('gains must be finite and nonnegative')
    if any(not math.isfinite(x) or not 0 <= x <= 1 for x in retentions):
        raise ValueError('retention must be between zero and one')
    cases = list(itertools.product(seeds, gains, retentions, reaches))
    if len(set(cases)) != len(cases):
        raise ValueError('duplicate grid values')
    return [{'seed': s, 'gain': g, 'retention': r, 'reach': e} for s, g, r, e in cases]


def summarize(results):
    groups = {}
    for row in results:
        if row['returnCode'] != 0:
            continue
        key = (row['gain'], row['retention'], row['reach'])
        groups.setdefault(key, []).append(row)
    output = []
    for (gain, retention, reach), rows in groups.items():
        choices = rows[0]['finalRegisteredShares']
        if any(set(row['finalRegisteredShares']) != set(choices) for row in rows):
            raise ValueError('choice universes differ across seeds')
        values = {choice: [row['finalRegisteredShares'][choice]['p50'] for row in rows] for choice in choices}
        output.append({'gain': gain, 'retention': retention, 'reach': reach,
                       'seeds': [row['seed'] for row in rows],
                       'finalRegisteredShares': {choice: {'mean': statistics.fmean(v), 'min': min(v), 'max': max(v)} for choice, v in values.items()},
                       'unavailableImpactCounts': [row['coverage']['unavailableImpactCount'] for row in rows]})
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--impact-library', type=Path, required=True)
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--panel', type=Path, required=True)
    p.add_argument('--exposure-plan', type=Path, required=True)
    p.add_argument('--start-date', help='aligned Monday within the policy calendar')
    p.add_argument('--seeds', type=int, nargs='+', required=True)
    p.add_argument('--gains', type=float, nargs='+', default=[0.5])
    p.add_argument('--retentions', type=float, nargs='+', default=[1.0])
    p.add_argument('--reaches', choices=['none', 'half', 'full'], nargs='+', default=['none', 'half', 'full'])
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--online', action='store_true', help='allow provider calls')
    p.add_argument('--attempts-per-case', type=int, default=100)
    p.add_argument('--deadline-seconds', type=float, default=300)
    p.add_argument('--max-total-attempts', type=int, default=0, help='required budget ceiling for online runs')
    p.add_argument('--cache-dir', type=Path)
    p.add_argument('--allow-unavailable', action='store_true')
    p.add_argument('--run', action='store_true', help='execute; default prints plan only')
    args = p.parse_args()
    try: cases = build_cases(args.seeds, args.gains, args.retentions, args.reaches)
    except ValueError as exc: p.error(str(exc))
    if args.attempts_per_case < 1 or not math.isfinite(args.deadline_seconds) or args.deadline_seconds <= 0: p.error('attempts and finite deadline must be positive')
    bound = len(cases) * args.attempts_per_case if args.online else 0
    plan = {'cases': cases, 'online': args.online, 'startDate': args.start_date, 'maximumProviderAttempts': bound,
            'claim': 'Synthetic assumption sensitivity, not a forecast or confidence interval.'}
    print(json.dumps(plan, indent=2), flush=True)
    if not args.run: return 0
    if args.online and bound > args.max_total_attempts: p.error('maximum provider attempts exceed --max-total-attempts')
    args.output.mkdir(parents=True, exist_ok=False)
    results = []
    for i, case in enumerate(cases):
        out = args.output / f'case-{i:04d}'
        cmd = [sys.executable, '-m', 'scripts.trajectories.run_2027', '--paths', '1', '--fixed-event-path',
               '--stateful-panel', '--impact-library', str(args.impact_library), '--baseline', str(args.baseline),
               '--panel', str(args.panel), '--exposure-plan', str(args.exposure_plan), '--output', str(out),
               '--seed', str(case['seed']), '--impact-gain', str(case['gain']),
               '--persuasion-weekly-retention', str(case['retention']), '--exposure-scenario', case['reach']]
        if args.start_date: cmd += ['--start-date', args.start_date]
        if args.online: cmd += ['--online-obsv', '--obsv-response-format', 'simplex-transfer', '--obsv-max-attempts', str(args.attempts_per_case), '--obsv-deadline-seconds', str(args.deadline_seconds)]
        if args.cache_dir: cmd += ['--obsv-cache-dir', str(args.cache_dir)]
        if args.allow_unavailable: cmd.append('--allow-unavailable')
        proc = subprocess.run(cmd, capture_output=True, text=True)
        record = {**case, 'output': str(out), 'returnCode': proc.returncode, 'stderr': proc.stderr[-4000:]}
        if proc.returncode == 0:
            summary = json.loads((out / 'summary.json').read_text())
            record['finalRegisteredShares'] = summary['finalRegisteredShares']
            record['coverage'] = summary['coverage']
            record['eventPathSha256'] = event_path_hash(out / summary['paths'][0]['file'])
            prior = [row for row in results if row['returnCode'] == 0 and row['seed'] == case['seed']]
            if prior and any(row['eventPathSha256'] != record['eventPathSha256'] for row in prior):
                record['returnCode'] = 1
                record['stderr'] += '\nEvent path differs across same-seed cases.'
        results.append(record)
        (args.output / 'sweep.json').write_text(json.dumps({**plan, 'runs': results, 'acrossSeeds': summarize(results)}, indent=2) + '\n')
        if record['returnCode']: return record['returnCode']
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
