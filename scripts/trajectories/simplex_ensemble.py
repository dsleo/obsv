"""Experimental averaging of complete simplex responses; never enables release.

Callers must obtain independent responses to exactly the same event, current
states, model and prompt, and retain each response and its provenance. This
function does not call a provider or decide whether averaging is predictive.
"""
from __future__ import annotations

import math
from typing import Mapping, Sequence
from scripts.trajectories.persona_panel import _vector


def average_simplex_responses(
    current_states: Mapping[str, Mapping[str, float]],
    responses: Sequence[Mapping[str, Mapping[str, float]]],
    *, expected_count: int,
) -> dict[str, dict[str, float]]:
    """Average all complete draws or fail without producing a partial result.

    Equal-weight averaging is convex: no clipping or renormalization is used.
    `other` must exactly equal the input in every sample. Reusing an identical
    cached response does not constitute an independent provider repetition.
    """
    if type(expected_count) is not int or expected_count < 1:
        raise ValueError('expected_count must be a positive integer')
    if not isinstance(current_states, Mapping) or not current_states:
        raise ValueError('current states must contain a nonempty persona roster')
    if not isinstance(responses, Sequence) or isinstance(responses, (str, bytes)) or len(responses) != expected_count:
        raise ValueError('the complete declared number of responses is required')
    ids = set(current_states)
    if any(not isinstance(pid, str) or not pid for pid in ids):
        raise ValueError('persona IDs must be nonempty strings')
    first_state = next(iter(current_states.values()))
    if not isinstance(first_state, Mapping) or not first_state or 'other' not in first_state:
        raise ValueError('states must include the complete choice universe and other')
    choices = tuple(first_state)
    current = {pid: _vector(state, choices, f'current state {pid}', 1e-8)
               for pid, state in current_states.items()}
    clean = []
    for index, sample in enumerate(responses):
        if not isinstance(sample, Mapping) or set(sample) != ids:
            raise ValueError('each response must cover exactly the current persona roster')
        vectors = {pid: _vector(sample[pid], choices, f'response {index} {pid}', 1e-8) for pid in ids}
        if any(vectors[pid]['other'] != current[pid]['other'] for pid in ids):
            raise ValueError('response changed the unmodeled other share')
        clean.append(vectors)
    return {pid: _vector({choice: (current[pid]['other'] if choice == 'other' else math.fsum(sample[pid][choice] for sample in clean) / expected_count)
                          for choice in choices}, choices, f'ensemble response {pid}', 1e-8)
            for pid in current_states}
