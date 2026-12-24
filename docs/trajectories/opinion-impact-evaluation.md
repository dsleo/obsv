# Opinion-impact evaluation contract

**Owner decision, 16 December 2026:** The existing poll-source system is accepted; no additional independent source-data review is requested. Freeze-receipt authenticity and the other technical checks described below remain separate from that decision. See the [remediation and evidence plan](review-remediation-and-evidence-plan.md).

## Purpose

`scripts/trajectories/evaluate_opinion_impacts.py` scores frozen ordinary-event scenario outputs against a later poll pair. It reports mean absolute error in percentage points for three paths: the selected precomputed ordinary-impact cells, the same event path with ordinary impacts suppressed, and simple baseline persistence. A lower error is better. These are predictive error comparisons; they do not identify causal effects of the events. The evaluator replays supplied scenario records and validates all poll, event, roster, and data-cutoff gates before scoring.

Run the current archive gate with:

```sh
npm run scenario:impact-evaluation-readiness
```

To score a prepared file, copy [`opinion-impact-evaluation-cases-template.json`](../../data/trajectories/opinion-impact-evaluation-cases-template.json), fill its `cases` list, and run:

```sh
npm run scenario:impact-evaluate -- --cases /path/to/cases.json --output /path/to/report.json
```

The evaluator replays both saved scenario records before scoring. It refuses incompatible data rather than remapping candidate names or manufacturing a denominator.

For prospective preparation, copy the [poll freeze inventory template](../../data/trajectories/prospective-poll-validation-template.json). Freeze the impact artifact, protocol and code manifest before baseline fieldwork; preserve independent receipts covering their hashes and timestamps. After the baseline poll is released, freeze the exact `compare_scenarios` JSON and preserve its receipt before follow-up fieldwork. Run `python3 -m scripts.trajectories.prospective_poll_preflight --plan /path/to/plan.json` and include the full inventory as `freezeInventory` in the evaluation case. The blank template is intentionally blocked. Paths are absolute or relative to the repository root, not to the case file.

The evaluator reruns the inventory checks, requires the inventory's poll identifiers, sources, dates, roster and basis to match the case, and requires the frozen scenario JSON to equal `scenarioComparison`. It validates the frozen impact artifact and recomputes every selected hierarchical impact match against it. Legacy occurrence-catalog impacts cannot currently pass this prospective gate. The claimed scenario-freeze date must equal `scenarioPredictionDate` and follow the baseline release; each event must be dated no later than that date. Dates use Europe/Paris. The preflight and evaluator do **not** authenticate receipt contents or times, establish that a poll source actually published the submitted shares, or verify independence. The owner accepts the existing poll-source process; the claimed chronology and receipt authenticity remain separate limits of the automated check.

The code manifest is a UTF-8 JSON file with `schemaVersion: 1` and `files: [{"path": "repository/relative/path", "sha256": "..."}]`. It must include every path in `REQUIRED_CODE_FILES` in `prospective_poll_preflight.py`, with no duplicates, and should additionally include all code used to collect data, construct the baseline, choose events and produce the comparison. Hash the manifest itself and put that hash, its claimed freeze time and receipt reference in `codeManifest`. Retain the source checkout, dependency lockfiles and execution environment. The required list is a minimum replay boundary, not proof that all inputs or dependencies were frozen. A subsequent code change will block evaluation until the frozen checkout is restored.

The inventory can be generated without copying source contents into a report:

```sh
python3 - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
from scripts.trajectories.prospective_poll_preflight import REQUIRED_CODE_FILES

paths = sorted(REQUIRED_CODE_FILES)  # Add every other source file used in this case.
manifest = {"schemaVersion": 1, "files": [
    {"path": name, "sha256": sha256(Path(name).read_bytes()).hexdigest()} for name in paths
]}
output = Path('/tmp/poll-case-code-manifest.json')
with output.open('x', encoding='utf-8') as f:
    json.dump(manifest, f, indent=2)
    f.write('\n')
print('manifest SHA-256:', sha256(output.read_bytes()).hexdigest())
PY
```

