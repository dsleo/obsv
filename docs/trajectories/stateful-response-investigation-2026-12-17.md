# Investigation of identity responses — 17 December 2026

**Conclusion:** for this small synthetic sample, responses depended strongly on the prompt and event description. The exploratory matched prompt produced nonzero responses for a named hypothetical debate and zero responses for a neutral vignette; the current compact prompt produced identity responses for both. This is diagnostic evidence, not evidence that the exploratory prompt is more accurate for voters. `releaseReady` remains false.

## What the original pilot showed

The provider's stored raw event and no-event vectors were identical before restoration of `other` or rounding, so downstream normalization did not explain the zeroes. The event described an unspecified hypothetical debate, without named candidates, a winner or a new proposal. The compact prompt explicitly says to leave both arms identical by default absent a concrete mechanism. Either factor could contribute; one case could also correctly elicit no change.

Previous non-stateful controls showed responses could change for specific named event contexts, but used different persona samples, prompts, and baseline handling. They do not isolate the cause in the stateful workflow or establish voter validity.

## Frozen exploratory comparison

Before collection, the [private study plan](../../data/trajectories/private-response-controls/stateful-response-investigation-2nyw0e_k/study.json) fixed four synthetic personas and their current states, a neutral administrative vignette, and a hypothetical named debate from the earlier control design. It crossed both vignettes with the production compact prompt and an explicitly opt-in matched prompt which removes the compact prompt's default-identity instruction while allowing positive, negative or zero responses. Both retain the current-state baseline instruction and raw-baseline validation. Two independent model calls per cell were run in a seeded randomized sequential order, eight calls total. This is a convenience sample and a descriptive study without prespecified numerical acceptance thresholds.

The named and neutral vignettes differ in content, actor identity and length, so their comparison cannot isolate naming alone. The prompt variants also use different structured-output schema names, although their choice schemas and supplied persona states are the same. All calls use the same arm order; time, prompt wording and schema-name effects are not independently separated.

| Prompt | Vignette | Non-identical raw event/persona pairs | Mean persona total variation in represented-choice space |
| --- | --- | ---: | ---: |
| Current compact | Neutral | 0 / 8 | 0 pp |
| Current compact | Named debate | 0 / 8 | 0 pp |
| Exploratory matched | Neutral | 0 / 8 | 0 pp |
| Exploratory matched | Named debate | 8 / 8 | 0.231 pp |

Each cell contains two calls on the same four synthetic personas. Total variation is half the sum of absolute differences across choices. It is not a national vote-share effect. All raw no-event vectors matched their current states, and no response was rejected.

In the exploratory named-debate cell, the unweighted four-person mean change for Édouard Philippe was +0.129 percentage points in the first call and +0.011 in the second, with equal opposite changes for Gabriel Attal. The mean per-persona total variation between the two independent full-response calls was 0.118 percentage points, with a maximum of 0.343 points for one persona. These repeat differences are large relative to the small mean changes and warn against selecting a single call. They do not demonstrate a real-world direction or size of effect.

## Operations and provenance

Eight provider attempts succeeded, each on its first try, under separate process budgets of six attempts per prompt and 180-second bridge deadlines. No provider failure, retry or deadline termination occurred. The configured and resolved model identifier was `gpt-6-luna`, not an independently established immutable snapshot. The provider reported 24,252 input and 11,900 output tokens, 36,152 total; monetary cost was not established. Eight distinct response IDs were recorded; matched repeated inputs had identical request hashes. Prompt hashes were different between variants. All response IDs and request hashes matched the corresponding private attempt logs. All 42 recorded response-code file hashes matched the workspace at audit time.

The frozen plan SHA-256 is `07c9d4f7898d20aecc28f8e6b70017045f342561c687870f851136f8bf595aa4`; the result SHA-256 is `7fb0903661bc3edf152dad9d36b004d89a76e502616cabdb58e014d3b6f2f763`. The plan records pre-run hashes for the Python collector and bridge, panel, index, stimulus source and Node code fingerprint; the collector checked them before calling the provider. These are local hashes and timestamps, not independently authenticated receipts. The private directory is Git-ignored, mode 0700, and the study, results and attempt logs are mode 0600. The [private results](../../data/trajectories/private-response-controls/stateful-response-investigation-2nyw0e_k/run/results.json) and attempt logs contain synthetic persona states and model outputs and must remain private.

## Remediation and next tests

1. **Keep the current production default and gate closed.** The matched variant is exposed only through an explicit diagnostic option in the current-state API and `--diagnostic-matched` bridge process; the 2027 runner does not select it. No generated impacts or release artifacts were updated.
2. **Prepare faithful event context.** Where an event names actual actors, targets or specific actions, pass those details only when supported by the event record. Do not invent debate details or reuse a response for a different context. If event context is insufficient, keep the output explicitly conditional or unavailable.
3. **Test prompt alternatives across a larger frozen control set.** Include several neutral events and multiple specific event types, actor/target combinations, counterbalanced arm order, independent model repetitions and separate persona draws. Freeze measurements and neutral false-movement and repeat-variation tolerances before collection. Retain all failures and raw vectors privately. A prompt should not be adopted solely because it creates nonzero movement.
4. **Validate against held-out humans before claiming better responses.** Compare frozen predictions with exposure-linked before/after voter measurements and zero-effect and simple empirical baselines; keep events, people and times held out from tuning. Also test reach, registered-voter weighting, poll prediction and uncertainty independently.
