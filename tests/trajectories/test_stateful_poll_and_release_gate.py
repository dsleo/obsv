import copy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.trajectories.coupled_demo import run_coupled_demo
from scripts.trajectories.coupled_simulation import _hash_json
from scripts.trajectories.evaluate_stateful_poll import evaluate
from scripts.trajectories.persona_panel import PersonaPanel
from scripts.trajectories.prospective_poll_preflight import REQUIRED_CODE_FILES, ROOT
from scripts.trajectories.release_gate import current_release_gate


class StatefulPollEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        baseline_path = ROOT / 'data/trajectories/impact-library/registered-baseline-2027-v1.json'
        baseline = json.loads(baseline_path.read_text())
        shares = baseline['shares']
        panel = PersonaPanel.create({'p': shares}, {'p': 1.0}, tuple(shares), expected_shares=shares, weight_basis='fixture')
        def respond(_event, states):
            return {k: dict(v) for k, v in states.items()}
        respond.last_provenance = {'model': 'fixture-model', 'promptSha256': 'prompt', 'codeVersion': 'code'}
        # A 2-week horizon cannot admit planned context under the share cap (it yields an empty path); disable it.
        with patch("scripts.trajectories.policy_2027.UNTARGETED_CONTEXT_SHARE_CAP", 1.0):
            pair = run_coupled_demo(seed=2027, weeks=2, baseline_path=baseline_path, policy_2027=True,
                                    compare_zero=True, persona_panel=panel,
                                    panel_exposure_policy=lambda _e, _p: {'p': 1.0}, panel_response=respond)
        self.runs = (pair['selected'], pair['zeroPersuasion'])
        for run in self.runs:
            for event, row in zip(run['eventPath'], run['eventTrace']):
                event['eventDate'] = row['eventDate'] = '2026-12-17'
                transition = row['response']['transition']
                if transition.get('kind') == 'persona_panel_update':
                    transition['exposurePolicy'] = {'planSha256': 'exposure'}
            run['pathHash'] = _hash_json(run['eventPath'])
            self.rehash(run)
        comparison = {'selectedScenario': self.runs[0], 'zeroPersuasionScenario': self.runs[1]}
        scenario = self.write('scenario.json', comparison)
        version = baseline['choiceUniverseVersion']
        artifact = self.write('impact.json', {'metadata': {'dataCutoff': '2026-12-14'}, 'choiceUniverseVersion': version})
        protocol = self.root / 'protocol.txt'; protocol.write_text('fixture')
        required = set(REQUIRED_CODE_FILES) | {'scripts/trajectories/evaluate_stateful_poll.py', 'scripts/trajectories/persona_panel.py', 'scripts/trajectories/coupled_simulation.py', 'scripts/trajectories/obsv-panel-bridge.ts', 'pipeline/radar/probabilisticResponse.ts'}
        manifest = self.write('manifest.json', {'schemaVersion': 1, 'files': [{'path': n, 'sha256': self.digest(ROOT / n)} for n in sorted(required)]})
        config = self.write('config.json', {'panelInitialFingerprint': panel.fingerprint(), 'providerModel': 'fixture-model', 'promptSha256': 'prompt', 'codeVersion': 'code', 'exposurePlanSha256': 'exposure'})
        poll = {'pollId': 'base', 'pollster': 'pollster', 'source': 'base-source', 'fieldStart': '2026-12-16', 'fieldEnd': '2026-12-16', 'choiceUniverseVersion': version, 'shareBasis': 'registered_voters', 'shares': shares}
        follow = {**poll, 'pollId': 'follow', 'source': 'follow-source', 'fieldStart': '2026-12-20', 'fieldEnd': '2026-12-20'}
        def poll_freeze(p):
            return {**{k: p[k] for k in ('pollId', 'pollster', 'fieldStart', 'fieldEnd', 'choiceUniverseVersion', 'shareBasis')}, 'sourceReference': p['source']}
        frozen = {'claimedFrozenAt': '2026-12-15T12:00:00Z', 'independentReceiptReference': 'fixture receipt'}
        plan = {'schemaVersion': 1, 'purpose': 'prospective_held_out_poll_pair',
                'impactArtifact': {'path': str(artifact), 'sha256': self.digest(artifact), 'dataCutoff': '2026-12-14', 'choiceUniverseVersion': version},
                'impactFreeze': frozen, 'protocolFreeze': {**frozen, 'path': str(protocol), 'sha256': self.digest(protocol)},
                'codeManifest': {**frozen, 'path': str(manifest), 'sha256': self.digest(manifest)},
                'statefulConfiguration': {**frozen, 'path': str(config), 'sha256': self.digest(config)},
                'baselinePoll': {**poll_freeze(poll), 'claimedReleasedAt': '2026-12-16T20:00:00Z'},
                'followupPoll': poll_freeze(follow),
                'scenarioFreeze': {'path': str(scenario), 'sha256': self.digest(scenario), 'claimedFrozenAt': '2026-12-18T12:00:00Z', 'independentReceiptReference': 'scenario receipt'}}
        self.case = {'caseId': 'case', 'campaignId': 'campaign', 'split': 'held_out', 'scenarioPredictionDate': '2026-12-18', 'baselinePoll': poll, 'followupPoll': follow, 'scenarioComparison': comparison, 'freezeInventory': plan}

    @staticmethod
    def digest(path): return sha256(path.read_bytes()).hexdigest()
    def write(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value))
        return path
    @staticmethod
    def rehash(run): run['recordHash'] = _hash_json({k: v for k, v in run.items() if k != 'recordHash'})

    def test_complete_replayed_fixture_scores_and_release_stays_closed(self):
        result = evaluate(self.case)
        self.assertEqual(result['status'], 'scored', result)
        self.assertFalse(result['releaseReady'])
        self.assertAlmostEqual(result['maePercentagePoints']['baselinePersistence'], 0)
        self.assertFalse(current_release_gate()['releaseReady'])

    def test_missing_or_changed_responses_and_divergent_path_are_ineligible(self):
        for mutation in ('unavailable', 'tamper', 'path'):
            with self.subTest(mutation=mutation):
                case = copy.deepcopy(self.case)
                run = case['scenarioComparison']['selectedScenario']
                update = next(row for row in run['eventTrace'] if row['response']['transition'].get('kind') == 'persona_panel_update')
                if mutation == 'unavailable': update['response']['status'] = 'impact_unavailable'
                elif mutation == 'tamper': update['response']['transition']['statesAfter']['p']['other'] += .01
                else: run['eventPath'][0]['eventDate'] = '2026-12-18'
                run['pathHash'] = _hash_json(run['eventPath'])
                self.rehash(run)
                self.assertEqual(evaluate(case)['status'], 'ineligible')

    def test_provider_configuration_must_match_trace(self):
        case = copy.deepcopy(self.case)
        run = case['scenarioComparison']['selectedScenario']
        update = next(row for row in run['eventTrace'] if row['response']['transition'].get('kind') == 'persona_panel_update')
        update['response']['transition']['obsvProvider'].pop('model')
        self.rehash(run)
        scenario = self.write('modified.json', case['scenarioComparison'])
        case['freezeInventory']['scenarioFreeze']['path'] = str(scenario)
        case['freezeInventory']['scenarioFreeze']['sha256'] = self.digest(scenario)
        result = evaluate(case)
        self.assertEqual(result['blockers'], ['provider_configuration_not_bound_to_trace'])


if __name__ == '__main__': unittest.main()
