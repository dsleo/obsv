"""Opt-in diagnostic responder for a three-call simplex ensemble.

The caller must supply a bounded bridge launched with --diagnostic-simplex.
No cache is used here. Every accepted result retains three unique provider
responses and their provenance; this wrapper is not enabled by the 2027 CLI.
"""
from __future__ import annotations

import math
import time
from copy import deepcopy
from typing import Mapping

from scripts.trajectories.persona_panel import PanelResponseUnavailable
from scripts.trajectories.simplex_ensemble import average_simplex_responses

# Defaults match the frozen operational pilot. Callers may tighten them, not loosen them.
DEFAULT_MAX_PROVIDER_ATTEMPTS = 6
DEFAULT_DEADLINE_SECONDS = 120


class ExperimentalSimplexEnsembleResponder:
    """Average exactly three separately issued matching provider responses."""

    def __init__(self, bridge, *, max_provider_attempts=DEFAULT_MAX_PROVIDER_ATTEMPTS,
                 deadline_seconds=DEFAULT_DEADLINE_SECONDS):
        if type(max_provider_attempts) is not int or max_provider_attempts < 1:
            raise ValueError('ensemble attempt cap must be a positive integer')
        if type(deadline_seconds) not in (int, float) or not math.isfinite(deadline_seconds) or deadline_seconds <= 0:
            raise ValueError('ensemble deadline must be a positive finite duration')
        self.bridge = bridge
        self.max_provider_attempts = max_provider_attempts
        self.deadline_seconds = deadline_seconds
        self.last_provenance = None

    def __call__(self, event: Mapping[str, object], states: Mapping[str, Mapping[str, float]]):
        self.last_provenance = None
        try:
            # Validate before making any calls, and keep each input immutable.
            if not isinstance(states, Mapping) or not 1 <= len(states) <= 4:
                raise ValueError('diagnostic ensemble supports one to four personas')
            average_simplex_responses(states, [states], expected_count=1)
            # ponytail: bridges without these attributes (e.g. test doubles) are not checked;
            # ObsvNodeBridge always exposes them, so production callers are bounded here.
            bridge_attempts = getattr(self.bridge, 'max_provider_attempts', None)
            if bridge_attempts is not None and bridge_attempts > self.max_provider_attempts:
                raise ValueError('bridge provider attempt budget exceeds ensemble cap')
            bridge_deadline = getattr(self.bridge, 'deadline', None)
            if bridge_deadline is not None and bridge_deadline - time.monotonic() > self.deadline_seconds:
                raise ValueError('bridge deadline exceeds ensemble deadline')
            frozen_event, frozen_states = deepcopy(event), deepcopy(states)
            samples, provenance, response_ids = [], [], set()
            config = None
            request_hash = None
            for _ in range(3):
                sample = self.bridge(deepcopy(frozen_event), deepcopy(frozen_states))
                member = deepcopy(getattr(self.bridge, 'last_provenance', None))
                if (not isinstance(member, Mapping) or member.get('diagnosticPromptVariant') != 'simplex_transfer_exploratory'
                    or member.get('diagnosticArmOrder') != 'constructed_baseline'):
                    raise ValueError('each member must come from the explicit simplex diagnostic mode')
                current_config = tuple(member.get(k) for k in ('model', 'promptSha256', 'codeVersion'))
                if not all(isinstance(value, str) and value for value in current_config):
                    raise ValueError('member model, prompt and code provenance are required')
                if config is not None and config != current_config:
                    raise ValueError('ensemble member model, prompt or code changed')
                config = current_config
                diagnostics = member.get('diagnostics')
                if not isinstance(diagnostics, list) or len(diagnostics) != 1 or not isinstance(diagnostics[0], Mapping):
                    raise ValueError('each member must represent one complete provider batch')
                diagnostic = diagnostics[0]
                response_id = diagnostic.get('responseId')
                current_request_hash = diagnostic.get('requestSha256')
                if not isinstance(response_id, str) or not response_id or response_id in response_ids:
                    raise ValueError('ensemble requires three distinct provider response IDs')
                if (diagnostic.get('resolvedModel') != current_config[0] or diagnostic.get('promptSha256') != current_config[1]
                    or not isinstance(current_request_hash, str) or not current_request_hash
                    or (request_hash is not None and current_request_hash != request_hash)):
                    raise ValueError('ensemble member request, resolved model or prompt provenance changed')
                # Reject an invalid member before making the next provider call.
                average_simplex_responses(frozen_states, [sample], expected_count=1)
                request_hash = current_request_hash
                response_ids.add(response_id)
                samples.append(sample)
                provenance.append(member)
            result = average_simplex_responses(frozen_states, samples, expected_count=3)
        except Exception as error:
            raise PanelResponseUnavailable(f'experimental simplex ensemble unavailable: {error}') from error
        self.last_provenance = {'provider':'experimental_simplex_ensemble', 'ensembleSize':3,
            'members':provenance, 'claimBoundary':'Experimental synthetic average; not validated voter behavior.',
            'releaseReady':False}
        return result
