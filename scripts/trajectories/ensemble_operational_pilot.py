"""Frozen, bounded live operations pilot for the synthetic three-call ensemble."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from scripts.trajectories.investigate_stateful_responses import ROOT, INDEX, BRIDGE, describe
from scripts.trajectories.persona_panel import ObsvNodeBridge
from scripts.trajectories.provider_pilot import digest, write_private
from scripts.trajectories.experimental_simplex_ensemble import ExperimentalSimplexEnsembleResponder

SOURCE=ROOT/'data/trajectories/private-response-controls/simplex-stability-hmn7l1xx/study.json'


def prepare(out):
    source=json.loads(SOURCE.read_text()); code=describe()
    plan={'schemaVersion':1,'status':'frozen_synthetic_operational_pilot','releaseReady':False,
      'createdAt':datetime.now(timezone.utc).isoformat(),'sourcePlanSha256':digest(SOURCE),'personaIndexSha256':digest(INDEX),
      'scriptSha256':digest(Path(__file__)),'wrapperSha256':digest(ROOT/'scripts/trajectories/experimental_simplex_ensemble.py'),
      'ensembleSha256':digest(ROOT/'scripts/trajectories/simplex_ensemble.py'),'bridgeSha256':digest(ROOT/'scripts/trajectories/persona_panel.py'),
      'codeVersion':code['codeVersion'],'event':source['events']['named_care'],'states':source['draws']['draw_a'],
      'batch':4,'concurrency':1,'ensembleSize':3,'attemptLimit':6,'deadlineSeconds':120,
      'boundary':'Synthetic operations only; no human voter data or accuracy claim. Provider-side spend is not capped.'}
    if plan['personaIndexSha256']!=source['personaIndexSha256']:raise ValueError('persona index differs from source plan')
    write_private(out,plan)
    print(json.dumps({'status':'prepared_no_calls','plan':str(out),'maxAttempts':6,'deadlineSeconds':120,'releaseReady':False}),flush=True)


def run(plan_path,out):
    plan=json.loads(plan_path.read_text())
    if (plan.get('status')!='frozen_synthetic_operational_pilot' or plan.get('attemptLimit')!=6 or plan.get('deadlineSeconds')!=120
      or plan.get('ensembleSize')!=3 or plan.get('batch')!=4 or plan.get('concurrency')!=1 or len(plan.get('states',{}))!=4):
        raise ValueError('unexpected or unsafe pilot plan')
    checks=[(SOURCE,'sourcePlanSha256'),(INDEX,'personaIndexSha256'),(Path(__file__),'scriptSha256'),
      (ROOT/'scripts/trajectories/experimental_simplex_ensemble.py','wrapperSha256'),(ROOT/'scripts/trajectories/simplex_ensemble.py','ensembleSha256'),
      (ROOT/'scripts/trajectories/persona_panel.py','bridgeSha256')]
    if any(digest(path)!=plan[key] for path,key in checks) or describe()['codeVersion']!=plan['codeVersion']:
        raise ValueError('frozen pilot inputs or code changed')
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    result={'status':'incomplete','releaseReady':False,'planSha256':digest(plan_path)}
    cmd=['node','--env-file-if-exists=.env','--env-file-if-exists=.env.local','--import','tsx',str(BRIDGE),'--diagnostic-simplex']
    started=time.monotonic();result['startedAt']=datetime.now(timezone.utc).isoformat()
    try:
        with ObsvNodeBridge(persona_index=INDEX,batch=4,concurrency=1,command=cmd,max_provider_attempts=6,
            deadline_seconds=120,audit_path=out/'attempts.jsonl',diagnostic_capture_path=out/'raw.jsonl') as bridge:
            responder=ExperimentalSimplexEnsembleResponder(bridge)
            before_call=time.monotonic()
            value=responder(plan['event'],plan['states'])
            result.update({'status':'completed_operational_pilot','response':value,'provenance':responder.last_provenance,
                           'responderWallSeconds':time.monotonic()-before_call})
    except Exception as error:
        result.update({'errorType':type(error).__name__,'error':str(error)});raise
    finally:
        result['finishedAt']=datetime.now(timezone.utc).isoformat();result['sessionWallSeconds']=time.monotonic()-started
        for name in ('attempts.jsonl','raw.jsonl'):
            path=out/name
            if path.exists():result[name+'Sha256']=digest(path)
        write_private(out/'result.json',result)
        print(json.dumps({'status':result['status'],'output':str(out),'sessionWallSeconds':result['sessionWallSeconds'],'releaseReady':False}),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--prepare',type=Path);g.add_argument('--run',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    else:
        if not a.output:p.error('--output is required with --run')
        run(a.run,a.output)


if __name__=='__main__':main()
