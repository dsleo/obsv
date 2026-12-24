import unittest
import tempfile
import json
import subprocess
import sys
from pathlib import Path
from scripts.trajectories.replay_2022_stateful import replay
from scripts.trajectories.backtest_2022_events import ROSTER, slug
from scripts.trajectories.response_cache import CachedResponder


class StatefulReplayTests(unittest.TestCase):
    def test_partial_run_rejects_cutoff_after_omitted_event(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / 'events.json').write_text(json.dumps([{'date': '2022-01-01'}, {'date': '2022-01-03'}]))
            (path / 'polls.json').write_text(json.dumps({'sondages': []}))
            result = subprocess.run([sys.executable, '-m', 'scripts.trajectories.replay_2022_stateful',
                                     '--events', str(path / 'events.json'), '--polls', str(path / 'polls.json'),
                                     '--max-events', '1', '--score-through', '2022-01-04',
                                     '--output', str(path / 'output.json')], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('first omitted event', result.stderr)

    def test_withdrawal_and_zero_reach(self):
        choices = [slug(c) for c in ROSTER]
        states = {'p': {**{k: .8 / len(choices) for k in choices}, 'abstention': .2}}
        polls = [{'d': '2022-01-03', 'i': 'test', 's': {c: 100 / len(ROSTER) for c in ROSTER}}]
        events = [{'date': '2022-01-02', 'title': 'a', 'description': 'a'}]
        def unexpected(*args): raise AssertionError('zero reach should not call provider')
        result = replay(events, polls, states, {'p': 1}, unexpected, reach=0,
                        withdrawals=[{'date': '2022-01-02', 'candidate': choices[0]}])
        self.assertEqual(result['eventTrace'][0]['exposedPersonas'], 0)
        self.assertEqual(result['eventTrace'][0]['shares'][choices[0]], 0)
        no_gain = replay(events, polls, states, {'p': 1}, unexpected, gain=0)
        self.assertAlmostEqual(no_gain['meanPollMSE']['replayMSE'], no_gain['meanPollMSE']['noChangeMSE'])

    def test_withdrawal_is_sent_as_inactive_provider_choice(self):
        choices = [slug(c) for c in ROSTER]
        states = {'p': {**{k: .8 / len(choices) for k in choices}, 'abstention': .2}}
        polls = [{'d': '2022-01-03', 'i': 'test', 's': {c: 100 / len(ROSTER) for c in ROSTER}}]
        events = [{'date': '2022-01-02', 'title': 'a', 'description': 'a'}]
        seen = []
        def responder(event, current):
            seen.append((event['inactiveChoices'], current['p'][choices[0]]))
            return current
        replay(events, polls, states, {'p': 1}, responder,
               withdrawals=[{'date': '2022-01-02', 'candidate': choices[0]}])
        self.assertEqual(seen, [([choices[0]], 0.0)])

    def test_withdrawal_after_last_event_affects_later_poll(self):
        choices = [slug(c) for c in ROSTER]
        states = {'p': {**{k: .8 / len(choices) for k in choices}, 'abstention': .2}}
        polls = [{'d': d, 'i': 'test', 's': {c: 100 / len(ROSTER) for c in ROSTER}} for d in ['2022-01-03', '2022-01-05']]
        events = [{'date': '2022-01-02', 'title': 'a', 'description': 'a'}]
        result = replay(events, polls, states, {'p': 1}, lambda e, s: s,
                        withdrawals=[{'date': '2022-01-03', 'candidate': choices[0]}])
        self.assertAlmostEqual(result['pollScores'][0]['replayMSE'], 0)
        self.assertGreater(result['pollScores'][1]['replayMSE'], 0)

    def test_seeded_exposure_is_reproducible_and_nested(self):
        choices = [slug(c) for c in ROSTER]
        state = {k: 1 / len(choices) for k in choices}
        states = {str(i): state.copy() for i in range(100)}
        weights = {str(i): .01 for i in range(100)}
        polls = [{'d': '2022-01-03', 'i': 'test', 's': {c: 100 / len(ROSTER) for c in ROSTER}}]
        events = [{'date': '2022-01-02', 'title': 'a', 'description': 'a'}]
        def respond(event, current):
            result = {person: vector.copy() for person, vector in current.items()}
            for vector in result.values():
                vector[choices[0]] += .01
                vector[choices[1]] -= .01
            return result
        half = replay(events, polls, states, weights, respond, reach=.5)
        repeat = replay(events, polls, states, weights, respond, reach=.5)
        full = replay(events, polls, states, weights, respond, reach=1)
        self.assertEqual(half, repeat)
        self.assertLess(half['eventTrace'][0]['exposedPersonas'], full['eventTrace'][0]['exposedPersonas'])
        self.assertLess(half['eventTrace'][0]['shares'][choices[0]], full['eventTrace'][0]['shares'][choices[0]])
        reduced = replay(events, polls, states, weights, respond, reach=1, gain=.5)
        baseline = 100 / len(choices)
        self.assertAlmostEqual(reduced['eventTrace'][0]['shares'][choices[0]] - baseline,
                               (full['eventTrace'][0]['shares'][choices[0]] - baseline) / 2)

    def test_explicit_transfer_and_invalid_targets(self):
        choices = [slug(c) for c in ROSTER]
        states = {'p': {**{k: .8 / len(choices) for k in choices}, 'abstention': .2}}
        polls = [{'d': '2022-01-03', 'i': 'test', 's': {c: 100 / len(ROSTER) for c in ROSTER}}]
        events = [{'date': '2022-01-02', 'title': 'a', 'description': 'a'}]
        assumption = [{'date': '2022-01-02', 'candidate': choices[0], 'transfer': {choices[1]: .5, 'abstention': .5}}]
        result = replay(events, polls, states, {'p': 1}, lambda e, s: s, withdrawals=assumption)
        self.assertEqual(result['eventTrace'][0]['shares'][choices[0]], 0)
        self.assertGreater(result['eventTrace'][0]['shares'][choices[1]], 100 / len(choices))
        with self.assertRaises(ValueError):
            replay(events, polls, states, {'p': 1}, lambda e, s: s, withdrawals=[{'date': '2022-01-02', 'candidate': choices[0], 'transfer': {choices[0]: 1}}])

    def test_responses_receive_evolving_state(self):
        choices = [slug(c) for c in ROSTER]
        states = {'p': {k: 1 / len(choices) for k in choices}}
        polls = [{'d': '2022-01-03', 'i': 'test', 's': {c: 100 / len(ROSTER) for c in ROSTER}}]
        events = [{'date': '2022-01-01', 'title': 'a', 'description': 'a'}, {'date': '2022-01-02', 'title': 'b', 'description': 'b'}]
        seen = []
        def respond(event, current):
            seen.append(current['p'][choices[0]])
            result = {'p': current['p'].copy()}
            result['p'][choices[0]] += .01
            result['p'][choices[1]] -= .01
            return result
        result = replay(events, polls, states, {'p': 1}, respond)
        self.assertAlmostEqual(seen[1] - seen[0], .01)
        self.assertEqual(result['eventsApplied'], 2)
        self.assertGreater(result['meanPollMSE']['replayMSE'], 0)

    def test_exact_cache_replays_evolving_state_without_provider(self):
        choices = [slug(c) for c in ROSTER]
        initial = {'p': {k: 1 / len(choices) for k in choices}}
        polls = [{'d': '2022-01-03', 'i': 'test', 's': {c: 100 / len(ROSTER) for c in ROSTER}}]
        events = [{'date': '2022-01-01', 'title': 'a', 'description': 'a'}, {'date': '2022-01-02', 'title': 'b', 'description': 'b'}]
        def respond(event, states):
            result = {'p': states['p'].copy()}
            result['p'][choices[0]] += .01
            result['p'][choices[1]] -= .01
            return result
        with tempfile.TemporaryDirectory() as directory:
            writer = CachedResponder(directory, {'model': 'synthetic'}, respond)
            first = replay(events, polls, initial, {'p': 1}, writer)
            reader = CachedResponder(directory, {'model': 'synthetic'})
            second = replay(events, polls, initial, {'p': 1}, reader)
            self.assertEqual(reader.hits, 2)
            self.assertEqual(first, second)
