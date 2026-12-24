# Historical event discovery corpus

**2017 GDELT provenance reconstruction:** All 140 retained daily ZIPs were reprocessed offline with the current source builder. The result contains 628,351 rows and its uncompressed SHA-256 `c7a0dd559bc257d6262b1b6820a2ddfb76a398b1655e5b87cbd25f63da4a2baf` matches the frozen candidate-review source. The [reconstructed manifest](gdelt-events-fr-presidential-2017-window.manifest.json) records the current archive hashes, builder hash and output comparison. These are reconstruction-time receipts, not recovered original acquisition receipts; they do not establish original retrieval times or complete historical news coverage. The former mislabeled 2018 manifest is preserved as `gdelt-events-fr-presidential-2017-window.mismatched-2018-manifest.json`. The frozen compressed dataset has SHA-256 `c025d211e892669062be4bbb2ba764f0eee6bb31eaa8dd78f71305863f9ae614`.

For local inspection, restore the ignored uncompressed file with `gzip -dc data/trajectories/historical/events/gdelt-events-fr-presidential-2017-window.jsonl.gz > data/trajectories/historical/events/gdelt-events-fr-presidential-2017-window.jsonl` from the repository root. Existing raw archives remain local and ignored.

Run `python3 -m scripts.trajectories.verify_gdelt_2017` to check the portable output against the reconstructed manifest and frozen review hash. Add `--archives` to hash the 140 local ZIPs against the reconstructed receipts. The latter requires the separately retained raw cache and does not attest to original retrieval dates.

Default simulation now samples Gamma rates and Dirichlet type vectors once per full path; `--parameter-mode point` is an explicit comparison. See [sampling behavior](../../../../docs/trajectories/posterior-predictive-simulation.md).

Current after audit repairs: [generated calibration status](benchmark/calibration-status.md), [run manifest](benchmark/france-2017-calibration-run.json), and [remediation report](../../../../docs/trajectories/historical-calibration-remediation-2026-12-09.md). Validate derived inputs/code/output hashes with `npm run data:check-historical-calibration`. A separate [emission diagnostic](benchmark/france-2017-20-week-emission-diagnostic.json) runs the executable campaign sampler.


Collected 8 December 2026. **454 unreviewed France-related source records awaiting
occurrence adjudication.** The accompanying global corpus has 16,879 records.
Read the [source review and calibration plan](../../../../docs/trajectories/historical-event-dataset-review.md)
before using these data.

The [structured benchmark guide](../../../../docs/trajectories/historical-benchmark.md)
now describes the next layer: 78 first-pass source-checked annotations, French-source
enrichment, actor identities, coverage/risk ledgers, a review queue and explicit
readiness gates. Open the generated [occurrence review sheet](benchmark/review-sheet.md)
to inspect the annotations.

The [historical window expansion](../../../../docs/trajectories/historical-window-expansion.md)
standardizes 20-week French presidential windows for 2007, 2012, 2017, and
2022. WCEP summaries for 2007, 2012 and 2022 now have first-pass dispositions
and ontology suggestions, while the 2017 source crosswalk is carried forward.
These are summary-level triage only: none of the new rows is fit-eligible or
treated as a confirmed occurrence or zero-event observation. Separate rate/type
estimates still use supported canonical annotations only.
For the modeling objective, current conclusions, and recommended next fitting
steps, see the [historical data fitting AI handoff](../../../../docs/trajectories/historical-pipeline-data-fit-handoff.md).

For the scoped 20 weeks immediately before the 2017 French presidential first
round, the [window evaluation](../../../../docs/trajectories/historical-2017-20-week-evaluation.md)
adds all 140 GDELT 1.0 daily archives, a France-filtered CAMEO event pool, a
metadata-reviewed candidate-actor queue and a dispositioned ontology review of
all 47 WCEP France-related summaries. The dated 49-event series is an explicitly
incomplete lower bound, not a complete or independently accepted event census.
See the acquisition manifest and counting policy for the exact window, hashes
and limits.

