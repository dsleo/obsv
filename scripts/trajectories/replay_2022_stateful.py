"""Continuous synthetic 2022 panel replay. Identity mode is a pipeline control."""
import argparse
import json
import math
import os
import hashlib
import subprocess
from datetime import date
from pathlib import Path

from .backtest_2022_events import ABSTENTION, INDEX, POLLS, ROOT, ROSTER, load_propensities, slug, valid_points
from .calibrate_persona_baselines import calibrate
from .persona_panel import ObsvNodeBridge
from .response_cache import CachedResponder

ENV_KEYS = ('OPENAI_MODEL', 'ANALYZE_BASELINE', 'ANALYZE_PERSONA', 'OBSV_DROP_PANEL_ZERO_CHOICES', 'RADAR_PROMPT_VARIANT', 'RADAR_PERSONA_INDEX')


def replay(events, polls, states, weights, respond, reach=1.0, exposure_seed=2022, withdrawals=None, gain=1.0):
    if not math.isfinite(reach) or not 0 <= reach <= 1:
        raise ValueError('reach must be between zero and one')
    if not math.isfinite(gain) or not 0 <= gain <= 1:
        raise ValueError('gain must be between zero and one')
    withdrawals = withdrawals or []
    if not isinstance(withdrawals, list): raise ValueError('withdrawals must be a list')
    seen = set()
    for item in withdrawals:
        if not isinstance(item, dict) or set(item) not in ({'date', 'candidate'}, {'date', 'candidate', 'transfer'}): raise ValueError('invalid withdrawal')
        date.fromisoformat(item['date'])
        if item['candidate'] in seen or any(item['candidate'] not in v or item['candidate'] == 'abstention' or 'abstention' not in v for v in states.values()):
            raise ValueError('duplicate or invalid withdrawal candidate')
        seen.add(item['candidate'])
    withdrawals = sorted(withdrawals, key=lambda item: item['date'])
    previously_withdrawn = set()
    for item in withdrawals:
        candidate = item['candidate']
        transfer = item.get('transfer', {'abstention': 1.0})
        if not isinstance(transfer, dict) or not transfer or any(
            target == candidate or target in previously_withdrawn or any(target not in v for v in states.values())
            or type(weight) not in (int, float) or not math.isfinite(weight) or weight < 0
            for target, weight in transfer.items()
        ) or abs(sum(transfer.values()) - 1.0) > 1e-9:
            raise ValueError('invalid withdrawal transfer distribution')
        previously_withdrawn.add(candidate)
    withdrawn = set()
    def apply_withdrawals(day):
        nonlocal states
        for item in withdrawals:
            if item['date'] <= day: withdrawn.add(item['candidate'])
        states = {person: enforce(vector) for person, vector in states.items()}
    def enforce(vector):
        vector = dict(vector)
        for item in withdrawals:
            candidate = item['candidate']
            if candidate not in withdrawn: continue
            mass = vector[candidate]
            vector[candidate] = 0.0
            for target, weight in item.get('transfer', {'abstention': 1.0}).items():
                vector[target] += mass * weight
        return vector
    events = sorted((e for e in events if e.get('source') != 'control'), key=lambda e: e['date'])
    polls = sorted(polls, key=lambda p: p['d'])
    baseline = valid_points(states, weights)
    cursor, scores, trace = 0, [], []
    for poll in polls:
        while cursor < len(events) and events[cursor]['date'] < poll['d']:
            event = events[cursor]
            apply_withdrawals(event['date'])
            updated = respond({'title': event['title'], 'description': event['description'], 'occurredAt': event['date'], 'inactiveChoices': sorted(withdrawn)}, states) if reach and gain else states
            if set(updated) != set(states):
                raise ValueError('response personas do not match panel')
            for person, vector in updated.items():
                if set(vector) != set(states[person]) or any(not math.isfinite(x) or x < 0 for x in vector.values()) or abs(sum(vector.values()) - 1) > 1e-6:
                    raise ValueError('invalid response simplex')
            selected = {person for person in states if int.from_bytes(hashlib.sha256(json.dumps([exposure_seed, event['date'], event['title'], person], ensure_ascii=False).encode()).digest()[:8], 'big') / 2**64 < reach}
            states = {person: enforce((updated[person] if gain == 1 else {choice: states[person][choice] + gain * (updated[person][choice] - states[person][choice]) for choice in states[person]}) if person in selected else states[person]) for person in states}
            trace.append({'date': event['date'], 'title': event['title'], 'shares': valid_points(states, weights), 'exposedPersonas': len(selected), 'withdrawn': sorted(withdrawn)})
            cursor += 1
        # A same-day withdrawal is not applied to that day's poll because the
        # archive has no intraday ordering. It precedes same-day events.
        from datetime import timedelta
        apply_withdrawals((date.fromisoformat(poll['d']) - timedelta(days=1)).isoformat())
        if not set(ROSTER) <= set(poll['s']):
            continue
        total = sum(poll['s'][c] for c in ROSTER)
        if total <= 0:
            continue
        actual = {slug(c): 100 * poll['s'][c] / total for c in ROSTER}
        current = valid_points(states, weights)
        mse = lambda prediction: sum((prediction[k] - actual[k])**2 for k in actual) / len(actual)
        scores.append({'date': poll['d'], 'pollster': poll['i'], 'eventsApplied': cursor, 'replayMSE': mse(current), 'noChangeMSE': mse(baseline)})
    if not scores:
        raise ValueError('no compatible polls')
    return {'mode': 'stateful_panel', 'reach': reach, 'impactGain': gain, 'exposureSeed': exposure_seed, 'withdrawalAssumptions': withdrawals, 'eventsApplied': cursor, 'eventTrace': trace, 'polls': len(scores), 'meanPollMSE': {k: sum(s[k] for s in scores)/len(scores) for k in ('replayMSE', 'noChangeMSE')}, 'pollScores': scores, 'limitations': 'Synthetic retrospective replay. Exposure is independently hashed per persona and event; gain scales response changes; withdrawal mass follows assumed transfer distributions (default abstention) and cannot return. Withdrawal precedes events on the same day and affects only later-dated polls. These are assumptions, not measured behavior. Poll dates lack fieldwork and publication times. Provider may know historical outcomes.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--panel', type=Path, default=ROOT / 'data/trajectories/persona-panel/explorer-panel-200-v1.json')
    p.add_argument('--propensities', type=Path, default=ROOT / 'data/trajectories/historical/backtest-2022-v5/panel-2022-propensities.json')
    p.add_argument('--events', type=Path, default=ROOT / 'data/trajectories/historical/backtest-2022/events-2022-v5.json')
    p.add_argument('--polls', type=Path, default=POLLS)
    p.add_argument('--mode', choices=['identity', 'online', 'cache-only'], default='identity')
    p.add_argument('--cache-dir', type=Path, help='exact-input response cache; required for cache-only')
    p.add_argument('--max-attempts', type=int, help='required maximum provider attempts for online runs')
    p.add_argument('--deadline-seconds', type=float, default=3600)
    p.add_argument('--audit-path', type=Path, help='new provider-attempt audit file (online only)')
    p.add_argument('--max-events', type=int, help='use the first N chronological events for a bounded pilot')
    p.add_argument('--score-through', type=date.fromisoformat, help='score polls no later than this date; useful for a partial cached path')
    p.add_argument('--reach', type=float, default=1.0, help='assumed independent persona exposure probability')
    p.add_argument('--impact-gain', type=float, default=1.0, help='scale response change (0–1); 0.5 is an exploratory calibration')
    p.add_argument('--exposure-seed', type=int, default=2022)
    p.add_argument('--withdrawals', type=Path, help='JSON array of {date,candidate,transfer?}; transfer maps choice slugs to weights and defaults to abstention')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists(): p.error('output already exists')
    if a.mode == 'cache-only' and a.cache_dir is None: p.error('cache-only mode requires --cache-dir')
    if a.mode == 'identity' and a.cache_dir is not None: p.error('identity mode does not use a provider cache')
    if (a.mode == 'online' and (a.max_attempts is None or a.audit_path is None)):
        p.error('online mode requires --max-attempts and --audit-path')
    if (a.max_attempts is not None and a.max_attempts < 1) or not math.isfinite(a.deadline_seconds) or a.deadline_seconds <= 0:
        p.error('max attempts and deadline must be positive')
    if a.max_events is not None and a.max_events < 1: p.error('max events must be positive')
    if not math.isfinite(a.reach) or not 0 <= a.reach <= 1: p.error('reach must be between zero and one')
    if not math.isfinite(a.impact_gain) or not 0 <= a.impact_gain <= 1: p.error('impact gain must be between zero and one')
    withdrawals = json.loads(a.withdrawals.read_text()) if a.withdrawals else []
    events = json.loads(a.events.read_text()); polls = json.loads(a.polls.read_text())['sondages']
    events = sorted(events, key=lambda event: event['date'])
    if a.max_events is not None and a.score_through is not None and len(events) > a.max_events and a.score_through > date.fromisoformat(events[a.max_events]['date']):
        p.error('score-through cannot be later than the first omitted event')
    if a.max_events is not None: events = events[:a.max_events]
    eligible = sorted((x for x in polls if x['d'] < min(e['date'] for e in events) and set(ROSTER) <= set(x['s'])), key=lambda x:x['d'])
    if not eligible: raise ValueError('no compatible initial poll')
    initial = eligible[-1]; weights = json.loads(a.panel.read_text())['weights']; ids = sorted(weights)
    propensity = load_propensities(ids, a.propensities)
    total = sum(initial['s'][c] for c in ROSTER)
    target = {slug(c): (1-ABSTENTION)*initial['s'][c]/total for c in ROSTER} | {'abstention': ABSTENTION}
    fitted = calibrate([propensity[k] for k in ids], [weights[k] for k in ids], target, tolerance=1e-9)['baselines']
    states = {k: {**v, 'other': 0.0} for k,v in zip(ids,fitted)}
    bridge = None
    try:
        cached = None
        responder = lambda event, current: current
        if a.cache_dir:
            describe = ['node', '--env-file-if-exists=.env', '--env-file-if-exists=.env.local', '--import', 'tsx', str(ROOT / 'scripts/trajectories/obsv-panel-bridge.ts'), '--describe-code']
            code = json.loads(subprocess.check_output(describe, cwd=ROOT, text=True))
            roster_path = ROOT / 'data/trajectories/historical/backtest-2022-v5/roster-2022.json'
            def filehash(path): return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            settings = {'codeVersion': code['codeVersion'], 'promptSha256': code['promptSha256'],
                        'personaIndexSha256': filehash(INDEX), 'rosterSha256': filehash(roster_path),
                        'environment': {key: os.environ.get(key) for key in ENV_KEYS},
                        'envFileSha256': {name: filehash(ROOT / name) for name in ('.env', '.env.local')},
                        'mode': 'diagnostic-simplex', 'batch': 4, 'concurrency': 4, 'localContextElections': ''}
        if a.mode == 'online':
            os.environ['OBSV_ROSTER_JSON'] = str(ROOT / 'data/trajectories/historical/backtest-2022-v5/roster-2022.json')
            os.environ['OBSV_LOCAL_CONTEXT_ELECTIONS'] = ''
            bridge = ObsvNodeBridge(persona_index=INDEX, command=['node','--env-file-if-exists=.env','--env-file-if-exists=.env.local','--import','tsx',str(ROOT / 'scripts/trajectories/obsv-panel-bridge.ts'),'--diagnostic-simplex'], max_provider_attempts=a.max_attempts, deadline_seconds=a.deadline_seconds, audit_path=a.audit_path)
            responder = bridge
        if a.cache_dir:
            cached = CachedResponder(a.cache_dir, settings, bridge)
            responder = cached
        replay_polls = [x for x in polls if x['d'] > initial['d'] and (a.score_through is None or date.fromisoformat(x['d']) <= a.score_through)]
        result = replay(events, replay_polls, states, weights, responder, a.reach, a.exposure_seed, withdrawals, a.impact_gain)
        result.update({'responseMode': a.mode, 'baselineDate': initial['d'], 'maxEvents': a.max_events, 'scoreThrough': a.score_through.isoformat() if a.score_through else None, 'providerAttemptLimit': a.max_attempts, 'providerAuditPath': str(a.audit_path) if a.audit_path else None,
                       'inputSha256': {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in [('panel', a.panel), ('propensities', a.propensities), ('events', a.events), ('polls', a.polls)]}})
        if cached: result['cache'] = {'hits': cached.hits, 'misses': cached.misses, 'settingsSha256': hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()}
        with a.output.open('x') as out: json.dump(result, out, ensure_ascii=False, indent=2)
    finally:
        if bridge: bridge.close()


if __name__ == '__main__': main()
