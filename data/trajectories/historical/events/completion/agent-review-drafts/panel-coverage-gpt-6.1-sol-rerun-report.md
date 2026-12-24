# Target panel coverage audit — refreshed readiness rerun

## Rerun reconciliation

The refreshed readiness artifact was re-read, and all receipt associations, cached-body SHA-256 checks, WCEP revision checks, HTML access re-extractions, source-frame reviews and secondary-document checks were rerun. The versioned ledger has **784 records**. Its **783 evidence records reproduce byte-for-byte** when matched to the original by `draftRecordId`; only the scope record changes `completion/window-readiness.json` SHA-256 and its content-derived record ID. Record ordering differs, so the complete ledger files are not byte-identical.

Readiness provenance:

- Original: `817fbd304ed93de9058293ccda0c56af1bb4cc034d5ba503560cfc6f03f37b61`
- Current: `7229adf870b5e392e220bc16f1688baa3bbdfb76ea2746e96a5e689a963e0c46`

Every other input hash recorded in the original scope is unchanged. The original ledger/report and canonical daily-panel/readiness artifacts retained their pre-rerun hashes throughout this work.

### Changed readiness counts

| 2022 readiness field | Original inspection | Refreshed artifact |
|---|---:|---:|
| `supportedCanonicalRows` | 13 | 15 |
| `ontologyGapRows` | 2 | 0 |

These mapping changes add no source-frame completion evidence. Target canonical totals remain 49 for 2017 and 15 for 2022. Both target windows retain `countReady=false`, `independentlyCompleteDays=0`, 140 days with hash-verified WCEP containers, and 1,680 unverified source-domain-days each. The 2022 gate still requires independent occurrence review. All source-coverage audit counts are unchanged: **280 missing complete days**, **3,360 missing complete outlet/day pairs**, **319 target-linked acquisition receipts**, **400 receipt/day associations**, **197 retrieved-HTML receipts**, **34/46 strict frozen-domain/day article-access associations**, and **zero cache-hash failures**. No complete source subset or valid zero is supported.

The original findings follow, with versioned artifact references.

Draft evidence ledger: `panel-coverage-gpt-6.1-sol-rerun.jsonl`. No canonical panel was edited. This is agent inspection, with independent day review still pending.

## Scope and readiness discrepancy

`evaluation-policy.json.targetCampaignIds` is exactly `fr-presidential-2017` and `fr-presidential-2022`. The completion pipeline explicitly uses 140 days ending the day before the first round:

| Campaign | Completion interval, inclusive | Missing complete days | Full benchmark interval | Full benchmark incomplete days |
|---|---|---:|---|---:|
| 2017 | 2016-12-04–2017-04-22 | 140 | 2016-09-01–2017-05-07 | 249 |
| 2022 | 2021-11-21–2022-04-09 | 140 | 2021-09-01–2022-04-24 | 236 |

The 485-day benchmark figure follows `campaigns.json`: `historical_benchmark.py:225–245` creates WCEP and GDELT rows for each full campaign day, and `derive_readiness` at lines 248–261 filters campaign IDs without shortening dates. The 280-day completion figure follows `historical_window_completion.py:29–38` and the explicit policy in `benchmark/france-presidential-20-week-window-expansion.json`. The evaluation policy anchors weeks at `campaign.start` and does not explicitly adopt the 20-week bounds. Thus 205 benchmark days are outside the completion subset; this is a scope mismatch to resolve before comparing readiness, rather than a demonstrated arithmetic error. No scope correction would make either panel ready.

## Verified accessible channels and day associations

All 280 WCEP day receipts have matching cached body hashes and page revision IDs. They demonstrate access to curated discovery containers. The two GDELT processing dates have original and translated GKG archives with matching hashes: **2017-01-25 12:00 UTC** and **2022-03-03 12:00 UTC**. These four files cover selected 15-minute intervals only. Neither discovery channel demonstrates complete outlet/day coverage.

The audit joined 319 acquisition receipts to target records and checked every available cached body hash; none failed. There are 400 receipt/day associations and 197 unique target-linked receipts classified as retrieved HTML. Other receipt statuses: 86 HTTP errors, 25 insufficient-text HTML responses, six responses exceeding cache limits, three retrieval errors, and two non-HTML responses pending review. Cached HTML was re-extracted to check access status. This verifies retrieval, not historical publication, event truth, or archive completeness.

The table lists accessible article associations under the strict resolved-domain frozen frame. Dates may be a WCEP listing day, provisional secondary-document anchor, prior draft onset, or canonical onset; each row in the ledger preserves that distinction. They must not be interpreted as verified daily incidence.

