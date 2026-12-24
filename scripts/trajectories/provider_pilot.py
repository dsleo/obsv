"""Prepare or execute a strictly bounded, synthetic OBSV bridge pilot.

Without --execute this validates inputs and prints a dry-run plan. The live
mode writes sensitive inputs and outputs into a new private directory.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

from scripts.trajectories.persona_panel import ExactStateResponseCache, ObsvNodeBridge, PersonaPanel, PanelResponseUnavailable


def digest(path):
    result = sha256()
    with path.open('rb') as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def write_private(path, value):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as file:
        json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write('\n')


def attempt_count(path):
    return sum(1 for line in path.read_text().splitlines() if json.loads(line).get('type') == 'attempt_started')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', type=Path, required=True)
    parser.add_argument('--persona-index', type=Path, required=True)
    parser.add_argument('--event', type=Path, required=True, help='JSON object with title, description and occurredAt')
    parser.add_argument('--output', type=Path, required=True, help='new private directory, created only with --execute')
    parser.add_argument('--personas', type=int, default=4, choices=range(1, 5))
    parser.add_argument('--max-attempts', type=int, default=6, choices=range(1, 7))
    parser.add_argument('--deadline-seconds', type=int, default=120, choices=range(1, 181))
    parser.add_argument('--execute', action='store_true', help='make bounded provider calls')
    args = parser.parse_args()
    panel_data = json.loads(args.panel.read_text())
    index_hash = digest(args.persona_index)
    if panel_data.get('personaIndexSha256') != index_hash:
        parser.error('persona index does not match the panel provenance hash')
    event = json.loads(args.event.read_text())
    if not isinstance(event, dict) or set(event) != {'title', 'description', 'occurredAt'} or any(not isinstance(v, str) or not v.strip() for v in event.values()):
        parser.error('event must contain exactly non-empty title, description and occurredAt strings')
    states = panel_data['states']
    ids = sorted(states)[:args.personas]
    if len(ids) != args.personas:
        parser.error('panel contains fewer than the requested personas')
    original = {key: states[key] for key in ids}
    choices = panel_data['choices']
    weights = {key: 1 / len(ids) for key in ids}
    def make_panel(value):
        return PersonaPanel.create(deepcopy(value), weights, choices, weight_basis='unweighted synthetic operational pilot')
    make_panel(original)
    altered = deepcopy(original)
    candidate_keys = [key for key, value in altered[ids[0]].items() if key != 'other' and value > .001]
    if len(candidate_keys) < 2:
        parser.error('first persona needs two positive represented-choice shares')
    altered[ids[0]][candidate_keys[0]] -= .001
    altered[ids[0]][candidate_keys[1]] += .001
    make_panel(altered)
    plan = {'status': 'prepared_no_calls', 'releaseReady': False, 'panelSha256': digest(args.panel),
            'personaIndexSha256': index_hash, 'eventSha256': digest(args.event),
            'personaCount': len(ids), 'batch': len(ids), 'concurrency': 1,
            'maxProviderAttemptsIncludingRetries': args.max_attempts, 'sessionDeadlineSeconds': args.deadline_seconds,
            'plannedCalls': 'initial cache miss, independent repeat, changed-state cache miss; one cache hit and one simulated failure',
            'claimBoundary': 'Operational synthetic test only; provider-side spend limits and voter validity are separate.'}
    if not args.execute:
        print(json.dumps(plan, indent=2))
        return
    args.output.mkdir(mode=0o700, parents=False, exist_ok=False)
    audit = args.output / 'provider-attempts.jsonl'
    result = {**plan, 'status': 'incomplete', 'event': event, 'states': original, 'alteredStates': altered, 'stages': []}
    cache = ExactStateResponseCache()
    exposure = {key: 1.0 for key in ids}
    try:
        with ObsvNodeBridge(persona_index=args.persona_index, batch=len(ids), concurrency=1,
                            deadline_seconds=args.deadline_seconds, max_provider_attempts=args.max_attempts,
                            audit_path=audit) as bridge:
            def call(evt, current):
                value = bridge(evt, current)
                provenance = bridge.last_provenance or {}
                diagnostics = provenance.get('diagnostics') or []
                if (not all(provenance.get(k) for k in ('model', 'promptSha256', 'codeVersion'))
                    or not diagnostics or any(not all(d.get(k) for k in ('resolvedModel', 'promptSha256', 'requestSha256', 'responseId')) for d in diagnostics)):
                    raise RuntimeError('provider response is missing required provenance')
                result['stages'].append({'kind': 'provider_response', 'provenance': provenance, 'responses': value})
                return value
            first = make_panel(original).apply_event(event, exposure, call, cache=cache, cache_namespace='pilot-v1')
            before_hit = attempt_count(audit)
            hit = make_panel(original).apply_event(event, exposure, call, cache=cache, cache_namespace='pilot-v1')
            after_hit = attempt_count(audit)
            if hit['cachedResponsePersonaCount'] != len(ids) or before_hit != after_hit:
                raise RuntimeError('exact cache hit unexpectedly made a provider request')
            repeated = call(event, original)
            result['stages'][-1]['kind'] = 'independent_repeat'
            changed = make_panel(altered).apply_event(event, exposure, call, cache=cache, cache_namespace='pilot-v1')
            if changed['cachedResponsePersonaCount'] != 0:
                raise RuntimeError('changed panel state unexpectedly reused a cache response')
            failure_panel = make_panel(original)
            def simulated_failure(*_args):
                raise RuntimeError('simulated provider failure')
            try:
                failure_panel.apply_event(event, exposure, simulated_failure)
                raise RuntimeError('simulated provider failure was not rejected')
            except PanelResponseUnavailable:
                if failure_panel.states != original:
                    raise RuntimeError('failed response mutated panel state')
            result.update({'status': 'completed_operational_pilot', 'initialTransition': first, 'cacheHitTransition': hit,
                           'changedStateTransition': changed, 'cacheHitProviderAttempts': after_hit - before_hit,
                           'simulatedFailurePreservedState': True})
    except Exception as error:
        result['errorType'] = type(error).__name__
        result['error'] = str(error)
        raise
    finally:
        if audit.exists():
            result['providerAttempts'] = attempt_count(audit)
            result['providerAuditSha256'] = digest(audit)
        write_private(args.output / 'pilot.json', result)
        print(json.dumps({'status': result['status'], 'output': str(args.output), 'providerAttempts': result.get('providerAttempts', 0), 'releaseReady': False}))


if __name__ == '__main__':
    main()