| Artifact | Contents |
| --- | --- |
| `campaigns.json` | Explicit, inclusive research windows and mainland ballot dates for eight campaigns |
| `benchmark/france-presidential-20-week-window-expansion.json` | Per-window canonical annotation counts, provisional rate/type summaries, BnF source leads and limitations |
| `benchmark/france-presidential-20-week-wcep-review-queue.jsonl` | Dated WCEP source-summary queue across 2007, 2012, 2017 and 2022; rows are not canonical events |
| `benchmark/france-presidential-wcep-reconciliation.json` and `.jsonl` | Common summary-level disposition and custom-ontology suggestion across 2007, 2012, 2017 and 2022; all new WCEP rows remain ineligible for fitting |
| `benchmark/france-presidential-wcep-supplemental-global-links.json` | Exact global-context WCEP link omitted by the France-keyword candidate filter |
| `benchmark/france-non-election-gdelt-window-summary.json` | Daily GDELT/CAMEO source-record activity diagnostics for selected 2018 and 2023 non-election windows; not mapped to custom event types |
| `benchmark/france-non-election-wcep-provisional-ontology-triage.json` | Summary-only provisional custom-type, arrival, and follow-up counts; not fit-eligible pending source and independent review |
| `benchmark/france-non-election-windows.json` | Declarative 2018 and 2023 140-day WCEP collection windows |
| `benchmark/non-election-wcep/` | Separate global and France-filtered daily summaries for the two non-presidential-campaign windows, with retrieval manifest and exact page revisions |
| `benchmark/non-election-wcep/provisional-ontology-triage.jsonl` | Per-summary provisional event type and include/exclude disposition; canonical occurrence identity remains unassigned |
| `france-candidates.jsonl` | WCEP summaries, parent contexts, dates, source links, Wikipedia entity links and review placeholders |
| `global-context.jsonl.gz` | All parsed WCEP records within those windows, including international shocks omitted by the France filter |
| `manifest.json` | Source-response SHA-256 digests, page revisions, collection timestamps, day coverage, selection policy and output hashes |
| `bnf-source-catalogue.jsonl.gz` | 54,394 electoral website selection records, 2002–2024; 48,561 distinct URL strings |
| `gdelt-probe-articles.jsonl` | 987 France-related GKG article records from original and translated feeds at two historical timestamps |
| `source-probes.json` | BnF and GDELT input provenance, counts, output hashes and limitations |
| `gdelt-events-fr-presidential-2017-window.jsonl.gz` | France-filtered CAMEO event rows for 2016-12-04–2017-04-22. The reconstructed manifest records current archive hashes and exact output verification; original acquisition receipts were not recovered. Raw ZIPs stay in `raw/gdelt-events-1.0/`. |
| `gdelt-candidate-actor-review-2017-window.csv` and `.jsonl` | Exact candidate-name matches in GDELT actor fields; source text unavailable, so rows are source candidates only |
| `gdelt-candidate-actor-clusters-2017-window.jsonl` and `.manifest.json` | 1,923 metadata-reviewed dedup clusters; not canonical occurrences |
| `benchmark/wcep-2017-20-week-ontology-review.csv` | Summary-based, unverified ontology triage for all 47 WCEP France-related rows in the selected window |
| `benchmark/wcep-2017-20-week-canonical-crosswalk.jsonl` | Source-to-occurrence links and duplicate decisions; all WCEP context candidates now dispositioned |
| `benchmark/wcep-context-review-decisions-2017-window.json` | Final first-pass decisions: 20 context summaries support 21 occurrences; 3 excluded; 0 unresolved |
| `benchmark/counting-policy-france-2017-20-week.json` | Explicit 140-day occurrence counting, inclusion, exclusions, date and completeness rules |
| `benchmark/france-2017-20-week-daily-canonical-counts.csv` | 140-day canonical lower-bound series; blank complete totals, not eligible for rate fitting or CRPS |
| `benchmark/france-2017-20-week-weekly-canonical-counts.csv` | Same accepted lower-bound occurrences aggregated into 20 weekly bins |
| `benchmark/france-2017-20-week-daily-canonical-counts.manifest.json` | Dataset totals, per-type counts, hashes and limitations |
| `benchmark/historical-2017-20-week-rule-replay.json` | Oracle replay of 49 mapped occurrences through current event rules; development annotation parameters remain provisional |
| `benchmark/historical-2017-20-week-generator-likelihood.json` | Annotation-proxy request-count and transition diagnostic; not a full historical forecast |
| `benchmark/independent-review/` | Blind 140-day coding sheet and protocol for a separate reviewer; no days independently accepted yet |
| `enrichment-sources.json`, `evidence-passages.jsonl.gz` | Ten French source documents and 1,490 attributable passages |
| `annotations/` | Authoritative actor, occurrence, source inspection and conflict records; independent review pending |
| `benchmark/` | Rebuilt evidence tables, review sheet, local model input shapes and readiness report |
| `raw/` | Git-ignored exact API responses and source ZIPs; retained locally for offline rebuilding |

