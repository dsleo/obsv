"""Frozen, bounded 2x2 synthetic response diagnostic; never opens release gate."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import subprocess
import sys

from scripts.trajectories.persona_panel import ObsvNodeBridge, PanelResponseUnavailable
from scripts.trajectories.provider_pilot import digest, write_private

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / 'data/trajectories/persona-panel/weighted-panel-2027-v1.json'
INDEX = ROOT / 'data/radar/complete-communes-calibrated-v5.jsonl'
STUDY = ROOT / 'data/trajectories/impact-library/response-control-multitype-v1.json'
BRIDGE = ROOT / 'scripts/trajectories/obsv-panel-bridge.ts'


def describe():
    completed = subprocess.run(['node', '--import', 'tsx', str(BRIDGE), '--describe-code'], cwd=ROOT, capture_output=True, text=True, timeout=30, check=True)
    return json.loads(completed.stdout)


def prepare(out):
    panel = json.loads(PANEL.read_text())
    index_hash = digest(INDEX)
    if index_hash != panel['personaIndexSha256']:
        raise ValueError('panel and persona-index hashes differ')
    source = json.loads(STUDY.read_text())
    controls = {item['id']: item for item in source['controls']}
    events = {}
    for key, name in [('neutral', 'neutral-administration'), ('named_debate', 'debate-philippe-on-attal')]:
        c = controls[name]
        events[key] = {'title': c['title'], 'description': c['description'], 'occurredAt': '2026-12-17'}
    ids = sorted(panel['states'])[:4]
    states = {key: panel['states'][key] for key in ids}
    tasks = [{'prompt': prompt, 'event': event, 'repetition': repetition}
             for prompt in ('compact_default', 'matched_exploratory')
             for event in ('neutral', 'named_debate') for repetition in (1, 2)]
    random.Random('stateful-response-diagnostic-2026-12-17').shuffle(tasks)
    code = describe()
    plan = {'schemaVersion': 1, 'status': 'frozen_exploratory_design', 'releaseReady': False,
            'createdAt': datetime.now(timezone.utc).isoformat(), 'panelSha256': digest(PANEL),
            'personaIndexSha256': index_hash, 'stimulusSourceSha256': digest(STUDY),
            'scriptSha256': digest(Path(__file__)), 'pythonBridgeSha256': digest(ROOT/'scripts/trajectories/persona_panel.py'),
            'codeVersion': code['codeVersion'], 'defaultPromptSha256': code['promptSha256'],
            'states': states, 'events': events, 'tasks': tasks, 'batch': 4, 'concurrency': 1,
            'attemptLimitPerPrompt': 6, 'maxAttemptsTotal': 12, 'bridgeDeadlineSeconds': 180,
            'design': 'Two frozen hypothetical vignettes x two prompt variants x two independent calls; randomized sequential order, same four synthetic personas and exact current states. No expected sign or forced movement.',
            'analysis': 'Descriptive raw and restored event-minus-baseline total variation, neutral and named controls, repeat agreement, provider failures and baseline mismatches; no selection threshold, voter validity or release decision.'}
    write_private(out, plan)
    print(json.dumps({'status':'prepared_no_calls', 'plan':str(out), 'taskCount':len(tasks), 'maxProviderAttempts':12, 'releaseReady':False}))


def write_snapshot(out, data):
    tmp = out.with_suffix('.tmp')
    if tmp.exists(): tmp.unlink()
    write_private(tmp, data)
    os.replace(tmp, out)


def run(plan_path, out):
    plan = json.loads(plan_path.read_text())
    expected_tasks = {(p,e,r) for p in ('compact_default','matched_exploratory') for e in ('neutral','named_debate') for r in (1,2)}
    if (plan.get('status') != 'frozen_exploratory_design' or plan.get('maxAttemptsTotal') != 12
        or plan.get('attemptLimitPerPrompt') != 6 or plan.get('bridgeDeadlineSeconds') != 180
        or plan.get('concurrency') != 1 or plan.get('batch') != 4 or len(plan.get('states',{})) != 4
        or len(plan.get('tasks',[])) != 8 or {(x['prompt'],x['event'],x['repetition']) for x in plan['tasks']} != expected_tasks):
        raise ValueError('unexpected or unsafe study design')
    if (plan['panelSha256'] != digest(PANEL) or plan['personaIndexSha256'] != digest(INDEX)
        or plan['stimulusSourceSha256'] != digest(STUDY) or plan['scriptSha256'] != digest(Path(__file__))
        or plan['pythonBridgeSha256'] != digest(ROOT/'scripts/trajectories/persona_panel.py')
        or plan['codeVersion'] != describe()['codeVersion']):
        raise ValueError('frozen study inputs or code changed')
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    records = {'status':'incomplete','releaseReady':False,'planSha256':digest(plan_path),'calls':[]}
    write_snapshot(out/'results.json',records)
    command = ['node','--env-file-if-exists=.env','--env-file-if-exists=.env.local','--import','tsx',str(BRIDGE)]
    try:
        with ExitStack() as stack:
            bridges={}
            for variant in ('compact_default','matched_exploratory'):
                cmd = command + (['--diagnostic-matched'] if variant == 'matched_exploratory' else [])
                bridges[variant] = stack.enter_context(ObsvNodeBridge(persona_index=INDEX, batch=4, concurrency=1, command=cmd,
                    max_provider_attempts=6, deadline_seconds=180, audit_path=out/(variant+'-attempts.jsonl')))
            for task in plan['tasks']:
                bridge=bridges[task['prompt']]
                try:
                    response=bridge(plan['events'][task['event']],plan['states'])
                    provenance=bridge.last_provenance
                    if not provenance or provenance.get('diagnosticPromptVariant') != task['prompt'] or provenance.get('codeVersion') != plan['codeVersion'] or not all(provenance.get(k) for k in ('model','promptSha256')):
                        raise ValueError('provider provenance does not match frozen study')
                    records['calls'].append({**task,'status':'ok','responses':response,'provenance':provenance})
                except PanelResponseUnavailable as error:
                    records['calls'].append({**task,'status':'unavailable','error':str(error)})
                    if any(word in str(error).lower() for word in ('deadline','budget','not running','closed without')):
                        raise
                finally:
                    write_snapshot(out/'results.json',records)
            records['status']='completed_exploratory_diagnostic'
    except Exception as error:
        records['errorType']=type(error).__name__
        records['error']=str(error)
        raise
    finally:
        write_snapshot(out/'results.json',records)
        print(json.dumps({'status':records['status'],'completedTasks':len(records['calls']),'output':str(out),'releaseReady':False}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--prepare',type=Path,help='write new frozen private plan; makes no calls')
    group.add_argument('--run',type=Path,help='execute frozen plan using bounded credentialed bridge')
    parser.add_argument('--output',type=Path,help='new private results directory, required with --run')
    args=parser.parse_args()
    if args.prepare: prepare(args.prepare)
    else:
        if not args.output: parser.error('--output is required with --run')
        run(args.run,args.output)


if __name__ == '__main__': main()
