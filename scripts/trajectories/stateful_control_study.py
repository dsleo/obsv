"""Frozen bounded 80-call synthetic stateful prompt-control study; no release approval."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import threading

from scripts.trajectories.investigate_stateful_responses import ROOT, PANEL, INDEX, STUDY, BRIDGE, describe
from scripts.trajectories.persona_panel import ObsvNodeBridge, PanelResponseUnavailable
from scripts.trajectories.provider_pilot import digest, write_private

PROMPTS = ('compact_default', 'matched_exploratory')
ORDERS = ('control_first', 'event_first')
DRAWS = ('draw_a', 'draw_b')
EVENT_IDS = ('neutral_administration', 'neutral_weather', 'neutral_library', 'named_debate', 'named_proposal')
MAX_ATTEMPTS_PER_PROCESS = 24
DEADLINE_SECONDS = 480


def build_tasks():
    tasks = [{'prompt': p, 'armOrder': a, 'draw': d, 'event': e, 'repetition': r}
             for p in PROMPTS for a in ORDERS for d in DRAWS for e in EVENT_IDS for r in (1, 2)]
    random.Random('stateful-large-controls-order-v1').shuffle(tasks)
    return tasks


def prepare(out):
    panel = json.loads(PANEL.read_text())
    index_hash = digest(INDEX)
    if index_hash != panel['personaIndexSha256']:
        raise ValueError('panel and persona-index hashes differ')
    source = json.loads(STUDY.read_text())
    controls = {item['id']: item for item in source['controls']}
    selection = {'neutral_administration': 'neutral-administration', 'neutral_weather': 'neutral-weather',
                 'named_debate': 'debate-philippe-on-attal', 'named_proposal': 'proposal-melenchon-on-le-pen'}
    events = {key: {'title': controls[name]['title'], 'description': controls[name]['description'], 'occurredAt': '2026-12-17'}
              for key, name in selection.items()}
    events['neutral_library'] = {'title':'Annonce fictive de bibliothèque',
        'description':'Une bibliothèque municipale modifie temporairement ses horaires d’ouverture, sans lien avec les candidats ni la campagne. Cette annonce est entièrement hypothétique.',
        'occurredAt':'2026-12-17'}
    # Exclude the four personas used in the preliminary prompt investigation.
    candidates = sorted(panel['states'])[4:]
    selected = random.Random('stateful-large-controls-personas-v1').sample(candidates, 8)
    draws = {DRAWS[0]: {key: panel['states'][key] for key in selected[:4]},
             DRAWS[1]: {key: panel['states'][key] for key in selected[4:]}}
    code = describe()
    plan = {'schemaVersion':1, 'status':'frozen_exploratory_design', 'releaseReady':False,
        'createdAt':datetime.now(timezone.utc).isoformat(), 'panelSha256':digest(PANEL), 'personaIndexSha256':index_hash,
        'stimulusSourceSha256':digest(STUDY), 'scriptSha256':digest(Path(__file__)),
        'pythonBridgeSha256':digest(ROOT/'scripts/trajectories/persona_panel.py'),
        'pythonPilotSha256':digest(ROOT/'scripts/trajectories/provider_pilot.py'),
        'codeVersion':code['codeVersion'], 'defaultPromptSha256':code['promptSha256'],
        'events':events, 'draws':draws, 'tasks':build_tasks(), 'batch':4, 'concurrency':4,
        'attemptLimitPerProcess':MAX_ATTEMPTS_PER_PROCESS, 'maxAttemptsTotal':4*MAX_ATTEMPTS_PER_PROCESS,
        'bridgeDeadlineSeconds':DEADLINE_SECONDS,
        'tolerances':{'basis':'provisional descriptive diagnostic flags, not release or voter-validity criteria',
            'unit':'percentage points of mean persona total variation in represented-choice space',
            'neutralCellMeanTvPp':0.1, 'repeatCellMeanTvPp':0.1,
            'cellDefinition':'one event x prompt x arm order x draw; neutral mean averages 2 calls and 4 personas; repeat mean compares the two calls for the same 4 personas'},
        'analysis':'Report all cells, raw no-event mismatch or malformed failures, neutral event movement, same-cell independent-repeat differences, arm-order and draw comparisons, named target deltas, and token/attempt provenance. Do not select by nonzero movement or declare empirical accuracy.'}
    write_private(out,plan)
    print(json.dumps({'status':'prepared_no_calls','plan':str(out),'taskCount':len(plan['tasks']),
                      'maxProviderAttempts':plan['maxAttemptsTotal'],'releaseReady':False}),flush=True)


def snapshot(path, data):
    tmp=path.with_suffix('.tmp')
    if tmp.exists(): tmp.unlink()
    write_private(tmp,data)
    os.replace(tmp,path)


def run(plan_path, out):
    plan=json.loads(plan_path.read_text())
    tasks=plan.get('tasks',[])
    canon=lambda task:(task['prompt'],task['armOrder'],task['draw'],task['event'],task['repetition'])
    if (plan.get('status')!='frozen_exploratory_design' or len(tasks)!=80 or
        {canon(t) for t in tasks}!={canon(t) for t in build_tasks()} or
        plan.get('maxAttemptsTotal')!=96 or plan.get('attemptLimitPerProcess')!=MAX_ATTEMPTS_PER_PROCESS or
        plan.get('bridgeDeadlineSeconds')!=DEADLINE_SECONDS or plan.get('batch')!=4 or plan.get('concurrency')!=4 or
        set(plan.get('draws',{}))!=set(DRAWS) or any(len(plan['draws'][d])!=4 for d in DRAWS) or
        set(plan['draws']['draw_a']) & set(plan['draws']['draw_b'])):
        raise ValueError('unexpected or unsafe frozen study design')
    checks = [(PANEL,'panelSha256'),(INDEX,'personaIndexSha256'),(STUDY,'stimulusSourceSha256'),
              (Path(__file__),'scriptSha256'),(ROOT/'scripts/trajectories/persona_panel.py','pythonBridgeSha256'),
              (ROOT/'scripts/trajectories/provider_pilot.py','pythonPilotSha256')]
    if any(digest(path)!=plan[field] for path,field in checks) or describe()['codeVersion']!=plan['codeVersion']:
        raise ValueError('frozen study inputs or code changed')
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    result={'status':'running','releaseReady':False,'planSha256':digest(plan_path),'calls':[]}
    lock=threading.Lock(); stop=threading.Event()
    snapshot(out/'results.json',result)
    command=['node','--env-file-if-exists=.env','--env-file-if-exists=.env.local','--import','tsx',str(BRIDGE)]
    try:
        with ExitStack() as stack:
            bridges={}
            for prompt in PROMPTS:
                for order in ORDERS:
                    key=f'{prompt}-{order}'
                    flags=(['--diagnostic-matched'] if prompt=='matched_exploratory' else []) + (['--diagnostic-event-first'] if order=='event_first' else [])
                    bridges[(prompt,order)]=stack.enter_context(ObsvNodeBridge(persona_index=INDEX, batch=4, concurrency=1,
                        command=command+flags, max_provider_attempts=MAX_ATTEMPTS_PER_PROCESS,
                        deadline_seconds=DEADLINE_SECONDS, audit_path=out/(key+'-attempts.jsonl'),
                        diagnostic_capture_path=out/(key+'-raw.jsonl')))
            def worker(prompt,order):
                bridge=bridges[(prompt,order)]
                for task in [t for t in tasks if (t['prompt'],t['armOrder'])==(prompt,order)]:
                    if stop.is_set(): return
                    started=datetime.now(timezone.utc).isoformat()
                    try:
                        value=bridge(plan['events'][task['event']],plan['draws'][task['draw']])
                        prov=bridge.last_provenance
                        if not prov or prov.get('diagnosticPromptVariant')!=prompt or prov.get('diagnosticArmOrder')!=order or prov.get('codeVersion')!=plan['codeVersion'] or not all(prov.get(k) for k in ('model','promptSha256')):
                            stop.set(); raise ValueError('provider provenance does not match frozen study')
                        row={**task,'status':'ok','responses':value,'provenance':prov}
                    except Exception as error:
                        row={**task,'status':'unavailable','errorType':type(error).__name__,'error':str(error)}
                        if not isinstance(error,PanelResponseUnavailable) or any(word in str(error).lower() for word in ('deadline','budget','not running','closed without','i/o failed')):
                            stop.set()
                    row.update({'startedAt':started,'finishedAt':datetime.now(timezone.utc).isoformat()})
                    with lock:
                        result['calls'].append(row)
                        snapshot(out/'results.json',result)
                        if len(result['calls'])%10==0:
                            print(f"Completed {len(result['calls'])}/80 tasks",flush=True)
            with ThreadPoolExecutor(max_workers=4) as executor:
                futures=[executor.submit(worker,p,o) for p in PROMPTS for o in ORDERS]
                for future in futures: future.result()
        result['status']='completed_exploratory_study' if len(result['calls'])==80 else 'incomplete_study'
    except Exception as error:
        result.update({'status':'incomplete_study','errorType':type(error).__name__,'error':str(error)})
        raise
    finally:
        if result['status']=='running': result['status']='incomplete_study'
        snapshot(out/'results.json',result)
        print(json.dumps({'status':result['status'],'completedTasks':len(result['calls']),
                          'output':str(out),'releaseReady':False}),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--prepare',type=Path); group.add_argument('--run',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.prepare: prepare(args.prepare)
    else:
        if not args.output: parser.error('--output is required with --run')
        run(args.run,args.output)


if __name__=='__main__': main()
