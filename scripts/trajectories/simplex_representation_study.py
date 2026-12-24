"""Frozen bounded comparison of matched vectors and a one-transfer representation."""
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

PRIOR = ROOT / 'data/trajectories/private-response-controls/stateful-large-controls-tehrb0ms/study.json'
METHODS = ('matched_exploratory', 'simplex_transfer_exploratory')
DRAWS = ('draw_a', 'draw_b')
EVENTS = ('neutral_birds', 'neutral_chess', 'neutral_museum', 'named_housing', 'named_school')
ATTEMPTS_PER_PROCESS = 13
DEADLINE = 360


def tasks():
    value=[{'method':m,'draw':d,'event':e,'repetition':r} for m in METHODS for d in DRAWS for e in EVENTS for r in (1,2)]
    random.Random('simplex-comparison-order-v1').shuffle(value)
    return value


def prepare(out):
    panel=json.loads(PANEL.read_text()); prior=json.loads(PRIOR.read_text()); index_hash=digest(INDEX)
    if index_hash!=panel['personaIndexSha256']: raise ValueError('panel and persona-index hashes differ')
    excluded=set(sorted(panel['states'])[:4]) | set(prior['draws']['draw_a']) | set(prior['draws']['draw_b'])
    available=sorted(set(panel['states'])-excluded)
    selected=random.Random('simplex-comparison-personas-v1').sample(available,8)
    draws={'draw_a':{k:panel['states'][k] for k in selected[:4]},'draw_b':{k:panel['states'][k] for k in selected[4:]}}
    descriptions={
      'neutral_birds':('Observation fictive de nature','Une association locale observe une migration d’oiseaux dans une réserve naturelle ; aucun candidat ni enjeu électoral n’est mentionné. Cette observation est entièrement hypothétique.'),
      'neutral_chess':('Annonce fictive d’échecs','Un club amateur d’échecs modifie la date d’un tournoi local, sans lien avec les candidats ni la campagne. Cette annonce est entièrement hypothétique.'),
      'neutral_museum':('Annonce fictive de musée','Un musée municipal prolonge temporairement une exposition de céramique, sans lien avec les candidats ni les enjeux électoraux. Cette annonce est entièrement hypothétique.'),
      'named_housing':('Propositions hypothétiques sur le logement','Dans une campagne entièrement hypothétique, Édouard Philippe propose une aide à la rénovation énergétique des logements ; Jean-Luc Mélenchon conteste publiquement son financement et propose une autre approche. Les deux restent candidats. Selon leurs priorités, les électeurs peuvent réagir ou ne pas changer d’avis.'),
      'named_school':('Échange hypothétique sur les écoles','Dans une campagne entièrement hypothétique, Marine Le Pen propose un programme pour les repas dans les écoles rurales ; Gabriel Attal présente une approche alternative. Les deux restent candidats. Selon leurs priorités, les électeurs peuvent réagir ou ne pas changer d’avis.'),
    }
    events={k:{'title':v[0],'description':v[1],'occurredAt':'2026-12-17'} for k,v in descriptions.items()}
    code=describe()
    plan={'schemaVersion':1,'status':'frozen_exploratory_design','releaseReady':False,'createdAt':datetime.now(timezone.utc).isoformat(),
      'panelSha256':digest(PANEL),'personaIndexSha256':index_hash,'priorStudySha256':digest(PRIOR),
      'scriptSha256':digest(Path(__file__)),'pythonBridgeSha256':digest(ROOT/'scripts/trajectories/persona_panel.py'),
      'pythonPilotSha256':digest(ROOT/'scripts/trajectories/provider_pilot.py'),
      'codeVersion':code['codeVersion'],'draws':draws,'events':events,'tasks':tasks(),'batch':4,'concurrency':4,
      'attemptLimitPerProcess':ATTEMPTS_PER_PROCESS,'maxAttemptsTotal':4*ATTEMPTS_PER_PROCESS,'bridgeDeadlineSeconds':DEADLINE,
      'representation':'One represented-choice source, one destination and fraction in [0,1] of source mass; other fixed. Zero fraction or same source/destination yields identity. This cannot express general multi-way shifts.',
      'tolerances':{'basis':'provisional descriptive diagnostic flags, not release or voter-validity criteria',
        'unit':'percentage points of mean persona total variation in represented-choice space',
        'neutralCellMeanTvPp':.1,'repeatCellMeanTvPp':.1,
        'cellDefinition':'one method x event x draw; mean across two calls and four personas; repeat compares matched personas across the two calls'},
      'analysis':'Report every call and cell; provider failures, malformed and invalid responses, raw and reconstructed simplex residuals, unchanged and neutral responses, repeat differences, target changes, attempt and token provenance. Compare methods descriptively; do not treat constructed baseline as a provider no-event arm or use this as voter validation.'}
    write_private(out,plan)
    print(json.dumps({'status':'prepared_no_calls','plan':str(out),'taskCount':len(plan['tasks']),'maxProviderAttempts':plan['maxAttemptsTotal'],'releaseReady':False}),flush=True)


