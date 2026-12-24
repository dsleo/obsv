# Historical event benchmark preparation

**17 December input reconciliation:** The [incidence input bridge](../../data/trajectories/runs/historical-incidence-input-bridge-2026-12-17-v2/summary.json) checks the saved benchmark and completion artifact hashes, and reconciles every actor proposal key to the canonical risk register. It found 33 matching proposals: 20 have a partial 2017 window and 13 have dated-only or partial intervals; none supplies a complete campaign history and full type exposure. The reconciled panel contains 485 days and no complete daily totals. The bridge is diagnostic and does not promote those proposals into the incidence fitter. Its prior v1 report incorrectly reported zero proposal rows because it read the wrong JSON field; use v2. The owner accepts the existing coverage and exposure processes, so these missing values are an input availability issue rather than a request for new independent review of those processes. The canonical gate retains its older review policy; first-known times remain a separate prerequisite for as-of claims.

**Owner-accepted source target, 16 December 2026:** The separate [source-listing benchmark](../../data/trajectories/runs/france-wcep-listing-benchmark-2026-12-16-v2/summary.json) now gates the existing WCEP extraction against its source IDs and the manifest's recorded daily-container coverage over each 140-day window in 2007, 2012, 2017 and 2022. It verifies the frozen manifest and derived source hashes; it does not reparse every archived container. All four source-listing windows pass; 2012, 2017 and 2022 are scored using earlier campaigns only. Mean CRPS is 1.4409 for the full-prefix baseline and 1.4926 for Option 1 (lower is better). These are retrospective selected-listing counts, not real-world event counts; the campaigns were previously inspected, so they are not pristine holdouts. The canonical incidence gate below remains separate because its complete day-level counts and full actor exposure inputs are absent. The owner has accepted the existing coverage/exposure process and has not requested additional independent review.

Updated **12 December 2026**. Start with the generated
[78-occurrence review sheet](../../data/trajectories/historical/events/benchmark/review-sheet.md)
and [machine-readable readiness report](../../data/trajectories/historical/events/benchmark/readiness.json).
The earlier [source survey](historical-event-dataset-review.md) records how the
discovery corpus was obtained.

## What this preparation adds

- **10 French campaign/primary/biographical source documents**, with **1,490
  attributable passages**, section names, candidate table context, Wikipedia
  revisions, exact cached-response hashes and cited publisher URLs.
- **78 deliberately selected occurrences**: 59 for 2017 and 19 for 2022,
  covering nominations, candidacy announcements, withdrawals, endorsements,
  debates, visits/rallies, statements, proposals, legal steps and external shocks.
  These are factual annotations checked by this agent against the cited passages
  or publisher pages. They are **not independently adjudicated gold labels**.
- **29 actor identities**, including unsuccessful primary candidates,
  withdrawn contenders, non-candidates and a surrogate. Final ballot membership
  is explicitly retrospective and must not be used as an earlier campaign roster.
- **2,886 campaign/day/channel records** distinguishing parsed WCEP days,
  missing containers, GDELT archive probes and dates not collected. (Dated note, 18 December 2026: GDELT 1.0 daily event archives are collected for the 2017 window, 140/140, and for the 2018 and 2023 non-election windows, where 2023 has one unknown date; these are unadjudicated, so the "not collected" wording applies only to campaign-day records.) None is
  silently marked a verified zero-event day or a complete observation panel.
- A proposed **12-source news panel**, checked against the BnF's 2017 and 2022
  source catalogues. Missing domain matches are unresolved alias/source-frame
  issues, not proof that the outlet was absent. Archive coverage remains unverified.
- Normalized source records, URL candidates and many-to-many evidence links,
  plus a prioritized review queue and an explicit risk register.

Across the full bundle, **78 occurrences have supported ontology mappings** and
**78 exact-date replay input shapes** are prepared; the two former interval dates
now use source-supported onset dates, and the two broadcast-interview fixtures
use the explicit `campaign_interview` type. Six formerly broad/lossy cases now have explicit
campaign mappings; see the
[coverage and scoring decision](counts-and-structural-targets.md). No
generator paths were scored and no rate, type-mix or legal-duration parameters
were fitted in this preparation. Compiling a valid input shape checks the data
contract; it does not establish that the model reproduces a campaign.

