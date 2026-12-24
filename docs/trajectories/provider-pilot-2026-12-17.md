# Bounded OBSV provider pilot — 17 December 2026

**Status:** completed operational pilot; `releaseReady: false`. This is a four-person synthetic mechanics test, not a representative sample, voter validation, calibrated forecast, or release decision.

## Run and observed behavior

- One hypothetical televised policy debate, four synthetic personas, one batch, concurrency one. Limits: six provider attempts including retries and a 120-second bridge deadline.
- Three provider attempts were made, all successful on their first attempt. The first started at 20:01:16 UTC and the third finished at 20:01:52 UTC. No retry, provider error or deadline termination occurred, so this run does not measure live failure or retry behavior.
- The first exact-state cache miss contacted the provider; a second application with the same event, panel and states hit all four cache entries and made zero provider requests. An independent repeated call was made to the provider. A changed initial state caused a cache miss for the new panel fingerprint and a third call. A simulated callback failure preserved panel state; it was not a provider-originated failure. The pilot exercises `PersonaPanel` and the real bridge through the pilot callback, not the complete 2027 CLI fallback path.
- Three distinct provider response IDs were recorded. The repeated calls had identical request hashes; the altered-state request had a different hash. All three raw event vectors matched the corresponding raw no-event vectors for all four personas. The two repeated full response sets were identical. The restored output vectors differed from the supplied states by at most floating-point rounding (mean persona total variation at most approximately 8e-17). This neutral hypothetical event and four personas do not establish how the model responds to other events or whether real voters would respond.
- Actual recorded usage was 8,973 input and 4,461 output tokens, 13,434 total. The second provider request reported 2,988 cached input tokens. This provider-side prompt caching is separate from the local exact-state cache. Actual monetary cost was not established; neither the request budget nor deadline is a monetary cap.

## Provenance and audit

The provider reported configured and resolved model `gpt-6-luna` on every response. Because the resolved value is the same model identifier, the record alone does not establish an immutable dated snapshot. All three attempts share system-prompt SHA-256 `e4edd312faae51663e6dc0c9df79f81829f259034058cea1a1572552ab941faf` and code fingerprint `659ba66ade842c37e6ba10f76e4b5a5ea333b0d81f5be5e185e0d9d12fb7a800`. All 41 recorded code-file hashes matched the workspace at audit time, and their serialized manifest reproduced the fingerprint. Each response ID, prompt hash and request hash agreed with its corresponding attempt record. The first and second request hashes matched; the third differed.

The event, panel, persona-index and attempt-log hashes matched their saved records. The private `pilot.json` SHA-256 is `0236406acc1391a8516094d4e38e407bb54b1d0c089b37ddc79d3070e4713f21`. The private directory is mode 0700 and the event, attempt log and result are mode 0600. The private directory is excluded by `.gitignore`. These are local integrity checks and claimed local timestamps, not independently authenticated freeze receipts.

Private records: [pilot results](../../data/trajectories/private-response-controls/provider-pilot-2026-12-17-j0sao52p/run/pilot.json), [provider-attempt log](../../data/trajectories/private-response-controls/provider-pilot-2026-12-17-j0sao52p/run/provider-attempts.jsonl), and [event](../../data/trajectories/private-response-controls/provider-pilot-2026-12-17-j0sao52p/event.json). These contain synthetic persona states and model outputs; keep them private.

## Finding at the time of the pilot: automatic baseline check was ineffective

At the time, the bridge compared returned baselines with current states, but `askBatch` substituted the supplied current state for `ifNoEvent` before that comparison. The check therefore could not detect a provider returning a different no-event vector. In this pilot, an independent audit of the saved raw structured outputs verified that all twelve raw no-event vectors exactly matched their supplied current states conditional on represented choices; raw sums differed from one by at most 2.3e-16. That observation did not establish that future provider calls would return matching baselines. The identified remediation was to validate raw `ifNoEvent` against the represented current state before substitution, reject mismatches, and test malformed and changed baselines. Preserve raw provenance without exposing persona data.

**Subsequent fix:** the response path now checks the raw no-event vector in represented-choice space before substituting the current state, and rejects malformed or mismatched vectors. This change was tested with fixtures; the pilot above predates it and was not rerun.

The closed gate still requires the separate registered-voter weighting and baseline, reach, voter-response validation, compatible held-out evaluation, uncertainty and structural evidence, and a release decision. A small successful operational pilot does not clear those requirements.