def run(plan_path,out):
    plan=json.loads(plan_path.read_text()); planned=plan.get('tasks',[])
    canon=lambda x:(x['method'],x['draw'],x['event'],x['repetition'])
    prior=json.loads(PRIOR.read_text()); excluded=set(prior['draws']['draw_a'])|set(prior['draws']['draw_b'])|set(sorted(json.loads(PANEL.read_text())['states'])[:4])
    if (plan.get('status')!='frozen_exploratory_design' or len(planned)!=40 or {canon(x) for x in planned}!={canon(x) for x in tasks()}
       or plan.get('maxAttemptsTotal')!=52 or plan.get('attemptLimitPerProcess')!=ATTEMPTS_PER_PROCESS or plan.get('bridgeDeadlineSeconds')!=DEADLINE
       or plan.get('batch')!=4 or plan.get('concurrency')!=4 or set(plan.get('draws',{}))!=set(DRAWS)
       or any(len(plan['draws'][d])!=4 for d in DRAWS) or set(plan['draws']['draw_a'])&set(plan['draws']['draw_b'])
       or any(set(plan['draws'][d])&excluded for d in DRAWS)):
        raise ValueError('unexpected or unsafe frozen study design')
    checks=[(PANEL,'panelSha256'),(INDEX,'personaIndexSha256'),(PRIOR,'priorStudySha256'),(Path(__file__),'scriptSha256'),
            (ROOT/'scripts/trajectories/persona_panel.py','pythonBridgeSha256'),(ROOT/'scripts/trajectories/provider_pilot.py','pythonPilotSha256')]
    if any(digest(path)!=plan[key] for path,key in checks) or describe()['codeVersion']!=plan['codeVersion']:
        raise ValueError('frozen study inputs or code changed')
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    result={'status':'running','releaseReady':False,'planSha256':digest(plan_path),'calls':[]}; lock=threading.Lock(); stop=threading.Event()
    snapshot(out/'results.json',result)
    command=['node','--env-file-if-exists=.env','--env-file-if-exists=.env.local','--import','tsx',str(BRIDGE)]
    try:
        with ExitStack() as stack:
            bridges={}
            for method in METHODS:
                for draw in DRAWS:
                    key=f'{method}-{draw}'; flags=['--diagnostic-simplex'] if method=='simplex_transfer_exploratory' else ['--diagnostic-matched']
                    bridges[(method,draw)]=stack.enter_context(ObsvNodeBridge(persona_index=INDEX,batch=4,concurrency=1,command=command+flags,
                      max_provider_attempts=ATTEMPTS_PER_PROCESS,deadline_seconds=DEADLINE,audit_path=out/(key+'-attempts.jsonl'),diagnostic_capture_path=out/(key+'-raw.jsonl')))
            def worker(method,draw):
                bridge=bridges[(method,draw)]
                for task in [t for t in planned if (t['method'],t['draw'])==(method,draw)]:
                    if stop.is_set(): return
                    start=datetime.now(timezone.utc).isoformat()
                    try:
                        value=bridge(plan['events'][task['event']],plan['draws'][draw]); prov=bridge.last_provenance
                        expected_order='constructed_baseline' if method=='simplex_transfer_exploratory' else 'control_first'
                        if not prov or prov.get('diagnosticPromptVariant')!=method or prov.get('diagnosticArmOrder')!=expected_order or prov.get('codeVersion')!=plan['codeVersion'] or not all(prov.get(k) for k in ('model','promptSha256')):
                            stop.set(); raise ValueError('provider provenance does not match frozen study')
                        row={**task,'status':'ok','responses':value,'provenance':prov}
                    except Exception as error:
                        row={**task,'status':'unavailable','errorType':type(error).__name__,'error':str(error)}
                        if not isinstance(error,PanelResponseUnavailable) or any(x in str(error).lower() for x in ('deadline','budget','not running','closed without','i/o failed')): stop.set()
                    row.update({'startedAt':start,'finishedAt':datetime.now(timezone.utc).isoformat()})
                    with lock:
                        result['calls'].append(row); snapshot(out/'results.json',result)
                        if len(result['calls'])%10==0: print(f"Completed {len(result['calls'])}/40 tasks",flush=True)
            with ThreadPoolExecutor(max_workers=4) as executor:
                futures=[executor.submit(worker,m,d) for m in METHODS for d in DRAWS]
                for future in futures: future.result()
        result['status']='completed_exploratory_study' if len(result['calls'])==40 else 'incomplete_study'
    except Exception as error:
        result.update({'status':'incomplete_study','errorType':type(error).__name__,'error':str(error)}); raise
    finally:
        if result['status']=='running': result['status']='incomplete_study'
        snapshot(out/'results.json',result)
        print(json.dumps({'status':result['status'],'completedTasks':len(result['calls']),'output':str(out),'releaseReady':False}),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--prepare',type=Path);g.add_argument('--run',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.prepare: prepare(a.prepare)
    else:
        if not a.output: p.error('--output is required with --run')
        run(a.run,a.output)


if __name__=='__main__': main()