| Frozen domain | 2017 associated dates | 2022 associated dates |
|---|---|---|
| bfmtv.com | 2017-02-06 | 2022-01-15, 2022-01-19, 2022-01-30, 2022-02-03, 2022-03-02, 2022-03-03, 2022-03-10, 2022-03-14, 2022-03-21, 2022-04-03 |
| france24.com | 2017-04-01, 2017-04-22 | 2021-12-15, 2021-12-18, 2021-12-20, 2021-12-31, 2022-01-05, 2022-01-21, 2022-01-23, 2022-01-31, 2022-02-18, 2022-03-03 |
| francetvinfo.fr | No qualifying cached HTML association | No qualifying cached HTML association |
| lavoixdunord.fr | No qualifying cached HTML association | No qualifying cached HTML association |
| lefigaro.fr | 2017-01-14, 2017-01-29, 2017-02-05, 2017-02-23, 2017-03-18, 2017-03-20, 2017-04-04 | 2021-12-04, 2022-01-20, 2022-03-03, 2022-03-14 |
| lemonde.fr | 2017-01-14, 2017-01-24, 2017-01-29, 2017-02-03, 2017-02-05, 2017-02-06, 2017-02-22, 2017-02-23, 2017-03-10, 2017-03-16, 2017-03-20, 2017-04-04, 2017-04-16, 2017-04-18 | 2021-12-04, 2022-01-11, 2022-01-15, 2022-01-30, 2022-03-02, 2022-03-09, 2022-03-11, 2022-03-16, 2022-03-17, 2022-03-21, 2022-03-28 |
| leparisien.fr | 2017-02-27, 2017-03-18, 2017-03-20, 2017-03-28, 2017-04-04, 2017-04-05, 2017-04-20 | 2021-12-29, 2022-01-16, 2022-01-24, 2022-03-10, 2022-03-21, 2022-03-31, 2022-04-05 |
| liberation.fr | No qualifying cached HTML association | No qualifying cached HTML association |
| ouest-france.fr | 2017-03-28, 2017-04-05, 2017-04-20 | No qualifying cached HTML association |
| publicsenat.fr | No qualifying cached HTML association | 2022-01-11, 2022-01-30, 2022-02-13 |
| rfi.fr | No qualifying cached HTML association | 2021-12-28 |
| sudouest.fr | No qualifying cached HTML association | No qualifying cached HTML association |

This yields **34** strict frozen-domain/day article associations in 2017 and **46** in 2022. Another 18 receipt/day associations record exact redirects from historical `francetvinfo.fr` URLs to `franceinfo.fr` hosts; the ledger preserves them separately as historical-domain alias evidence. Frozen-domain queries and archive access still require reconciliation. Accessible official and other publisher URLs are also retained in the ledger, with exact receipt IDs, requested/resolved URLs, access outcomes, cache hashes and date provenance.

Three prior publisher-body reviews have source-supported day evidence for provisional positive occurrences:

| Day | Receipt | Support |
|---|---|---|
| 2021-12-15 | `fetch:afc3831d7e54fdb7a1643493` | France 24 report on older-adult health-pass rule implementation |
| 2022-02-06 | `fetch:89889e37318356b4dcce89e0` | BBC report on Macron’s statement before Moscow talks |
| 2022-02-14 | `fetch:e576e040d5986c16b7be0c7f` | BBC report on the Saint-Laurent-de-la-Salanque explosion/fire |

Their cached bodies were inspected and match the recorded dates. They may support lower-bound occurrence proposals after scope, duplicate and independent coding review. They do not support complete positive daily totals. The ledger also references 40 prior different-model event proposals without adopting their acceptance as canonical day completion.

## Missing coverage and smallest complete subset

Every completion date in both intervals remains missing a complete declared panel: **280 days and 3,360 frozen outlet/domain-days**. Exact missing dates are enumerated in the ledger campaign summaries. All target canonical panel rows have `sourceReceipts=[]`, `sourcesChecked=[]`, `sourceFrameVerified=false`, `searchStoppingRuleSatisfied=false`, `panelComplete=false`, `completeObservedTotal=null`, pending independent status and no two coder identities. The day-coding CSVs remain blank templates.

The 24 prior source-panel audit records all have `archiveCoverageVerified=false`: 15 historical source selections and nine historical-domain alias reviews needed. No outlet/day receipt demonstrates completed pagination plus frozen queries, failure reconciliation and duplicate/event coding. **No nonempty frozen source-frame subset appears complete.** WCEP alone is a complete cache of the selected containers; it cannot be substituted for an outlet frame or used to certify a day.

Provenance anomaly: `gdelt-events-fr-presidential-2017-window.manifest.json` internally declares `gdelt-1.0-france-non-election-2018-20w`, window 2018-01-01–2018-05-20, and 2018 archive URLs. Its name must not be treated as 2017 collection evidence.

## Evidence required for readiness

1. Freeze one intended date scope and reconcile the full-campaign and 20-week reports. Freeze historical domains/aliases, archive snapshots, query/entity families, counting/atomicity rules and stopping criteria. Declare the institutional/campaign-record channels precisely.
2. For every intended source/day, retain query URLs, parameters and timestamps; all result pages/cursors; terminal-pagination proof; access outcomes and body hashes; and resolution of failed, blocked, redirected or truncated requests. Reconcile duplicates and code atomic occurrences.
3. Have separate coders review each complete day, record actual provenance and adjudicate disagreements. A zero needs all frozen source/query channels searched, failures resolved, completion receipts and agreement by two separate coders. Otherwise keep total null and panelComplete false.
4. Reconcile proposed events with canonical IDs, dates, scope and ontology. Complete counts must match independently accepted occurrence totals. As-of evaluation additionally needs verified first-known times; actor-hazard/incidence evaluation additionally needs verified at-risk exposure.

No row in this draft ledger proposes `panelComplete=true`, a complete positive count, or zero.
