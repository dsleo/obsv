import json
from pathlib import Path
import tempfile
import unittest

from scripts.trajectories.response_cache import CachedResponder, CacheMiss


class ResponseCacheTests(unittest.TestCase):
    def test_exact_input_and_cache_only(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            states = {'a': {'x': .5, 'y': .5}}
            def response(event, state):
                calls.append(event)
                return state
            cache = CachedResponder(directory, {'model': 'one'}, response)
            cache({'title': 'A'}, states)
            cached = CachedResponder(directory, {'model': 'one'})
            self.assertEqual(cached({'title': 'A'}, states), states)
            self.assertEqual(len(calls), 1)
            with self.assertRaises(CacheMiss):
                cached({'title': 'B'}, states)
            with self.assertRaises(CacheMiss):
                CachedResponder(directory, {'model': 'two'})({'title': 'A'}, states)
            with self.assertRaises(CacheMiss):
                cached({'title': 'A'}, {'a': {'x': .4, 'y': .6}})

    def test_invalid_and_corrupt_entries_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            state = {'a': {'x': 1.0}}
            cache = CachedResponder(directory, {}, lambda e, s: {'a': {'x': -1}})
            with self.assertRaises(ValueError):
                cache({}, state)
            self.assertEqual(list(Path(directory).glob('*.json')), [])
            CachedResponder(directory, {}, lambda e, s: s)({}, state)
            path = next(Path(directory).glob('*.json'))
            data = json.loads(path.read_text())
            data['response']['a']['x'] = .5
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                CachedResponder(directory, {})({}, state)
