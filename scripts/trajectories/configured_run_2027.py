"""Preflight or execute a versioned 2027 scenario configuration."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
PATH_KEYS = {'impact-library', 'baseline', 'impact-audit', 'impact-batch', 'panel', 'exposure-plan', 'persona-index', 'obsv-cache-context'}
BOOL_KEYS = {'allow-unavailable', 'stateful-panel', 'online-obsv', 'obsv-cache-only', 'fixed-event-path'}
VALUE_KEYS = PATH_KEYS | {'paths', 'seed', 'parameter-mode', 'start-date', 'exposure-scenario', 'obsv-response-format', 'obsv-cache-dir', 'impact-gain', 'persuasion-weekly-retention', 'obsv-batch', 'obsv-concurrency', 'obsv-max-attempts', 'obsv-deadline-seconds'}


def coverage_status(summary):
    count = summary.get('coverage', {}).get('unavailableImpactCount')
    if type(count) is not int or count < 0:
        raise ValueError('run summary does not contain a valid unavailable impact count')
    return {'status': 'incomplete_impact_coverage' if count else 'complete_impact_coverage',
            'unavailableImpactCount': count, 'releaseReady': summary.get('releaseReady'),
            'interpretation': 'Unavailable impacts are missing responses, not zero effects.'}


def prepare(config):
    if config.get('schemaVersion') != 1 or not isinstance(config.get('arguments'), dict):
        raise ValueError('expected schemaVersion 1 and arguments object')
    args = config['arguments']
    # The runner has a default baseline, but a manifest must identify every
    # input rather than silently relying on that implicit default.
    if not args.get('baseline'):
        raise ValueError('baseline must be explicit in configured runs')
    unknown = set(args) - BOOL_KEYS - VALUE_KEYS
    if unknown:
        raise ValueError(f'unknown arguments: {sorted(unknown)}')
    if not args.get('impact-library'):
        raise ValueError('impact-library is required')
    command, inputs, missing = [], {}, []
    for key, value in args.items():
        if key in BOOL_KEYS:
            if not isinstance(value, bool):
                raise ValueError(f'{key} must be boolean')
            if value: command.append('--' + key)
        else:
            if isinstance(value, (dict, list, bool)) or value is None:
                raise ValueError(f'invalid value for {key}')
            if key in PATH_KEYS:
                path = Path(value)
                path = path if path.is_absolute() else ROOT / path
                if path.is_file():
                    inputs[key] = {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
                else:
                    missing.append(str(path))
                value = path
            command.extend(['--' + key, str(value)])
    return command, inputs, missing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--run', action='store_true', help='execute; otherwise only check inputs')
    args = parser.parse_args()
    try:
        raw = args.config.read_bytes()
        config = json.loads(raw)
        command, inputs, missing = prepare(config)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True)
    status = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=normal'], cwd=ROOT, capture_output=True, text=True)
    result = {'schemaVersion': 1, 'configSha256': hashlib.sha256(raw).hexdigest(), 'gitRevision': revision.stdout.strip() if revision.returncode == 0 else None, 'gitDirty': bool(status.stdout.strip()) if status.returncode == 0 else None, 'inputs': inputs, 'missing': missing, 'onlineProviderEnabled': bool(config['arguments'].get('online-obsv')), 'runnerArguments': command}
    print(json.dumps(result, indent=2), flush=True)
    if missing: return 1
    if not args.run: return 0
    if args.output is None: parser.error('--run requires --output')
    if args.output.exists(): parser.error('output already exists')
    code = subprocess.call([sys.executable, '-m', 'scripts.trajectories.run_2027', *command, '--output', str(args.output)], cwd=ROOT)
    if args.output.is_dir():
        manifest = {**result, 'config': config, 'runnerExitCode': code}
        summary_path = args.output / 'summary.json'
        if code == 0 and summary_path.is_file():
            manifest['coverageStatus'] = coverage_status(json.loads(summary_path.read_text()))
            print(json.dumps(manifest['coverageStatus'], indent=2), flush=True)
        (args.output / 'configuration-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return code

if __name__ == '__main__':
    raise SystemExit(main())
