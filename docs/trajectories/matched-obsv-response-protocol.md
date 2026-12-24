# Matched OBSV response protocol

## Design

The matched v2 collector evaluates ordinary, high and extreme independently against a no-event control within each prompt. There is no model request for zero. The same event core, date, synthetic personas, supplied baseline and prompt template are used across levels. The bundled scenarios vary public awareness only. Custom matched inputs can declare another intensity dimension and a description for each level. Their anonymous event descriptions are hypothetical and do not establish candidate-specific effects.

The default collector estimates the whole-index discovery sample and six age-band segments using the internal Radar estimator. Segment filters are versioned in [response-segments-age-v1.json](../../data/trajectories/impact-library/response-segments-age-v1.json). The global and segment samples come from their configured indexes and are convenience samples. Segment results are reported separately and are not combined into a nationally weighted estimate. Additional demographic filters can be supplied with `--segments`. Use `--global-only` to omit segment calls.

Each persona retains every paired repetition in the frozen batch. The precompute reports run-level mean deltas and control drift across matched levels. The model-generated no-event arm can vary even when the supplied baseline is identical. The identity A/A rows are constructed checks and do not measure independent model noise.

## Run

Validate inputs without model calls

```sh
npm run scenario:impact-generate-batch -- --dry-run \
  --stimuli data/trajectories/impact-library/impact-stimuli-2027-matched-v2.json
```

Collect a new immutable batch when ready to incur model usage

```sh
npm run scenario:impact-generate-batch -- \
  --stimuli data/trajectories/impact-library/impact-stimuli-2027-matched-v2.json \
  --output data/trajectories/impact-library/paired-opinion-batch-matched-v2.json
```

The defaults are 24 personas per scope and three repetitions. With six segments and the global sample this schedules 1,575 structured requests before retries. `--n`, `--repetitions`, `--batch` and `--concurrency` control sampling and request size. Model credentials and persona indexes must be configured as for the Radar pipeline.

Build an unconstrained artifact

```sh
python3 -m scripts.trajectories.build_impact_precompute \
  --input data/trajectories/impact-library/paired-opinion-batch-matched-v2.json \
  --output data/trajectories/impact-library/precomputed-impact-matched-raw-v2.json
```

Build a separate constrained artifact from the same batch

```sh
python3 -m scripts.trajectories.build_impact_precompute \
  --input data/trajectories/impact-library/paired-opinion-batch-matched-v2.json \
  --output data/trajectories/impact-library/precomputed-impact-matched-monotonic-v2.json \
  --monotonic
```

Artifacts are immutable. The 2027 runner requires an explicit `--impact-library` path. The two commands do not replace the frozen v1 library. Neither matched artifact has reviewed actor/target bindings, so v4 marks its nonzero-level cells unavailable for generated events. `--allow-unavailable` produces incomplete diagnostic paths only. The optional monotonic fit applies to mean magnitudes; it does not impose monotonicity on every persona's response.

## Constraint

The optional adjustment fits nondecreasing total variation of the mean event-minus-control vector across the three levels. A bounded least-squares fit respects each level's feasible probability range for every paired persona. The adjustment scales each level's vector in its estimated direction and retains raw means, paired vectors and intervals alongside the constrained values. It cannot infer a direction from a zero aggregate response. A zero direction or feasibility bound can therefore limit later adjustments.

The fit runs independently for the global sample and each segment. It does not impose monotonicity on each candidate share. A change of direction or cancellation across personas can make the assumption inappropriate. Intervals are scaled conditional on the fitted adjustment and omit uncertainty in the adjustment itself.

## Remaining validation

- Run the independent response-boundary pilot described below, then compare its results with raw and constrained responses. Assess control drift and variation between repetitions.
- Test multiple matched event cores and explicit actor and target contexts. Public awareness is one intensity dimension and does not measure event severity.
- Review segment selection and obtain defensible population weights before any national aggregation of segment results.
- Evaluate against compatible held-out polling and compare with persistence. Synthetic responses remain exploratory and release readiness remains false.

## Independent response-boundary pilot