For the focused 2017 window, see the [dated daily and weekly lower-bound series](../../data/trajectories/historical/events/benchmark/france-2017-20-week-daily-canonical-counts.csv),
its [counting policy](../../data/trajectories/historical/events/benchmark/counting-policy-france-2017-20-week.json),
and the [20-week evaluation report](historical-2017-20-week-evaluation.md).
Those counts are accepted annotations, not complete observed totals; rate-fit
and CRPS eligibility remain false.

## Source and annotation layers

Authoritative editable files live under
[`data/trajectories/historical/events/`](../../data/trajectories/historical/events/README.md):

| File | Meaning |
| --- | --- |
| `enrichment-sources.json` | French source-document inventory and campaign memberships |
| `source-documents.jsonl`, `enrichment-manifest.json` | Retrieved document provenance, counts, hashes and source failures |
| `evidence-passages.jsonl.gz` | Normalized CC BY-SA Wikipedia passages, including original table context and reference links |
| `annotations/actors.json` | Stable actor IDs and retrospective ballot memberships |
| `annotations/occurrences.json` | Canonical factual occurrences, dates, evidence references, mapping decisions and review provenance |
| `annotations/publisher-verifications.json` | Eight short publisher/first-party inspection receipts; publication dates/times where verified, short excerpts, access failures and pending independent review |
| `annotations/adjudications.json` | Explicit conflicts and agent decisions; original source records remain unchanged |
| `source-panel.json` | Proposed source frame and the coverage stopping rule |
| `evaluation-policy.json` | Phase/week conventions, review rules, split policy and evaluation prerequisites |

Derived files are under `benchmark/`. `articles.jsonl.gz` is a table of
**unverified reference URLs**, including news links, official documents and other
citations; its row count is not a count of verified news articles. URL identity
removes fragments and known tracking parameters only. Unknown query parameters,
HTTP versus HTTPS and different publishers stay distinct. Syndicated articles
are not collapsed into one occurrence automatically.

`prepared-replay-inputs.jsonl` separates the event type, actors, fixture details,
generation scope and legal-sequence role. Its local required statuses are the
model's **declared preconditions**, not a reconstructed continuous historical
state. Same-day order generally remains unknown. Do not treat file ordering as
a supported order of intraday or intraweek events. Date intervals spanning weeks
retain a week range instead of acquiring an invented exact week.

## Corrections that matter for evaluation

1. **GDELT identifiers collide.** The downloaded translated slices contain
   **31 upstream ID collision groups** linking different articles. Source record
   IDs now hash the archive member and exact row. The original GKG ID and archive
   member are preserved; all 987 article metadata records remain available.
2. **Bayrou did not withdraw an active candidacy.** His 22 February 2017
   non-candidacy and Macron alliance are distinct public acts. Endorsement maps
   to an existing type; `non_candidacy` now records the declaration without
   changing standby status to withdrawn.
3. **Jadot's dates describe different steps.** The 23 February withdrawal
   announcement and the agreement ratification after the 24–26 February
   consultation are distinct occurrences. The older chronology's 26 February
   withdrawal entry is retained as a conflicting/ambiguous record.
4. **A charge is not a verdict or disqualification.** Fillon's 25 January case
   opening, 24 February formal judicial investigation and 14 March charging step
   remain distinct. `charge_issued` advances the existing investigation to
   charged, without a court verdict, disqualification or independent case arrival.
5. **Appearance formats matter.** The 2022 France 2 interview fixtures are not
   labelled debates. Two Whirlpool visits by different candidates on 26 April
   2017 have distinct fixture identities despite sharing a location.
6. **Publication is not first knowledge.** Fillon allegations appeared in an
   edition dated 25 January but were announced on 24 January. Macron's retirement
   measure was discussed before its formal 17 March presentation. Neither record
   claims that its occurrence day was the first moment the news was knowable.