The WCEP sources span **52 monthly pages**. For 2007 onward, every calendar day
in the declared windows has a parsed daily container. **That is parser coverage,
not complete news or event coverage.** The 2002 source has missing daily containers;
its missing dates are explicitly listed in the manifest and excluded from any
claim of a complete observation window. Research windows are not legal campaign
periods; the 2002 window starts in January, the later presidential windows in
September of the previous year.

## Reproduce

From the repository root, using Python 3.11+ and its standard library:

```sh
python3 -m scripts.trajectories.historical_events
python3 -m scripts.trajectories.historical_source_probes
```

Both commands resume from local caches. Use `--offline` to rebuild without network
access. For WCEP, `--refresh` intentionally replaces cached responses. The WCEP
command exits **1** when any day is missing or any month fails; the current 2002
extension deliberately triggers that coverage signal. It still writes the data
and manifest. Check `failures` and each campaign's `missingContainerDays` separately.
The 2007–2024 extraction has no missing daily containers. Respect server backoff;
the client pauses on 429/503 and stops requesting uncached pages after exhausting
retries. Do not equate retrieval failures or empty day containers with zero events.

Outputs use deterministic ordering and gzip timestamps. The exact raw response
hash is authoritative: Wikipedia parent-page revision IDs do not freeze
transcluded daily templates. Raw inputs are local, not bundled in Git; another
machine can fetch current responses but needs these exact cached inputs to
reproduce the saved byte hashes. Publisher articles have not been downloaded.

The GDELT probes use **2017-01-25 12:00 UTC** and **2022-03-03 12:00 UTC**, each
with the original and translation GKG ZIP. These are deliberately selected archive
availability checks. They do not measure daily or campaign coverage. Pre-September
2019 GKG generally lacks article titles; absent titles remain null. Processing time
is retained as processing time. GKG URLs, persons, themes and locations are
discovery metadata, not human-verified occurrence annotations.

Upstream translated GKG IDs are not unique across languages. Probe source IDs
now include the archive member and exact row; `upstreamRecordId` is preserved.
The 31 collision groups found during structuring do not cause any record loss.

## Review contract

Each WCEP row has a stable `sourceRecordId`, but `occurrenceId` and `eventType` are
null, `generationMode` is `unclassified`, and `rateFitEligible` is false. These files
are intentionally **not wired into `estimate_event_rates`**. Human review must
decide electoral relevance, merge repeated reports, split compound descriptions,
verify the occurrence date and source publication/availability dates, assign
actors and ontology types, and distinguish sequence arrivals from follow-up
stages. Non-candidacy is not automatically a withdrawal. The France keyword
filter also retains sport and other irrelevant news; it has not been evaluated
for precision or recall.

## Attribution and reuse

WCEP summaries: English Wikipedia contributors, **CC BY-SA 4.0**. Each record links
to the source page revision, and records the source entity and news references.
Changes made here: HTML parsing, whitespace normalization, parent-context
extraction, calendar-window selection and France/actor keyword filtering.
See [Wikipedia reuse guidance](https://en.wikipedia.org/wiki/Wikipedia:Reusing_Wikipedia_content)
and the [license](https://creativecommons.org/licenses/by-sa/4.0/).
Linked publisher articles retain their own rights; no permission to republish
their full text is implied.

BnF source metadata: **Bibliothèque nationale de France**, [Collectes du web
électoral](https://www.data.gouv.fr/datasets/collectes-du-web-electoral-par-la-bnf),
Licence Ouverte. Original CSV row strings are preserved, including upstream
encoding artifacts in the 2022 file. These are selected website URLs; archived
page contents are accessed through the BnF research facilities.

GDELT metadata: **The GDELT Project**, [data access](https://www.gdeltproject.org/data.html).
Retain source attribution; GDELT's open metadata access does not license the
underlying publisher texts. See `source-probes.json` for exact archive URLs and
SHA-256 digests.