The subsequent [actor/target factorial controls and validation assessment](scientific-validation-readiness-2026-12-15.md) extend the pilot with two neutral controls and four matched named-actor/target cells. Their aggregate report is separate from all impact precomputes; no candidate transfer rule or release decision is inferred from them.

The frozen [study design](../../data/trajectories/impact-library/response-control-study-v1.json) specifies a descriptive convenience-sample pilot, with two independently requested A/A pairs and two concrete hypothetical named-actor positive controls, repeated twice. Each A/A pair comprises two separate model requests for the identical neutral prompt and fixed personas; the independent no-event arms are compared by persona. Model request order is seeded and shuffled, and paired-arm presentation is counterbalanced across repetitions. Positive controls measure the event-minus-control response and the target's change without directing the model to move votes. Identical event/control arms within a single call are not treated as an independent A/A test.

```sh
npm run scenario:response-controls -- --dry-run
npm run scenario:response-controls -- --output boundary-pilot-v1.jsonl
```

The first command makes no model calls. The second makes eight structured requests before model retries, requires the Radar persona index and credentials, and creates a new file under the Git-ignored `data/trajectories/private-response-controls/` directory. The directory is mode 0700 and the exclusive-created file is mode 0600. It contains persona descriptions, prompts and raw responses; do not commit or publish it. Each successful request is saved immediately with raw and normalized vectors, pre-normalization sums and differences, requested and resolved model, response ID, prompt/input hashes, sample and source hashes, and the task order. New runs separately hash the baseline-prior and global-selection indexes and verify them before and after collection. Earlier runs recorded only the baseline index; see the post-hoc audits in the [validation assessment](scientific-validation-readiness-2026-12-15.md). An interrupted or failed run has no `complete` record and must not be interpreted as a complete study. Outputs cannot be overwritten.

The A/A summaries report pairwise total variation and exact-with-tolerance identity; positive summaries report mean contrasts by choice and total variation. The complete raw records allow further per-persona, repetition and arm-order analysis. The pilot has **no prespecified numerical acceptance thresholds** and therefore produces no pass/fail or release decision. A future confirmatory study must freeze its criteria before collection. These controls do not establish representativeness, actual voter reactions or causal effects, and do not validate the frozen v1 impact library.

The first completed [aggregate pilot report](../../data/trajectories/impact-library/response-control-pilot-v1-summary.json) uses 12 fixed synthetic personas. In both independently requested A/A pairs, all 12 no-event vectors were identical after normalization. The two positive scenarios produced average target-choice increases of approximately 0.59 and 0.95 percentage points for the hypothetical Philippe debate, and 1.18 and 1.24 points for the hypothetical Mélenchon proposal, across their respective repetitions. Normalization changed at least one component in 47 of 96 persona-call responses. These observations describe this prompt, sample, model and two scenarios only; two A/A pairs do not establish general model repeatability, and target movement is not evidence about real voters.

The [16 December replication design](../../data/trajectories/impact-library/response-control-study-2026-12-16-v2.json) was frozen before eight new calls. Its [aggregate report](../../data/trajectories/impact-library/response-control-pilot-2026-12-16-v2-summary.json) records two independently requested A/A pairs, each identical for all 12 personas after normalization. Target-choice changes were +0.63 and +0.65 percentage points for the hypothetical debate, and +1.06 and +1.07 points for the hypothetical proposal. Normalization changed at least one component in 57 of 96 persona-call responses. This is a descriptive replication with a date-based sample seed and two positive scenarios; it has no predeclared quantitative acceptance threshold. Repeated calls and synthetic personas do not establish population representativeness, real-voter behavior or causal effects. Raw prompts and responses remain in the Git-ignored private directory.

Only aggregate statistics are exported into the report. To generate a fresh report from a completed private run, choose a new output path and run:

```sh
python3 -m scripts.trajectories.summarize_response_controls \
  --input data/trajectories/private-response-controls/boundary-pilot-v1.jsonl \
  --output data/trajectories/impact-library/response-control-pilot-new-summary.json
```