## Required case shape

Each case must provide:

- `caseId`, `campaignId`, and `split: "held_out"`;
- `scenarioPredictionDate`, strictly after baseline fieldwork and before follow-up fieldwork;
- `baselinePoll` and `followupPoll`, each with stable `pollId`, source, pollster, `fieldStart`, `fieldEnd`, the same `choiceUniverseVersion`, the same explicit `shareBasis`, and a complete `shares` simplex;
- `scenarioComparison`, the output of `compare_scenarios`, with replayable `selectedScenario` and `zeroPersuasionScenario` records.
- `freezeInventory`, including the exact frozen comparison, impact artifact, protocol, code manifest, claimed times and independent receipt references.

For `registered_voters`, each observed vector must cover every active and inactive candidate plus `abstention` and `other`, and it must match the run's initial/final registered-voter vectors. For `valid_votes`, the baseline vector must match the run's initial valid-vote view, the `validOtherFraction` must be declared in that run, and the follow-up candidate set must match the final predicted valid-vote view. Baseline and follow-up polls must use the same pollster and exact lineup.

Every event in the path must have an exact date after the baseline fieldwork and no later than `scenarioPredictionDate`. Every applied impact case's data cutoff and context review date must be on a calendar date strictly before baseline fieldwork starts. The baseline `asOf` is a reference date, not proof of availability: it must be no later than the prediction date, while the claimed baseline release and scenario freeze establish their separate chronological order. The scenario path must preserve the same candidate roster throughout this ordinary-event evaluation; candidate withdrawal evaluations need a separate design and measured denominator-compatible transition evidence.

Every scored case must apply at least one nonzero-intensity `selected_hierarchical_impact` from the frozen artifact. Hierarchical matches record the exact ontology type, event intensity and basis, hierarchy scope, artifact version/hash, and cutoff. Unavailable impacts make the case ineligible; a zero-intensity control alone is not an impact evaluation.

## Current readiness

See the [15 December validation assessment](scientific-validation-readiness-2026-12-15.md). The inventory separately screens the 2027 paired impact artifact using its own 15 December cutoff. Both are screening reports; they do not construct or score new evaluation cases automatically.

`data/trajectories/opinion-impact-evaluation-readiness.json` inventories both historical archives and `data/incoming/polls.json`. As of 13 December 2026, the incoming panel has **65 polls**, including **24** with the catalog's exact 12-candidate lineup and **36** non-overlapping same-pollster pairs within 45 days. Some follow-up polls now fall after the 2 December catalog cutoff, but **zero exact-roster same-pollster pairs have both baseline and follow-up fieldwork after that cutoff**. The panel also reports valid-vote shares without a safe way to recover the omitted vote mass or registered-voter denominator. Therefore zero pairs are eligible for a held-out score. A suitable evaluation stream must provide a matching declared basis and choice universe, a baseline collected after the impact inputs are frozen, and follow-up fieldwork after the scenario prediction date.

The readiness command writes the report to the readiness artifact by default. It does not silently convert the incoming panel's percentages into a simplex or relabel post-cutoff catalog cases as historical predictions. Once eligible observations and saved selected/zero-impact scenario records exist, use `scenario:impact-evaluate` to produce the actual score. The current score artifact remains at zero scored cases.

Each scored case includes per-choice signed prediction errors and observed changes, applied event types and comparison with zero impact and persistence. The report also counts ineligible cases and their blockers, including when some cases score, and identifies repeated uses of the same campaign/poll pair. Aggregate means remain case-weighted, so repeated pairs can still influence them more heavily. One poll pair is only a descriptive case. Multiple cases may share events, pollsters, and campaign time windows, so the evaluator does not treat them as independent observations or emit inferential confidence intervals. Report campaign-level clustering and uncertainty only after enough independent campaign episodes exist and a scoring protocol is frozen.

## Impact quality gate

The current synthetic batch has 74 of 75 modeled cells identical to control. A successful replay or poll score alone cannot validate a causal effect. See [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md) for independent controls and held out evaluation.
