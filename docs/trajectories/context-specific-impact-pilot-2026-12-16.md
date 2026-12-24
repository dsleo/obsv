# 2027 context-specific response pilot

This pilot connects an actual generated event to a separately collected synthetic response. It is an exploratory mechanics and coverage test, not a forecast or measurement of voter behavior.

The [source path](../../data/trajectories/runs/fr-2027-context-pilot-path-2026-12-16/summary.json) uses seed 2042. Its week-4 event is a hypothetical multi-candidate debate with six named participants. The generated event specifies no debate content or exact date; the [frozen study](../../data/trajectories/impact-library/response-context-debate-2042-study-2026-12-16.json) preserves that uncertainty, includes the exact structured binding, and was reviewed by Codex against the generated event before collection. This is not a claim of independent human review. Two separate paired-response calls used 12 synthetic personas, alongside four independent neutral A/A calls. The [aggregate control summary](../../data/trajectories/impact-library/response-context-debate-2042-summary-2026-12-16.json) records both A/A pairs as identical after normalization. Raw prompts and persona records remain Git-ignored.

The [paired batch](../../data/trajectories/impact-library/paired-context-debate-2042-v3.json), [precompute](../../data/trajectories/impact-library/precomputed-context-debate-2042-v3.json), and [batch audit](../../data/trajectories/impact-library/impact-audit-context-debate-2042-v3.json) contain one nonzero-intensity context cell plus constructed identity controls. The v3 importer also verifies raw-to-normalized responses and recomputes independent A/A summaries from distinct calls; earlier v1/v2 artifacts remain for provenance. The cell's synthetic mean total variation is about 1.15 percentage points before the separately declared represented-population scaling. This is a property of the model calls and this sample, not an estimated effect of a debate on voters. There are no prespecified numerical acceptance thresholds.

The [applied run](../../data/trajectories/runs/fr-2027-context-pilot-applied-2026-12-16-v4/summary.json) reuses seed 2042 and applies one compatible nonzero-intensity cell. It contains 34 events: one selected nonzero-intensity response, two constructed zero controls, and **31 unavailable impacts**. Selected and zero-persuasion paths have the same event sequence for this seed. The run is explicitly `incomplete_impact_coverage_diagnostic` and `releaseReady: false`; it also reports that the overall inventory is incomplete. A one-path percentile is not evidence about the distribution of campaign outcomes.

```sh
npm run scenario:run-2027 -- --paths 1 --seed 2042 \
  --impact-library data/trajectories/impact-library/precomputed-context-debate-2042-v3.json \
  --impact-audit data/trajectories/impact-library/impact-audit-context-debate-2042-v3.json \
  --impact-batch data/trajectories/impact-library/paired-context-debate-2042-v3.json \
  --allow-unavailable --output /tmp/fr-2027-context-pilot-review
```

An incomplete inventory can only run with `--allow-unavailable`; a strict run fails. Unavailable does not mean zero. After a roster change, a vector moving an inactive candidate remains unavailable; no conditioning or clipping is applied. The context includes generated identifiers and exact participants, so this one cell does not generalize to other debates or paths.

For `scenario:preflight-2027`, pass the same `--impact-library`, `--impact-audit`, and `--impact-batch` arguments plus `--diagnostic` pointing at the selected run's `summary.json`. The preflight recomputes the batch audit and reports the incomplete path coverage.

## Preparing another occurrence

1. Generate a diagnostic path and identify a nonstructural, nonzero-intensity occurrence from its event trace. Write a concrete hypothetical narrative that exactly describes the known event; do not invent facts for missing details. Review actor/target identity, timing and intensity before collection.
2. Freeze the study with `npm run scenario:prepare-context-study -- --path <path.json.gz> --occurrence-id <id> --narrative-file <text-file> --reviewer <name> --rationale <reason> --as-of <YYYY-MM-DD> --target-choice <choice-id> --study-id <id> --output <new-study.json>`. This makes no model calls. The automated matcher cannot establish that the narrative is semantically faithful; the recorded reviewer must do that work.
3. Use `npm run scenario:response-controls -- --dry-run --study <study>` to inspect the number of calls, then collect a private record with `npm run scenario:response-controls -- --study <study> --output <new-private-file.jsonl>`. The record includes persona prompts and must remain private.
4. Run `npm run scenario:context-response-batch -- --private-record <private-record> --study <study> --path <path.json.gz> --control-id context-event --output <new-batch.json>`. It verifies the frozen study, captured event prompt, exact path binding, stable matched personas and completed repetitions. Build a precompute with `scenario:impact-precompute` and an audit with `python3 -m scripts.trajectories.audit_matched_responses`; select all three explicitly in the diagnostic runner.

The importer produces one occurrence-specific nonzero cell per study. Multiple completed context batches with the same roster, denominator, prompt/source-code hashes and repetition design can be combined using `npm run scenario:merge-context-batches -- --batch <first.json> --batch <second.json> --output <new-merged-batch.json>`, then precomputed and audited in the same way. The merger validates each batch, rejects duplicate event contexts and preserves per-context batch, study and model provenance. Samples may overlap; the merged library is not a nationally representative sample. Broader coverage needs additional appropriately specified event contexts and responses, or a separately justified, tested generalization method. The context review, matched synthetic control and hashes do not validate real voters or causal effects.
