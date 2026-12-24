# Historical window expansion

> **Superseded development snapshot.** The implementation and scope rules were repaired after the 9 December audit. Use the [current generated calibration status](../../data/trajectories/historical/events/benchmark/calibration-status.md) and [remediation report](historical-calibration-remediation-2026-12-09.md). Numbers and limitations below describe the earlier run, not the current build.


## Why these windows

The evaluation now uses fixed 140-day windows that end on the day before the
first-round ballot. This makes the election windows comparable without claiming
that the window is the formal legal campaign period. The current window set is
2007, 2012, 2017, and 2022. The 2002 WCEP feed has missing daily containers and
is retained as discovery material, but is excluded from a continuous-window
comparison.

For 2007 and 2012, the repository already contains WCEP France-related daily
summaries. The expansion script materializes every summary in each 20-week
window as a dated, linked review row. It carries forward the existing 2017
source-to-occurrence crosswalk. A common first-pass disposition and custom
ontology suggestion is now recorded for 2007, 2012 and 2022 as well. This is
summary-level triage, not source verification or independent review: no new
WCEP row is fit-eligible. A summary is not a canonical occurrence until a
reviewer checks its source, event date, relevance, duplicate identity, ontology
mapping, and generation mode.

The BnF electoral web catalogue supplies another research route: it contains
selected website URLs associated with each election year. Those rows are source
leads, not event records, and archived page content is not included in this
repository. In the current catalogue the year-labeled source rows / distinct
URL strings are 5,866 / 5,854 (2007), 9,991 / 9,980 (2012), 8,131 / 8,131
(2017), and 5,923 / 5,869 (2022). The counts include every election type in
each year, not only presidential pages, and are not counts of independent
sites, sources successfully archived, or observed events.

The reconciliation contains 31 France-filtered WCEP summaries for 2007, 51 for
2012, 47 2017 summaries with their existing crosswalk dispositions, and 87 for
2022: 216 source-summary rows total. These are not 216 deduplicated occurrences.
The 2007 first pass labels 24 candidate rows and excludes 7. The 2012 pass labels
43 candidate rows, excludes 6 and marks 2 possible calendar-milestone ontology
gaps. For 2022, it labels 73 provisional new-occurrence candidates, groups 12
repeated daily COVID case-count updates as follow-ups, and excludes 2 rows.
Those 73 candidates are a source-coverage signal, not a validated event count.

| Election window | Provisional candidate summaries | Summary-candidate intensity/week |
| --- | ---: | ---: |
| 2007 | 24 | 1.20 |
| 2012 | 43 | 2.15 |
| 2022 | 73 | 3.65 |

This derived intensity is explicitly a triage diagnostic: it counts provisional
summary candidates after first-pass exclusions and repeated-update grouping. It
is not an estimated occurrence rate, because event dates, duplicate identity,
scope and ontology assignments have not been independently source-checked.
It should not replace the canonical rate values above.

For 2022, none of the 87 France-filtered WCEP rows has an exact source-ID link
to the current canonical annotations. One accepted global context event, the
Ukraine invasion, does have an exact WCEP source-ID link, but the row was
omitted by the France keyword filter and is documented in the supplemental
global-links file. Several same-date WCEP/canonical pairs are different events;
dates alone are not used to deduplicate. The larger provisional context queue
compared with the single currently supported 2022 planned arrival shows that the
2017–2022 rate spread is materially confounded by source selection and annotation
coverage. It does not establish a corrected 2022 rate.

## What is currently estimable

Only canonical occurrences already coded `supported` in the custom ontology
enter the provisional per-window rate and type-count tables in
`data/trajectories/historical/events/benchmark/france-presidential-20-week-window-expansion.json`.
Campaign-dependent arrivals and planned-sequence arrivals are kept separate;
legal follow-up stages are excluded from planned arrivals. The rate posterior
uses a Jeffreys Gamma prior, `Gamma(0.5, 0)`, and 20 weeks of exposure. Each
window has its own posterior; the mean and sample spread across windows are
descriptive only.

The current supported-label estimates are (summary-level source triage below
does not yet enter these counts):

| Election window | Campaign arrivals | Campaign rate posterior mean/week | Planned arrivals | Planned rate posterior mean/week |
| --- | ---: | ---: | ---: | ---: |
| 2007 | Not yet canonically reviewed | — | Not yet canonically reviewed | — |
| 2012 | Not yet canonically reviewed | — | Not yet canonically reviewed | — |
| 2017 | 20 | 1.025 | 27 | 1.375 |
| 2022 | 12 | 0.625 | 1 | 0.075 |

The 2022 estimate is provisional and sharply under-covers context events in the
current annotations. It is not evidence that France had only one exogenous
context arrival in 20 weeks. The 2017 and 2022 rate posterior means are not yet
a defensible between-election parameter distribution: there are only two
campaigns with supported labels, annotation review is incomplete, and source
coverage differs. Type counts and empirical shares are reported per window;
the 2007 and 2012 queues must be source-reviewed before they can update the
custom-ontology categorical distributions. The new summary-level triage below
is not yet fit-eligible.

