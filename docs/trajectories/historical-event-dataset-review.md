# Historical campaign event data: source review and first corpus

Research and repository review: **8 December 2026**.

Follow-up implementation: the [structured benchmark guide](historical-benchmark.md)
and [47-occurrence review sheet](../../data/trajectories/historical/events/benchmark/review-sheet.md)
describe the new annotation, source, coverage and readiness layers. The original
discovery counts below remain unchanged.

## Decision

Build a layered dataset: **a reviewed occurrence log, a broader news-retrieval
corpus, and a source/day observation ledger**. Use Wikipedia/WCEP as a bootstrap
and cross-check; use historical news archives to recover routine campaign activity
and missing milestones. No source investigated provides a ready-to-fit, complete
French campaign log in our ontology. Do not fit our weekly sampler to article
counts or Wikipedia's selected milestones.

The first reproducible corpus is now in
[`data/trajectories/historical/events/`](../../data/trajectories/historical/events/README.md).
It contains **454 France-related WCEP source records**, **16,879 global-context
records**, **523 distinct linked news URLs**, the BnF's **54,394 source selection
records**, and **987 GDELT article metadata records** from four archive probes.
These quantities describe different units and must not be added as event counts.

## Existing datasets and archives investigated

| Source | Coverage and unit | Access checked | Use and decision |
| --- | --- | --- | --- |
| [WCEP research dataset](https://github.com/complementizer/wcep-mds-dataset), [ACL paper](https://aclanthology.org/2020.acl-main.120/) | English event summaries with cited news and automatically retrieved Common Crawl articles; published dataset covers 2016–2019 and includes the 2017 campaign | Public repository and download links inspected; original research dataset itself not downloaded | Best existing match for event-to-article clustering. General world-news selection misses routine French activity. Build a broader WCEP extraction across campaign years; that extraction is delivered here, not a copy of the published dataset. |
| [WikiEvents 2020–2022](https://www.fdr.uni-hamburg.de/record/11447) | Structured WCEP events, entity links, locations and raw HTML; 2 GB JSON-LD ZIP, CC BY-SA 4.0 | Metadata and license verified; direct ZIP request returned HTTP 403 here | Useful ready-made 2022 event/entity resource. Not fully downloaded or validated; direct WCEP API extraction worked as a smaller alternative. Same editorial selection bias. |
| [Wikipedia Current Events Portal](https://en.wikipedia.org/wiki/Portal:Current_events), French election pages and year chronologies | Dated summaries, campaign narratives, links to contemporary sources | API downloaded 52 monthly English WCEP pages; French campaign page/API availability also probed, without claiming extraction of its narrative | Best no-key bootstrap for salient events and source references. French campaign timelines should supplement WCEP during annotation. Retrospective edits and daily listing dates cannot establish what was knowable at a forecast cutoff. |
| [GDELT raw files](https://www.gdeltproject.org/data.html), [GDELT 2.0](https://blog.gdeltproject.org/gdelt-2-0-our-global-world-in-realtime/) | Article metadata, named entities and themes; separate CAMEO-coded event/mention tables; GDELT 2.0 starts February 2015 | Four historical GKG ZIPs downloaded and parsed successfully: original and translated feeds at 2017-01-25 12:00 and 2022-03-03 12:00 UTC | Preferred open route for scaling 2017/2022/2024 news discovery. Backfill continuous dates, both feeds. GKG records and CAMEO IDs are not canonical campaign events. GDELT 1.0 is a separate, less comparable option for older campaigns. |
| [Event Registry / NewsAPI.ai plans](https://newsapi.ai/plans), [API documentation](https://eventregistry.org/documentation?tab=introduction) | Article search, semantic entities and clustered news events; advertised history since 2014 | Public docs verified; no credential used, no subscription purchased, no archive search executed | Most promising paid alternative for 2017/2022. The public 5K plan is $90/month; archive searches cost more tokens than recent searches. Run a small French-source/known-event coverage pilot before a bulk purchase. Provider clusters still need ontology review. Distinct from NewsAPI.org. |
| [Media Cloud](https://www.mediacloud.org/documentation/search-api-guide), [FAQ](https://www.mediacloud.org/documentation/faqs), [errata](https://www.mediacloud.org/documentation/errata) | Searchable news metadata and URL export; coverage begins when a source was collected | Docs inspected; no authenticated query executed | Worth a parallel coverage pilot. Full publisher text is not exported. Historic French source coverage must be measured, not assumed. Pre-2023 legacy source attribution has documented errors, including stories misattributed to google.com. |
| [BnF electoral web collections](https://www.data.gouv.fr/datasets/collectes-du-web-electoral-par-la-bnf), [API catalogue](https://api.bnf.fr/fr/liste-des-adresses-url-des-collectes-du-web-electoral-par-la-bnf) | Curated campaign website universe across 2002–2024: candidates, parties, media, observers and public commentary | 5.57 MB ZIP downloaded; all 14 CSV files parsed: 54,394 rows / 48,561 distinct URL strings | Strongest French historical source frame found. Delivered as a normalized catalogue. A site list is not a news corpus; archived contents require BnF/partner research access. Source selections are pluralistic but explicitly not exhaustive. |
| [Common Crawl News](https://commoncrawl.org/blog/news-dataset-available) | Raw multilingual news WARC files from 2016 onward | Official release and monthly file listing documentation inspected; WARC bulk download not performed | Recovery route for article text and dead links. Use the actual multilingual archive; do not assume a small English-only `cc_news` derivative provides French campaign coverage. WARC crawl dates are not necessarily publication dates; extraction and deduplication are substantial work. |
| [ICEWS](https://doi.org/10.7910/DVN/28075), [download client](https://github.com/andybega/icews) | Machine-coded actor/action/target interactions, historic data from 1995 | Dataset landing page challenged this client; public client documentation inspected, which reports discontinuation in April 2023 | Supplement for older political/context events, not a campaign action census. Does not cover 2024. CAMEO mapping and English/news selection need independent auditing. No data downloaded. |
| [ACLED coverage](https://acleddata.com/methodology/countrytime-period-coverage), [European release](https://acleddata.com/press/acled-expands-coverage-all-europe) | Demonstrations and political violence; France from January 2020 | Official coverage checked; no account or data download | Useful specialist supplement for social/security context in 2022/2024, not candidacies, proposals, debates or routine visits. Check account/license conditions before integration. |
| [EventKG](https://eventkg.l3s.uni-hannover.de/data.html) | Multilingual event knowledge graph with temporal/entity relations and downloadable RDF | Download catalogue inspected; no bulk extraction | Useful for entity resolution and prominent historical milestones. Not an observation ledger or a campaign-frequency sample. |
| [StoryNetworks](https://github.com/sumilab/dataset), [paper](https://sumilab.github.io/web/pdf/2025/tpdl2025_machizawa.pdf) | WCEP-derived 2016/2017 events with manually annotated dependencies | Paper/repository inspected; no download or French-subset evaluation | Potential test bed for event-thread dependency extraction, not a fitted French legal-stage transition table. |
| [CNRS Présidentielle2017](https://huggingface.co/datasets/datasets-CNRS/corpus-presidentielle2017) | 44,979 political tweets, collection beginning September 2016; CC BY-SA 4.0 | Dataset card inspected | Actual election corpus, but social messages rather than verified news occurrences. Supplement for statements and attention; no tweet-volume-to-event-rate substitution. |
| [NewsAPI.org](https://newsapi.org/pricing) | News search; free plan reaches one month, standard paid plans reach five years; full article text unavailable | Official pricing/FAQ verified | Poor choice for the historical core as of December 2026: 2017 and early-2021 precampaign coverage fall outside the standard five-year archive. Enterprise history would need separate verification. |

The repository's existing [D'après les sondages pilot](../../data/trajectories/historical/README.md)
has 15 listed 2017 events and zero for 2022. Keep it as an independent chronology
cross-check and poll baseline, not a training census. BnF/INA audiovisual archives,
press databases such as Europresse/Factiva, candidate calendars and official
legal/electoral decisions can add valuable primary evidence, but no bulk access
or export rights were established in this pass.

## What was actually built

The WCEP importer preserves the individual leaf descriptions and their parent
topic context; it does not count the topic heading as another event. Each row
retains listing date, source category, news URLs, Wikipedia entity URLs, page
revision, an exact-response SHA-256 in the manifest, and an unreviewed status.
A broad France/French/actor filter selects candidates; unrelated French news is
retained for adjudication. External publisher URLs are excluded from that filter
so an unrelated France24 story does not become French political evidence.

| Campaign | Research window | France-related records | Parsed daily containers / window days |
| --- | --- | ---: | ---: |
| 2002 presidential | 2002-01-01 → 2002-05-05 | 4 | 52 / 125 (incomplete) |
| 2007 presidential | 2006-09-01 → 2007-05-06 | 54 | 248 / 248 |
| 2012 presidential | 2011-09-01 → 2012-05-06 | 78 | 249 / 249 |
| 2017 presidential | 2016-09-01 → 2017-05-07 | 79 | 249 / 249 |
| 2019 European | 2019-01-01 → 2019-05-26 | 35 | 146 / 146 |
| 2022 presidential | 2021-09-01 → 2022-04-24 | 141 | 236 / 236 |
| 2024 European | 2024-01-01 → 2024-06-09 | 40 | 161 / 161 |
| 2024 legislative | 2024-06-09 → 2024-07-07 | 26 | 29 / 29 |

Campaign counts overlap on 9 June 2024; the union has 454 distinct source records.
A successfully parsed daily container does not establish complete event coverage,
and an empty selection does not establish zero political events. The 2002
extension is intentionally incomplete and causes the importer to return a
nonzero coverage status. Raw source caching enables deterministic offline
rebuilds; parent revision IDs alone do not freeze Wikipedia transclusions.

Two concrete checks demonstrate the remaining gaps:

- WCEP contains Jadot's **23 February 2017** withdrawal in support of Hamon and
  Bayrou's **22 February 2017** alliance with Macron. The Bayrou description says
  he dropped out, while [the contemporary Reuters account](https://noticias.uol.com.br/ultimas-noticias/reuters/2017/02/22/centrista-frances-bayrou-oferece-alianca-a-candidato-independente-macron.amp.htm)
  describes a decision not to run. Keyword classification would risk applying an
  active-candidate withdrawal transition to a non-candidate.
- The extracted 2022 window contains no Macron candidacy-announcement record on
  **3 March** and no runoff-debate record on **20 April**, although these are
  documented by [Reuters](https://www.latribune.fr/depeches/reuters/KCN2L02JI/france-macron-annonce-sa-candidature-a-la-presidentielle.html)
  and [the televised debate report](https://www.lemonde.fr/politique/article/2022/04/20/debat-macron-le-pen-ce-qu-il-faut-retenir-du-debat-d-entre-deux-tours-de-la-presidentielle_6123018_823448.html).
  These are diagnostic examples, not a measured corpus recall score.

GDELT probes read **15,338 raw rows** across four ZIPs and retain 987
France-related article URLs. They verify historical download and parsing only.
They cover two selected 15-minute timestamps, not whole days. Both native and
translated feeds matter for French source coverage. GKG title metadata was
[added in September 2019](https://blog.gdeltproject.org/unescaping-article-titles-in-the-gkg-2-0/),
so absent 2017 titles are preserved as null rather than reconstructed from URLs.

## Pipeline review: what historical evaluation needs to control

The current path is a solid mechanical scaffold: planned sequences apply before
campaign draws, state validity is recomputed after each event, occurrence IDs and
generation keys prevent reapplication, and `mixed_feed` fits are rejected by the
campaign sampler. The example's rate and type mix remain explicit assumptions.

| Priority | Finding | Dataset requirement and evaluation |
| --- | --- | --- |
| High | **Observed count rate versus state-dependent thinning.** `estimate_event_rates` uses N / calendar weeks; `simulate_campaign_week` discards slots for unavailable types. Fitting observed counts as an attempted-event rate and then thinning can undergenerate those occurrences. | Reconstruct eligibility before each event and record candidate/type risk exposure. Choose an explicit conditional hazard model or a likelihood that includes the simulator's availability process; score accepted occurrences, not only requested slots. Compare with a count-preserving baseline before changing the implementation. |
| High | **One stationary campaign-wide rate/type mix.** `EventOccurrence.phase` is stored, but the fitted model pools phases. | Label nomination, pre-first-round and runoff periods. Compare pooled, phase-conditioned and time-to-election models on held-out campaigns. Evaluate weekly predictive log scores, zero-week frequency, type counts, intervals and burstiness. Do not infer a better count distribution from the existing 2026 mixed feed alone. |
| High | **Source selection is confounded with incidence.** Headlines, GKG rows, Wikipedia summaries and retained feed stories are different sampling units. | Keep articles and occurrences in separate tables, link many-to-many, audit duplication/splitting, and record source/day collection status. Freeze the collection policy before comparing campaign frequencies. No unreviewed candidate record is fit-eligible. |
| High | **Risk of hindsight in state replay.** Final ballot rosters omit people who withdrew or failed qualification; retrospective page text can contain later outcomes. | Build dated candidate/person/party registries including unsuccessful contenders. Keep `occurredAt`, `publishedAt`, `firstKnownAt` and `retrievedAt` separate. Replay only facts knowable at the cutoff; preserve uncertainty where publication/availability cannot be established. |
| Medium | **Legal follow-up rates are not independent arrivals.** The schedule simulator uses assumed weekly Markov stage probabilities and initial-state actor selection. | Annotate legal matter IDs, stage transitions, dates first known, time since stage entry and right-censoring. Fit arrivals separately from stage-duration hazards. Do not count opened/investigation/decision/appeal as four independent case arrivals. Check the exogeneity assumption against real histories. |
| Medium | **Within-type actor/fixture selection is delegated to callbacks.** There is no learned historical actor/context model. | Store actor IDs, location, proposal/topic and fixture IDs. Evaluate actor allocation and unique fixtures as well as type totals. Flag ontology gaps such as non-candidacy explicitly rather than forcing a withdrawal label. Known announced debate fixtures deserve a distinct scheduling/conditioning decision. |

These findings are documented, not silently patched into the sampler. A reliable
benchmark must precede empirical parameter changes. No numerical event-impact
or causal labels can be inferred from this event corpus or nearby poll changes.

## Data contract for the reviewed layer

Keep the delivered source records immutable. Add a separate adjudication layer:

- **Occurrence:** canonical `occurrenceId`, campaign memberships, actor IDs,
  `subjectId`/fixture ID, ontology version and type, date or date interval,
  sequence/thread ID, stage, planned-sequence role (arrival/follow-up/known fixture),
  generation mode, and factual source citations.
- **Evidence:** source record/article IDs, exact source URLs, publication and
  retrieval timestamps, earliest verifiable availability time, supporting text
  location, date precision, conflicts and reviewer decisions. A single article
  can contain multiple occurrences; multiple articles can describe one occurrence.
- **State/risk:** initial roster and dated status changes, pre-event eligibility,
  candidate-days/type-days at risk, and excluded or ambiguous state transitions.
- **Observation:** campaign/source/day coverage, query version, pages retrieved,
  pagination completion, source availability, failures and explicit unknowns.
  Known negative reviewed days are distinct from days with no returned rows.
- **Review:** independent labels on an initial stratified sample, adjudicated
  disagreements, confidence, exclusion reasons and unsupported ontology types.
  Do not auto-promote a source record solely because an LLM returned valid JSON.

## Recommended acquisition and evaluation sequence

1. **Start with 2017 and 2022 presidential campaigns.** Join WCEP references,
   the existing 2017 chronology, French campaign timelines and BnF candidate/media
   source lists. Verify all candidacies/non-candidacies, withdrawals, endorsements,
   nomination results, debates and main legal milestones against dated evidence.
   Add routine visits/proposals/statements from a declared, balanced source panel.
2. **Backfill news continuously.** Preferred open route: GDELT GKG through
   partitioned BigQuery queries; a query template is in
   [`historical-gdelt-backfill.sql`](../../scripts/trajectories/historical-gdelt-backfill.sql).
   It has not been executed. Dry-run it, bound dates and bytes billed, inspect
   samples, and export both original-language and translated coverage. The raw
   ZIP downloader proves access without requiring cloud credentials, but scanning
   every 15-minute global file is much less efficient for months of coverage.
3. **Test archive alternatives before committing resources.** For Event Registry
   and Media Cloud, compare known milestones and randomly selected routine days
   by source, language and campaign. Verify account-specific history, full-text
   access, pagination, fees and redistribution terms. No provider has yet passed
   this project-specific comparison. Recover missing text with source pages or
   archival captures where access permits.
4. **Review a stratified annotation pilot before scaling extraction.** Include
   all event families, both presidential campaigns, busy/quiet weeks, weakly
   covered actors and negative examples. Measure event matching, date accuracy,
   deduplication and ontology disagreement; lock a coding guide and collection
   threshold. Sample review cases independently of poll movements.
5. **Evaluate by campaign, not random article split.** Use older presidential
   campaigns for development and reserve an entire later campaign for final
   scoring after annotation/query/model choices are frozen. Keep 2024 European
   and legislative data as separate transport checks. The sparse 2002 material
   is historical context, not a frequency-training window. Report coverage
   sensitivity, accepted-event predictive scores and invalid-transition rates.

The best next deliverable is a reviewed 2017/2022 occurrence-and-observation log,
not a larger unlabelled article count. This pass supplies the open bootstrap,
archive feasibility evidence, source frame and reproducible acquisition code.

## Verification

The trajectory test suite, including importer tests, passes: **105 tests**. New checks cover
leaf/context extraction, old/new heading layouts, source-link isolation, stable
source IDs, overlapping windows, missing-day reporting, deterministic offline
outputs, BnF CSV interpretation and GKG column/title parsing. The corpus was rebuilt from
cached inputs and output digests compared. No paid API, BigQuery job, production
ingestion, rate fit or model parameter change was performed.
