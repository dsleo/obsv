"""Run an offline multi-seed ensemble of aggregate 2027 scenarios.

This evaluates event-path variability only; aggregate mode does not apply the
panel gain, reach, or retention settings. Unavailable impacts remain missing.
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
import subprocess
import sys


def aggregate(summaries):
    """Summarize per-seed final registered shares; each input has one path."""
    if not summaries:
        return {}
    choices = summaries[0]["finalRegisteredShares"]
    return {choice: {"mean": statistics.fmean(s["finalRegisteredShares"][choice]["p50"] for s in summaries),
                     "min": min(s["finalRegisteredShares"][choice]["p50"] for s in summaries),
                     "max": max(s["finalRegisteredShares"][choice]["p50"] for s in summaries)} for choice in choices}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--impact-library', type=Path, required=True)
    p.add_argument('--baseline', type=Path)
    p.add_argument('--impact-audit', type=Path)
    p.add_argument('--impact-batch', type=Path)
    p.add_argument('--seeds', type=int, nargs='+', required=True)
    p.add_argument('--parameter-mode', choices=('point', 'posterior'), default='posterior')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--allow-unavailable', action='store_true')
    args = p.parse_args()
    if len(set(args.seeds)) != len(args.seeds):
        p.error('seeds must be unique')
    args.output.mkdir(parents=True, exist_ok=False)
    runs = []
    summaries = []
    for seed in args.seeds:
        out = args.output / f'seed-{seed}'
        command = [sys.executable, '-m', 'scripts.trajectories.run_2027', '--paths', '1', '--seed', str(seed), '--fixed-event-path', '--parameter-mode', args.parameter_mode, '--impact-library', str(args.impact_library), '--output', str(out)]
        for name in ('baseline', 'impact_audit', 'impact_batch'):
            value = getattr(args, name)
            if value is not None:
                command += ['--' + name.replace('_', '-'), str(value)]
        if args.allow_unavailable:
            command.append('--allow-unavailable')
        result = subprocess.run(command, capture_output=True, text=True)
        runs.append({'seed': seed, 'output': str(out), 'returnCode': result.returncode, 'stderr': result.stderr[-4000:]})
        if result.returncode == 0:
            summaries.append(json.loads((out / 'summary.json').read_text()))
        report = {'schemaVersion': 1, 'mode': 'offline_aggregate', 'parameterMode': args.parameter_mode,
                  'claim': 'Synthetic scenario variation, not forecast probabilities. Missing impacts are not zero effects.',
                  'runs': runs, 'finalRegisteredSharesAcrossSeeds': aggregate(summaries),
                  'unavailableImpactCounts': [s['coverage']['unavailableImpactCount'] for s in summaries]}
        (args.output / 'sweep.json').write_text(json.dumps(report, indent=2) + '\n')
        if result.returncode:
            print(f'Run failed for seed {seed}; see sweep.json', file=sys.stderr)
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