As a sensitivity only, pooling the two currently labeled windows under one
common-rate Poisson model gives posterior means of **0.813 campaign arrivals
per week** and **0.713 planned arrivals per week**. The posterior means by
window are **1.025 vs 0.625** and **1.375 vs 0.075**; the sample standard
deviations of those per-window posterior means are **0.283** and **0.919**.
That planned-stream spread is a warning that coverage differs greatly. Do not
replace demo parameters with these pooled values until the 2022 context queue
and at least one additional campaign window are adjudicated under the same
policy. Pooled categorical counts and a Dirichlet(1) type-share sensitivity
are included in the JSON report for inspection.

## Non-campaign windows

Two periods without a French presidential campaign now have WCEP daily-summary
coverage. They do include a small number of French Polynesia local-election
stories; those must be treated as non-presidential context or explicitly
excluded, not counted as presidential campaign events:

| Window | Parsed daily containers | France-filtered WCEP summaries | Days with no France summary | Linked news URLs | Gamma posterior mean summaries/week |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018-01-01–2018-05-20 | 140/140 | 64 | 91 | 71 | 3.225 |
| 2023-01-01–2023-05-20 | 140/140 | 30 | 116 | 32 | 1.525 |

The rate is for the WCEP France-filtered summary-selection process. It is not a
custom-ontology context-event arrival rate, and the 91 / 116 no-summary days are
not verified event-free days. The two windows do create an initial spread in
source-selected event-summary intensity; per-type parameter spread still
needs review and a crosswalk to the generator ontology.

A first-pass summary-only mapping was then applied to all 94 candidates. It
provisionally included 59/64 summaries in 2018 and 24/30 in 2023, excluded local
French Polynesia election stories from this non-presidential stream, and treated
11/2 legal stages as follow-ups rather than new arrivals. Under the explicit
one-summary-one-candidate policy, this yields **48 vs 22 planned arrivals**
(posterior means **2.425 vs 1.125 per week**). A common-rate sensitivity across
these two windows is **1.763 per week**; the sample standard deviation of
window posterior means is **0.919**. The pooled provisional arrival type counts
are: security 31, social 19, institutional 15, economy 2, justice 2, and legal
matter opened 1. Full per-window category counts and Dirichlet(1) type shares
are in `benchmark/france-non-election-wcep-provisional-ontology-triage.json`.

These are not promoted to fit-eligible observations: labels come from WCEP
summaries only, no publisher article or exact occurrence date was checked, and
independent review is pending. Repeated reports about evolving stories could
still be separate rows. This estimate is an ontology and coverage sensitivity,
not a basis to change the demo defaults yet.

`scripts/trajectories/gdelt_campaign_window.py` now accepts any inclusive date
interval and a dataset ID. It uses France action geography or French actor
country, and outputs the GDELT 1.0 CAMEO event schema. Two 140-day windows were
backfilled for source-volume and event-code sensitivity analysis:

* 2018-01-01 through 2018-05-20
* 2023-01-01 through 2023-05-20

These periods are not being counted as campaign-dependent events. GDELT
records are machine-coded political actions, often with duplicate reports and
variable source coverage. Their CAMEO event codes can describe diplomatic or
political action classes, but do not directly map onto the project's
`context:economy`, `context:security`, `context:social`, etc. types. They must
not be merged into the project's categorical fit without an explicit, reviewed
crosswalk. The files are useful for a separate event-coding sensitivity and
for testing the non-campaign stream's arrival-volume assumptions.

The WCEP result is stored separately at
`data/trajectories/historical/events/benchmark/non-election-wcep/`. Its manifest
records per-window daily-container coverage and empty France-filtered summary
days. The combined WCEP/GDELT report is
`benchmark/france-non-election-gdelt-window-summary.json`.

| Window | GDELT archives | France-filtered CAMEO rows | Row rate/week | Daily variance/mean ratio |
| --- | ---: | ---: | ---: | ---: |
| 2018 | 140/140 | 591,213 | 29,560.7 | 540.0 |
| 2023 | 139/140 | 346,292 | 17,314.6 | 420.4 |

The 2023 archive for 2023-03-23 returns 404; the report marks that date unknown,
not zero. The very high raw row rates and daily overdispersion show why this is
not a drop-in estimate for the simulator's coarse event arrivals: GDELT's
dyadic political-action unit, duplicated reports and source volume differ from
our event ontology. GDELT documents more than 300 hierarchical CAMEO event
codes; these counts stay a separate diagnostic until a reviewed crosswalk and
occurrence-deduplication policy exist.

## Rebuild

```sh
npm run data:reconcile-election-wcep
npm run data:expand-historical-windows
npm run data:historical-non-election-wcep
python3 -m scripts.trajectories.gdelt_campaign_window \
  --start 2018-01-01 --end 2018-05-20 \
  --dataset-id france-non-election-2018-20w --france-only
python3 -m scripts.trajectories.gdelt_campaign_window \
  --start 2023-01-01 --end 2023-05-20 \
  --dataset-id france-non-election-2023-20w --france-only
npm run data:summarize-gdelt-windows
```

The generated queue and parameter report are development artifacts. They do
not supersede the benchmark readiness gates in `historical_benchmark` and do
not claim a complete historical event census, verified event-free days, or a
held-out forecast evaluation.
