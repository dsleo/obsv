# France 2017 historical event backfill: 20-week evaluation

> **Superseded development snapshot.** The implementation and scope rules were repaired after the 9 December audit. Use the [current generated calibration status](../../data/trajectories/historical/events/benchmark/calibration-status.md) and [remediation report](historical-calibration-remediation-2026-12-09.md). Numbers and limitations below describe the earlier run, not the current build.


Updated **9 December 2026**. Scope is the final 20 full weeks before the first
round: **4 December 2016 through 22 April 2017 inclusive** (140 days). This is a
bounded development window, not a claim that the source panel captures every
event or every campaign mention.

> **Current calibration and evaluation:** use the newer
> [France 2017 parameter-calibration handoff](france-2017-parameter-calibration-handoff.md)
> for fitted campaign and planned-arrival rates, categorical distributions,
> CRPSS, legal transition parameters, and current evaluation conclusions. The
> pipeline-evaluation figures later in this earlier note have been superseded.

## Acquired and structured

| Layer | Result | What it can support |
| --- | ---: | --- |
| GDELT 1.0 daily event archives | 140/140 daily archives fetched; 1.85 GB compressed inputs retained locally | Continuous archive-date coverage for this window; CAMEO-coded source-reported political interactions |
| France-filtered GDELT rows | 628,351 unique GDELT event IDs, 140/140 event dates, 100% with a source URL | A broad French-action retrieval pool, not campaign-event totals |
| Exact candidate-name actor slice | 2,155 records on 127/140 event dates | Candidate-name source discovery; actor coding includes Fillon, Juppé and Pécresse but misses other candidates |
| WCEP France-related summaries | 47 source summaries | A second discovery list; source summaries are not canonical occurrences |
| WCEP global context | 1,564 source summaries in the same 140 days | A wider shock/context discovery layer, not a complete news panel |
| Canonical occurrences in this window | 49 accepted annotations; 49/49 have supported ontology mappings | A curated lower bound and rule-compatibility check; independent review pending |
| WCEP context review | 20 summaries accepted as context supporting 21 occurrences; 3 excluded; 0 unresolved | Completed first-pass source/date review under the declared policy |
| GDELT candidate-actor rows | 2,155 rows reduced to 1,923 exact-metadata clusters; 232 repeated rows collapsed | Metadata-reviewed source candidates only; no cluster promoted to a canonical occurrence |

Raw GDELT archives are local and git-ignored. Their exact URLs and per-file
hashes are in the acquisition manifest. The filtered 459 MB JSONL preserves
event dates, actors, CAMEO codes, article/source counts, location and source URL.
The actor slice is available as JSONL and a spreadsheet-friendly CSV.

