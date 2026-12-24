# Path-conditioned synthetic responses: required design

The current response-controls pipeline computes each synthetic persona's baseline
from a survey-model prior and optional poll anchoring. It does not condition
those persona baselines on the evolving scenario state. Adding a population
share to an event description would not establish that the respondent-level
baselines aggregate to that share. The two seed-2042 charge responses therefore
remain unavailable when their aggregate deltas violate the path's share bounds.

A future path-conditioned study should freeze, before model calls:

1. The source path hash, event occurrence and exact context, active roster,
   registered-voter shares immediately before that event, and a declared
   treatment of the `other` share. Each occurrence must use its own actual
   pre-event state; a later state can change if an earlier impact changes.
2. The persona sample, weights, response model, matched prompts, repetition
   design, controls and calibration method. The method must explain how
   persona-level baselines sum to each target share, including zero and small
   shares, and record its assumptions and failures. An aggregate target does
   not determine a unique distribution of persona-level propensities.
3. Both baseline and event responses, with reproducible calibration residuals,
   roster and simplex checks, source hashes and a predeclared feasibility
   rule. Report any mismatch between the achieved no-event average and the
   desired state; do not silently adjust the output after collection.
4. Independent repeats and sensitivity to calibration choices, sample and
   prompt. Even a numerically feasible synthetic estimate does not establish a
   real-voter response or provide a causal effect.

The arithmetic headroom report in `audit_infeasible_impacts.py` identifies
which share limits the existing response. Its uniform scaling limit is a
diagnostic, not a statistically identified correction. Reusing the rejected
response with that limit would add an unvalidated behavioral assumption.