7. **Secondary sources can contain factual errors.** The main 2022 election
   narrative calls 2 March Taubira's sponsorship deadline. The dated withdrawal
   report identifies 4 March. The erroneous deadline claim is quarantined;
   withdrawal remains dated 2 March and is not labelled legal disqualification.
8. **A surrogate is not a presidential candidate.** Macron is the policy-owning
   actor of the 10 March retirement announcement; `announcer_id` retains Attal
   as speaker. The 17 March presentation is a separate occurrence concerning the
   same policy subject. Version 2 preserves prior mappings in `mappingHistory`.

## What can be evaluated next

| Task | Current status |
| --- | --- |
| Referential integrity, provenance and input shape validation | Implemented and checked |
| Event-rule checks against declared local states | 78 exact-date mapped inputs prepared; 45/45 accepted in the focused 2017 oracle replay |
| Unsupported historical action types | The two broadcast-interview fixtures now map to `campaign_interview` |
| Total and per-type event-count prediction | Window-level count CRPS is intended; current 2017 counts are lower bounds, not a complete target |
| Historical forecasting with knowledge cutoffs | Gated: occurrence dates do not establish first-known timestamps |
| Held-out causal/event-impact evaluation | Not supplied by these data |

The current incidence-fitting loader still applies its conservative whole-window
readiness gate: **485 target campaign days** lack a reconciled declared source
panel and **33 actor/campaign risk entries** remain unknown. Attal is retained
in the actor registry as a speaker, rather than a candidate at risk of campaign
transitions. These fitting gates do not prohibit event-rule tests or descriptive
count checks. Count CRPS itself does not require actor eligibility histories;
those are needed when fitting actor/state-dependent hazards. Systematic sampled
windows can provide a count benchmark without collecting every campaign day.
An independent coding pass remains pending for all 78 occurrences.

Accepted daily counts and actor/type exposure histories now have a canonical
ingestion path: see the [reviewed input contract](historical-reviewed-inputs.md).
The builder hashes these optional inputs, validates them and keeps WCEP/GDELT
discovery records separate. No reviewed daily or risk input file is present in
the current bundle, so this code path does not change the current readiness result.

The intended train/test boundary is 2017 for development and 2022 for later
campaign-level scoring after coding, query and model choices are frozen. Both
campaigns have already been inspected for acquisition, so this is not a blinded
discovery holdout. The 2024 campaigns remain separate transport checks.

## Rebuild and verify

No third-party Python packages are needed:

```sh
# Fetch/resume French source documents; use --offline to rebuild from local cache.
npm run data:historical-enrich

# Build the structured bundle from saved discovery/enrichment artifacts.
npm run data:historical-benchmark

# Read-only verification of all saved inputs, outputs, builder and ontology hashes.
npm run data:check-historical-benchmark

# Includes contract, semantic-label, date, identity and readiness regression tests.
npm run test:trajectories
```

`python3 -m scripts.trajectories.historical_benchmark --require-incidence-ready`
returns **2** while incidence prerequisites remain unmet. This is an evidence
readiness result, not a failed structural build. The training-data loader
recomputes readiness and refuses incomplete inputs; it does not trust a stale
saved boolean. Legal follow-ups are kept separate from arrival-rate data.

To revise annotations, keep the exact evidence passage IDs, record the reviewer
and factual basis, preserve conflicts, and rebuild. Independent acceptance needs
a distinct named reviewer; changing a fit-eligibility boolean cannot enable a fit.
For a genuine independent coding pass, assign dates, participants, action types
and occurrence identity before comparing with the agent's labels, then adjudicate
disagreements. Full article collection, source/day reconciliation and a dated
roster are separate work from accepting individual labels.

Raw Wikipedia responses stay in the local git-ignored `raw/enrichment/` cache.
Normalized CC BY-SA source passages are distributable with the recorded
attribution and license. Publisher receipts contain short excerpts only and do
not grant republication rights for full articles.