GDELT's daily event archive is CAMEO-coded and available by date; those codes
describe reported actor interactions, not the project's more specific campaign
occurrences. [GDELT's event archive](https://data.gdeltproject.org/events/) and
the [CAMEO codebook](https://parusanalytics.com/eventdata/cameo.dir/CAMEOlist.07b2.pdf)
are the source references. In the candidate-actor slice, code \`051\` occurs 155
times and event-root \`01\` occurs 310 times. These suggest endorsement and public
statement review queues, respectively; neither is an accepted campaign label.

## Ontology findings from the 47 WCEP summaries

The WCEP triage classified 8 rows as directly representable campaign events, 2
as compound supported events, 26 as context events, 3 as poll measurements, 4
as outside campaign scope, 3 as possible ontology gaps, and 1 as a standing rule
rather than an occurrence. Two compound summaries support separate occurrences
each. The canonical crosswalk now links 30 rows to one occurrence and 4 rows to
multiple occurrences. The 21 April attack recap links to the 20 April attack
instead of counting it twice.

The remaining 23 provisional context summaries have all been dispositioned:
20 are accepted as context evidence and yield 21 occurrences because one
summary documents two distinct actions; 3 are excluded under the written
relevance/severity rules. There are no unresolved context summaries. The three
exclusions are a Quebec City shooting charge, an Antwerp car incident, and a
Lille shooting; the reviewed evidence did not establish sufficient France or
campaign linkage or the policy's scale threshold. These decisions, like the
other annotations, still need independent review.

The 1,923 GDELT actor clusters were deduplicated and reviewed at the metadata
level. The queue contains 1,162 distinct source URLs and 127 event dates, but
article titles/text are unavailable in this archive slice. Exact normalized
URL comparison found no overlap with the WCEP source URLs. Actor/code metadata
alone cannot verify an occurrence, so none of these clusters was added to the
count series. They remain a prioritized source-retrieval queue, not evidence
that the daily count is complete.

The ontology review still identifies three areas to consider against simulator
scope:

1. **Primary voting opened** is distinct from a primary result. The current
   ontology has \`primary_result\` and \`primary_candidacy\`, but no vote-opening
   event.
2. **Campaign interruption** after a security shock is not represented as a
   campaign-state effect. Add an interruption event only if campaign activity
   being paused is part of the simulation target.
3. **Campaign phase closure** at the legal end of campaigning may be better
   represented as a known phase boundary than a sampled event.

Poll publications belong in the observation/forecast stream rather than the
generated-event count. The current broad context types cover the accepted
institutional, justice, economy, security and social context records.

## Counting policy and dated series

The machine-readable [counting policy](../../data/trajectories/historical/events/benchmark/counting-policy-france-2017-20-week.json)
defines one count as one atomic, source-supported real-world occurrence. It
counts supported campaign acts/procedural steps plus directly France-linked
institutional, legal, diplomatic and material context events meeting stated
security, disruption or transaction thresholds. It excludes recaps, polls,
standing rules, routine local crime, unrelated foreign events and unverified
GDELT coincidences. Compound summaries are split when they document distinct
acts; a multi-day event is assigned once to its first verified occurrence day.

The resulting [daily series](../../data/trajectories/historical/events/benchmark/france-2017-20-week-daily-canonical-counts.csv)
contains **49 canonical lower-bound events on 37 of 140 days**: 20
campaign-dependent and 29 planned-sequence/context events. Four source-verified
campaign occurrences were added in this pass: Asselineau's 10 March candidacy
announcement ([UPR press-conference record](https://upr.fr/medias/conference-de-presse-de-francois-asselineau-10-mars-2017/))
and Macron endorsements by de Rugy (22 February; [Le Monde](https://www.lemonde.fr/election-presidentielle-2017/article/2017/02/22/francois-de-rugy-se-rallie-a-emmanuel-macron-au-nom-de-la-coherence_5083520_4854003.html)),
Missika (27 February; [Le Parisien](https://www.leparisien.fr/paris-75/paris-75005/paris-jean-louis-missika-adjoint-d-anne-hidalgo-rejoint-emmanuel-macron-27-02-2017-6717246.php)),
and Hue (10 March; [Le Monde](https://www.lemonde.fr/idees/article/2017/03/10/robert-hue-pourquoi-je-soutiens-emmanuel-macron_5092418_3232.html)).
The [weekly series](../../data/trajectories/historical/events/benchmark/france-2017-20-week-weekly-canonical-counts.csv)
aggregates the same occurrences into 20 weeks. The other 105 dates have no
accepted annotation, which is **not** a verified zero. Complete observed totals
are null. CRPS is now calculated as an exploratory score against the annotated
lower bound, but it does not estimate fit to the complete historical event
process.

## Pipeline evaluation

The rule replay accepts **49/49** mapped occurrences under a dated,
event-scoped actor exposure fixture. The three-step Fillon legal thread advances from case
opening to investigation to charge, and the same-day Valls/Cazeneuve and Le
Roux investigation/resignation sequences are ordered only where the reviewed
sources establish that order. Replay validates that the event rules can accept
the annotated trail; it does not estimate whether the generator would produce
it or how probable the trail is.

The demo now gives positive weight to every observed campaign event type and
the historical replay applies dated actor status changes. Primary results
record an outcome and activate the named nominee. A separate state-aware audit
finds **20/20 campaign events have an exact actor/target option and positive
type weight**. This checks option support, not how likely a given date, type,
actor, target or sequence would be sampled. The actor roster is event-scoped;
primary and debate dates/participants are supplied from the retrospective trail,
so this is not a forecast or held-out test.

The separate 500-path mechanics run is marked \`mechanics_demo_not_forecast\` and
uses a current-feed proxy rate with uncalibrated impact hypotheses. Its mean of
412.3 events per 20-week path is not comparable to the 49 curated lower-bound
annotations because the event units and observation completeness differ. It is
a scale warning only, not a model score.

### Current-generator likelihood diagnostic

The reproducible [generator diagnostic](../../data/trajectories/historical/events/benchmark/historical-2017-20-week-generator-likelihood.json)
extends the demo's **2 campaign events/week** assumption to this 20-week
window. It yields mean 40; the probability of exactly the observed lower-bound
count of 20 is **0.0192%**, while P(N ≥ 20) is **99.982%**. The second number
allows additional unannotated events and says only that the raw count rate can
exceed today's known minimum. It does not show that the full event trail fits.

All **49/49** occurrences have type-level support in the demo; the supported
types include the current campaign and planned-sequence configurations. The
exact historical path likelihood is still unavailable: type-level support and
retrospective actor-option legality are not the same as a probability for the
observed type/date/actor sequence.

### Provisional count and type-distribution backtest

The reproducible [count-fit report](../../data/trajectories/historical/events/benchmark/france-2017-20-week-count-fit-diagnostic.json)
runs the project's Gamma-Poisson and Dirichlet-multinomial parameter sampler
against the 20 weekly campaign-dependent count bins. It includes a leave-one-
week-out comparison: fit on 19 weeks, predict the held-out week's count and
per-type counts, and score with marginal CRPS. Against the 20 currently
annotated campaign events, the fixed demo has mean weekly count CRPS **0.894**;
the leave-one-week-out posterior refit scores **0.670** (lower is better).
Macro mean type CRPS changes modestly from **0.0827** to **0.0793**. This
annotation-table score counts unannotated week/type cells as zero labels, so
it is only a score of the observed annotation series; it can penalize a
generator for producing events that the historical record did not capture.

Fitting all 20 weeks gives a Jeffreys posterior mean of **1.025 annotated
campaign events/week**, with a simulation-based 90% interval of **0.683–1.425**.
The posterior predictive total averages **20.51** (90% interval **11–32**).
Endorsement is the largest observed type (6/20); its posterior mean type share
is **25%**, with a predictive 20-week count interval of **1–11**. This is a
descriptive fit to the same incomplete trail, not a population rate estimate;
do not substitute 1.025 for the demo's 2/week as though annotation coverage
were complete.

To avoid treating missing annotations as verified zeros, the report also
calculates a leave-one-week-out censored score: in a week with annotations, the
generated counts must meet or exceed each observed type count; unannotated
weeks and type cells impose no constraint. On the 11 informative weeks, the
fixed demo has **9.05%** average probability of meeting all the week's typed
lower bounds, versus **4.21%** for the posterior refit (mean log scores −3.47
and −5.18, respectively). In this limited sense, 2/week gives more headroom
to cover known annotations. The all-window probability of meeting every
type/week lower bound is **2.79 × 10⁻¹⁷** for the fixed demo and **3.89 × 10⁻¹⁹**
for the in-sample posterior; these products are very strict joint stress
diagnostics, sensitive to the Poisson/type assumptions, and not probabilities
for the complete campaign trail.

The state-aware actor audit also reports the conditional product of uniform
actor/target choices given each event's observed type and date. Under its
retrospective option builder this factor is **3.84 × 10⁻²⁷** (log10 = −26.42).
It is dominated by endorsements: the fixture treats all 20 roster members as
potential endorsers and combines them with active targets, yielding roughly
200 choices per endorsement. The roster is incomplete and current state
semantics conflate campaign participants and non-candidate supporters, so this
number diagnoses an over-broad actor-choice model; it should not be read as the
historical trail probability. Debate and primary opportunities are also fixed
from the target trail. The useful finding is that none of the observed events
is impossible under the current option/state rules, while actor-choice
probabilities need a role-aware actor population before they can be calibrated.

The [blind day-level review packet](../../data/trajectories/historical/events/benchmark/independent-review/README.md)
prepares a separate coder to establish reviewed positives and zeros; the
current source frame remains incomplete and the sheet is not an independent
review result. We can now compare basic count/type forecasts and replay state
transitions, but we cannot claim to have scored the complete historical trail.

## Next evaluation step

The immediate model improvement is to split candidate/office-seeker state from
the broader supporter/endorser actor registry, then give event types their own
role-aware actor-option rules. After that, obtain independent review of
positive occurrences and sampled zero-event days from an explicit source frame.
With only this one campaign, scores remain development diagnostics; a different
campaign or held-out time window is needed to evaluate generalization.

## Artifacts

- [Reconstructed GDELT archive and output manifest](../../data/trajectories/historical/events/gdelt-events-fr-presidential-2017-window.manifest.json)
- [France-filtered GDELT event rows](../../data/trajectories/historical/events/gdelt-events-fr-presidential-2017-window.jsonl.gz); see the [corpus guide](../../data/trajectories/historical/events/README.md) for the reconstructed-provenance limitations.
- [Candidate-actor review CSV](../../data/trajectories/historical/events/gdelt-candidate-actor-review-2017-window.csv)
- [Candidate-actor review manifest](../../data/trajectories/historical/events/gdelt-candidate-actor-review-2017-window.manifest.json)
- [Deduplicated GDELT actor clusters](../../data/trajectories/historical/events/gdelt-candidate-actor-clusters-2017-window.jsonl) and [cluster manifest](../../data/trajectories/historical/events/gdelt-candidate-actor-clusters-2017-window.manifest.json)
- [WCEP ontology review sheet](../../data/trajectories/historical/events/benchmark/wcep-2017-20-week-ontology-review.csv)
- [WCEP-to-canonical crosswalk](../../data/trajectories/historical/events/benchmark/wcep-2017-20-week-canonical-crosswalk.jsonl)
- [Context review decisions](../../data/trajectories/historical/events/benchmark/wcep-context-review-decisions-2017-window.json)
- [Counting policy](../../data/trajectories/historical/events/benchmark/counting-policy-france-2017-20-week.json)
- [Daily and weekly canonical lower-bound counts](../../data/trajectories/historical/events/benchmark/france-2017-20-week-daily-canonical-counts.csv) and [manifest](../../data/trajectories/historical/events/benchmark/france-2017-20-week-daily-canonical-counts.manifest.json)
- [Historical rule replay](../../data/trajectories/historical/events/benchmark/historical-2017-20-week-rule-replay.json)
- [Current-generator likelihood diagnostic](../../data/trajectories/historical/events/benchmark/historical-2017-20-week-generator-likelihood.json)
- [Provisional count-fit diagnostic](../../data/trajectories/historical/events/benchmark/france-2017-20-week-count-fit-diagnostic.json)
- [Actor/state eligibility diagnostic](../../data/trajectories/historical/events/benchmark/france-2017-20-week-actor-state-eligibility.json)
- [Dated actor exposure fixture](../../data/trajectories/historical/events/benchmark/france-2017-20-week-actor-exposure.json)
- [Blind day-level independent-review packet](../../data/trajectories/historical/events/benchmark/independent-review/README.md)
- [Acquisition script](../../scripts/trajectories/gdelt_campaign_window.py)
- [Candidate review builder](../../scripts/trajectories/gdelt_candidate_review.py)
- [WCEP triage builder](../../scripts/trajectories/wcep_ontology_audit.py)
- [Source reconciliation and dedup builder](../../scripts/trajectories/reconcile_france_2017_window.py)
- [Daily-count builder](../../scripts/trajectories/build_france_2017_daily_counts.py)
- [Historical rule replay builder](../../scripts/trajectories/historical_trail_replay.py)
- [Actor/state eligibility builder](../../scripts/trajectories/historical_actor_state_eligibility.py)

