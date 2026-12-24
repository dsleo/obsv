"""Exact-input, content-verified cache for stateful synthetic responses."""
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


class CacheMiss(RuntimeError):
    pass


def validate_response(response, states):
    if not isinstance(response, dict) or set(response) != set(states):
        raise ValueError('response personas do not match panel')
    for person, vector in response.items():
        if not isinstance(vector, dict) or set(vector) != set(states[person]):
            raise ValueError('response choices do not match panel')
        if any(not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) or x < 0 for x in vector.values()) or abs(sum(vector.values()) - 1) > 1e-6:
            raise ValueError('invalid response simplex')


class CachedResponder:
    """Wrap respond(event, states). Settings must identify every provider input/version.

    No response is fetched on cache-only misses. Cache files are verified on read;
    corrupt entries fail closed rather than silently triggering paid calls.
    """
    def __init__(self, directory, settings, respond=None):
        self.directory = Path(directory)
        self.settings = settings
        self.respond = respond
        self.hits = 0
        self.misses = 0

    def __call__(self, event, states):
        request = {'schemaVersion': 1, 'event': event, 'states': states, 'settings': self.settings}
        key = digest(request)
        path = self.directory / (key + '.json')
        if path.exists():
            record = json.loads(path.read_text(encoding='utf-8'))
            if record.get('requestSha256') != key or record.get('responseSha256') != digest(record.get('response')):
                raise ValueError(f'corrupt response cache entry: {path}')
            validate_response(record['response'], states)
            self.hits += 1
            return record['response']
        self.misses += 1
        if self.respond is None:
            raise CacheMiss(f'no cached response for {key}')
        response = self.respond(event, states)
        validate_response(response, states)
        record = {'requestSha256': key, 'responseSha256': digest(response), 'response': response}
        self.directory.mkdir(parents=True, exist_ok=True)
        name = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', dir=self.directory, delete=False) as handle:
                name = handle.name
                handle.write(canonical(record))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, path)
        finally:
            if name and os.path.exists(name):
                os.unlink(name)
        return response
