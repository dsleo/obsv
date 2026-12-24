"""Frozen bounded six-repeat simplex stability study; never opens release gate."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import threading

from scripts.trajectories.investigate_stateful_responses import ROOT, PANEL, INDEX, BRIDGE, describe
from scripts.trajectories.persona_panel import ObsvNodeBridge, PanelResponseUnavailable
from scripts.trajectories.provider_pilot import digest, write_private
from scripts.trajectories.stateful_control_study import snapshot

PRIOR_CONTROL = ROOT/'data/trajectories/private-response-controls/stateful-large-controls-tehrb0ms/study.json'
PRIOR_SIMPLEX = ROOT/'data/trajectories/private-response-controls/simplex-comparison-elxpq34g/study.json'
DRAWS=('draw_a','draw_b')
EVENTS=('neutral_astronomy','neutral_choir','named_care','named_water')
MAX_ATTEMPTS=15
DEADLINE=480


def tasks():
    value=[{'draw':d,'event':e,'repetition':r} for d in DRAWS for e in EVENTS for r in range(1,7)]
    random.Random('simplex-stability-order-v1').shuffle(value)
    return value


def category(event): return 'neutral' if event.startswith('neutral_') else 'named'


def prepare(out):
    panel=json.loads(PANEL.read_text()); control=json.loads(PRIOR_CONTROL.read_text()); prior=json.loads(PRIOR_SIMPLEX.read_text())
    index_hash=digest(INDEX)
    if index_hash!=panel['personaIndexSha256']: raise ValueError('panel and persona-index hashes differ')
    excluded=set(sorted(panel['states'])[:4])
    for plan in (control,prior):
        for draw in DRAWS: excluded.update(plan['draws'][draw])
    selected=random.Random('simplex-stability-personas-v1').sample(sorted(set(panel['states'])-excluded),8)
    draws={'draw_a':{k:panel['states'][k] for k in selected[:4]},'draw_b':{k:panel['states'][k] for k in selected[4:]}}
    descriptions={
      'neutral_astronomy':('Annonce fictive d’astronomie','Un club amateur d’astronomie change la date d’une observation publique, sans lien avec les candidats ni les enjeux électoraux. Cette annonce est entièrement hypothétique.'),
      'neutral_choir':('Annonce fictive de chorale','Une chorale associative change son lieu de répétition pour une semaine, sans lien avec les candidats ni la campagne. Cette annonce est entièrement hypothétique.'),
      'named_care':('Échange hypothétique sur les soins','Dans une campagne entièrement hypothétique, Jean-Luc Mélenchon propose un mode de financement pour les soins aux personnes âgées ; Gabriel Attal présente une approche différente. Les deux restent candidats. Selon leurs priorités, les électeurs peuvent réagir ou ne pas changer d’avis.'),
      'named_water':('Propositions hypothétiques sur l’eau','Dans une campagne entièrement hypothétique, Marine Le Pen et Édouard Philippe présentent des approches différentes pour la gestion de l’eau pendant les sécheresses. Les deux restent candidats. Selon leurs priorités, les électeurs peuvent réagir ou ne pas changer d’avis.'),
    }
    events={k:{'title':v[0],'description':v[1],'occurredAt':'2026-12-17'} for k,v in descriptions.items()}
    code=describe()
    plan={'schemaVersion':1,'status':'frozen_exploratory_design','releaseReady':False,'createdAt':datetime.now(timezone.utc).isoformat(),
      'panelSha256':digest(PANEL),'personaIndexSha256':index_hash,'priorControlSha256':digest(PRIOR_CONTROL),'priorSimplexSha256':digest(PRIOR_SIMPLEX),
      'scriptSha256':digest(Path(__file__)),'ensembleSha256':digest(ROOT/'scripts/trajectories/simplex_ensemble.py'),
      'pythonBridgeSha256':digest(ROOT/'scripts/trajectories/persona_panel.py'),'pythonPilotSha256':digest(ROOT/'scripts/trajectories/provider_pilot.py'),
      'codeVersion':code['codeVersion'],'draws':draws,'events':events,'tasks':tasks(),'batch':4,'concurrency':4,
      'attemptLimitPerProcess':MAX_ATTEMPTS,'maxAttemptsTotal':4*MAX_ATTEMPTS,'bridgeDeadlineSeconds':DEADLINE,
      'comparison':{'singleReplicates':[1,4],'ensembleGroups':[[1,2,3],[4,5,6]],'ensembleSize':3,'incompletePolicy':'require all six successful responses for paired comparison; otherwise cell unavailable',
        'estimand':'mean persona total variation between repeated single calls vs between two disjoint three-call averages; represented-choice space, percentage points',
        'neutralMovementFlagPp':0.1,'repeatVariationFlagPp':0.1,'toleranceBoundary':'provisional descriptive diagnostic flags only, not release or voter-validity criteria'},
      'analysis':'Report all cells, per-call failures, paired single vs ensemble repeat TV, neutral movements, valid response invariants and cost. No reruns to select favorable results; no selection on signs or claims of predictive accuracy.'}
    write_private(out,plan)
    print(json.dumps({'status':'prepared_no_calls','plan':str(out),'taskCount':len(plan['tasks']),'maxProviderAttempts':plan['maxAttemptsTotal'],'releaseReady':False}),flush=True)


def run(plan_path,out):
    plan=json.loads(plan_path.read_text()); planned=plan.get('tasks',[])
    canon=lambda x:(x['draw'],x['event'],x['repetition'])
    if (plan.get('status')!='frozen_exploratory_design' or len(planned)!=48 or {canon(x) for x in planned}!={canon(x) for x in tasks()}
       or plan.get('maxAttemptsTotal')!=60 or plan.get('attemptLimitPerProcess')!=MAX_ATTEMPTS or plan.get('bridgeDeadlineSeconds')!=DEADLINE
       or plan.get('batch')!=4 or plan.get('concurrency')!=4 or set(plan.get('draws',{}))!=set(DRAWS)
       or any(len(plan['draws'][d])!=4 for d in DRAWS) or set(plan['draws']['draw_a'])&set(plan['draws']['draw_b'])
       or plan.get('comparison',{}).get('ensembleGroups')!=[[1,2,3],[4,5,6]] or plan['comparison'].get('singleReplicates')!=[1,4]):
        raise ValueError('unexpected or unsafe frozen study design')
    panel=json.loads(PANEL.read_text()); excluded=set(sorted(panel['states'])[:4])
    for prior in (json.loads(PRIOR_CONTROL.read_text()),json.loads(PRIOR_SIMPLEX.read_text())):
        for draw in DRAWS: excluded.update(prior['draws'][draw])
    if any(set(plan['draws'][d])&excluded for d in DRAWS): raise ValueError('study personas overlap excluded earlier stateful studies')
    checks=[(PANEL,'panelSha256'),(INDEX,'personaIndexSha256'),(PRIOR_CONTROL,'priorControlSha256'),(PRIOR_SIMPLEX,'priorSimplexSha256'),
      (Path(__file__),'scriptSha256'),(ROOT/'scripts/trajectories/simplex_ensemble.py','ensembleSha256'),
      (ROOT/'scripts/trajectories/persona_panel.py','pythonBridgeSha256'),(ROOT/'scripts/trajectories/provider_pilot.py','pythonPilotSha256')]
    if any(digest(path)!=plan[key] for path,key in checks) or describe()['codeVersion']!=plan['codeVersion']:
        raise ValueError('frozen study inputs or code changed')
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    result={'status':'running','releaseReady':False,'planSha256':digest(plan_path),'calls':[]}; lock=threading.Lock(); stop=threading.Event()
    snapshot(out/'results.json',result)
    command=['node','--env-file-if-exists=.env','--env-file-if-exists=.env.local','--import','tsx',str(BRIDGE),'--diagnostic-simplex']
    try:
        with ExitStack() as stack:
            bridges={}
            for draw in DRAWS:
                for cat in ('neutral','named'):
                    key=f'{draw}-{cat}'
                    bridges[(draw,cat)]=stack.enter_context(ObsvNodeBridge(persona_index=INDEX,batch=4,concurrency=1,command=command,
                      max_provider_attempts=MAX_ATTEMPTS,deadline_seconds=DEADLINE,audit_path=out/(key+'-attempts.jsonl'),diagnostic_capture_path=out/(key+'-raw.jsonl')))
            def worker(draw,cat):
                bridge=bridges[(draw,cat)]
                for task in [t for t in planned if t['draw']==draw and category(t['event'])==cat]:
                    if stop.is_set(): return
                    start=datetime.now(timezone.utc).isoformat()
                    try:
                        value=bridge(plan['events'][task['event']],plan['draws'][draw]);prov=bridge.last_provenance
                        if not prov or prov.get('diagnosticPromptVariant')!='simplex_transfer_exploratory' or prov.get('diagnosticArmOrder')!='constructed_baseline' or prov.get('codeVersion')!=plan['codeVersion'] or not all(prov.get(k) for k in ('model','promptSha256')):
                            stop.set();raise ValueError('provider provenance does not match frozen study')
                        row={**task,'status':'ok','responses':value,'provenance':prov}
                    except Exception as error:
                        row={**task,'status':'unavailable','errorType':type(error).__name__,'error':str(error)}
                        if not isinstance(error,PanelResponseUnavailable) or any(x in str(error).lower() for x in ('deadline','budget','not running','closed without','i/o failed')): stop.set()
                    row.update({'startedAt':start,'finishedAt':datetime.now(timezone.utc).isoformat()})
                    with lock:
                        result['calls'].append(row);snapshot(out/'results.json',result)
                        if len(result['calls'])%12==0:print(f"Completed {len(result['calls'])}/48 calls",flush=True)
            with ThreadPoolExecutor(max_workers=4) as executor:
                futures=[executor.submit(worker,d,c) for d in DRAWS for c in ('neutral','named')]
                for future in futures: future.result()
        result['status']='completed_exploratory_study' if len(result['calls'])==48 else 'incomplete_study'
    except Exception as error:
        result.update({'status':'incomplete_study','errorType':type(error).__name__,'error':str(error)});raise
    finally:
        if result['status']=='running':result['status']='incomplete_study'
        snapshot(out/'results.json',result)
        print(json.dumps({'status':result['status'],'completedTasks':len(result['calls']),'output':str(out),'releaseReady':False}),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--prepare',type=Path);g.add_argument('--run',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    else:
        if not a.output:p.error('--output is required with --run')
        run(a.run,a.output)


if __name__=='__main__':main()
