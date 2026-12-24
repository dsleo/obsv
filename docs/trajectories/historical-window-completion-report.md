# Historical window completion attempt and comparison status

10 December 2026. **A WCEP listing comparison is complete; all-event historical windows remain unvalidated. Option 2 is deferred.**

The original multi-window comparison of all qualifying real-world events remains blocked by incomplete daily incidence panels. A separate WCEP-only comparison now uses a defined source-native target: weekly counts of France-candidate summary rows on archived WCEP pages. It produced cross-campaign scores, but measures prediction of WCEP listings rather than all historical events. The old 2017 annotation-series diagnostic remains separate.

## Work completed

- Audited access to 587 distinct evidence URLs, including existing queues, selected dated campaign/year passages, existing publisher verifications, the explicit Ukraine global-shock exception, and fifteen curated alternative-source targets. Each URL has a retrieval outcome. Original bodies are retained in the ignored local raw cache with hashes where they fit the acquisition limit; retrieval time is not historical publication or first-known time.
- Collected ten secondary source documents containing 1,374 attributable passages, including new 2007 election and six France-year sources. The French 2012 election page timed out twice; an explicitly English-language 2012 election page was acquired instead. Both failed attempts are retained rather than hidden.
- Extracted 202 window-relevant dated discovery passages. These are leads, not 202 atomic events: a paragraph can contain schedules, historical comparisons or several acts. Inferred years are marked, never treated as verified onsets.
- Reparsed the cached, hash-matched WCEP monthly pages and substantiated a daily discovery container for all 840 dates across six windows. This establishes archive-container availability, not complete reporting or zero-event incidence.
- Inspected publisher bodies for 26 source records and recorded source-supported facts, date conflicts and atomicity issues. These are first-pass inspections, with independent review pending.
- Used three distinct AI models on blind packets for all six windows. Together they dispositioned all 311 WCEP discovery rows and saved 223 accepted event proposals plus 8 uncertain proposals. The 2007/2012 reviewer also decided 9 selected secondary leads; the 2018/2023 reviewer decided 171 secondary passages. The 2017/2022 reviewer left 66 WCEP rows unresolved and reported incomplete secondary review. These are lower-bound source-supported proposals, not exhaustive counts or source-frame completion. Each packet preserves input hashes and scope limitations; see the [consolidated model-review summary](../../data/trajectories/historical/events/completion/different-model-review/README.md).
- Compared the 2017/2022 proposals against canonical annotation dates without changing canonical records: 27 accepted proposals share dates with canonical occurrences; 12 accepted proposals have no same-date canonical row and remain new leads; the one uncertain proposal matches a canonical interview row. Date/title linkage is not event type/atomicity adjudication, and no proposal was promoted to daily counts. The linkage table is [gpt-6.1-terra-date-reconciliation.jsonl](../../data/trajectories/historical/events/completion/different-model-review/gpt-6.1-terra-date-reconciliation.jsonl).
- Recovered alternative publisher/official sources for several inaccessible or date-conflicted records. These were added to the 587-URL acquisition inventory and manually checked in direct article/page views. The [alternative-source ledger](../../data/trajectories/historical/events/completion/alternative-source-reviews.jsonl) preserves claim-level outcomes without promoting them to counts.
- Recorded 23 explicit scope/date/atomicity corrections for review. The previous triage is preserved as provenance rather than silently promoted into canonical counts.
- Prepared six daily coding sheets with blank counts and a combined 840-day panel. Uncovered totals remain null; no missing observations became zeros. Coding sheets are not overwritten on reruns.
- Implemented the cross-campaign evaluator, which fits only earlier qualified campaigns, resets lag history at campaign boundaries, compares the frozen baseline/calendar/Option-1 models, and excludes non-election context from campaign-action exposure.

## Current inventory

| Window | Existing canonical rows in fixed window | WCEP review rows | New dated passage leads | Publisher records inspected in this pass | Daily discovery containers |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2007 election | 0 | 31 | 57 | 6 | 140/140 |
| 2012 election | 0 | 51 | 13 | 13 | 140/140 |
| 2017 election | 49 | 47 | 48 | 0 | 140/140 |
| 2022 election | 15, including two ontology gaps | 88 | 39 | 3 | 140/140 |
| 2018 non-election | 0 | 64 | 25 | 2 | 140/140 |
| 2023 non-election | 0 | 30 | 20 | 2 | 140/140 |

The 88th 2022 review record is the already-known Ukraine invasion exception, recovered from the global channel. It is not a new canonical event. The canonical bundle remains unchanged: no source-checked draft was mislabeled as independently accepted or coverage-qualified.

## Source access and verified problems

Of the 587 URLs, 358 yielded substantial HTML awaiting claim review, 161 returned HTTP errors, 30 yielded insufficient text, 17 failed retrieval, 14 exceeded the bounded acquisition limit, two returned non-HTML content, four redirected to homepages, and one was a soft 404. HTTP errors include authentication/payment restrictions, forbidden responses and missing/removed pages. A successful response does not itself verify the article or the historical event.

## Alternative sources and separate-model review

The new source ledger records concrete recovery and disagreement examples:

- France 24's own timeline separates a 5 December web preview from a 6 December broadcast launch, while an Assemblée nationale report describes online broadcasting on 6 December and cable/satellite launch on 7 December. The WCEP summary collapses these milestones, so its date and event identity stay unresolved.
- An accessible Guardian agency report says one person was seriously injured and three others less seriously injured in the 5 January 2007 Alps coach crash. This supports four injured total and conflicts with the earlier correction note that counted three; the threshold decision stays unresolved.
- Le Monde and Le Figaro contemporaneous articles both support Sarkozy's 15 February 2012 candidacy declaration. This is a new-event lead and awaits insertion/reconciliation with the canonical event table and independent count coding.
- Le Monde's later report dates the Marseille explosion/collapse to 00:46 on 9 April 2023, distinct from its 11 April publication date. This is a date lead; policy and independent occurrence coding remain pending.
- The Senate's official timeline places first-reading approval on 11 March 2023 and joint-committee conclusions on 16 March, contradicting a WCEP summary that describes a final Senate vote on 9 March. Review the intended event and date before counting it.
- Official Élysée and Gendarmerie sources establish that the Trèbes/Carcassonne attacks occurred on 23 March 2018, killing four people and injuring fifteen. The Ministry of the Interior gives detailed counts for the 1 May 2018 Paris disorder, but whether it meets the frozen event rule remains open. Le Monde reports the 19 January 2023 nationwide pension demonstrations and the Interior Ministry's count, with publication on 20 January; whether the model counts protest events remains a policy-scope question.
- Further alternatives now document two 2007 date/atomicity issues: Le Monde separates Chirac's 29 January Iran remarks from his 30 January retraction (the WCEP page lists 31 January), and a CBS/AP report supports the 6 December Douste-Blazy sanctions statement. Le Monde and Labor Notes also distinguish Airbus's 16 March coordinated walkout from earlier March site walkouts, so the WCEP summary may conflate multiple acts.

The three-model coding run now covers all six finite WCEP queues and documents 223 accepted proposed events, 8 uncertain proposals, and unresolved contextual/type policy questions. The 2017/2022 pass still has 66 uncertain WCEP rows; supplemental article review is partial in multiple windows. No proposed event has been promoted into the canonical count series. All reviewers explicitly state that their finite discovery packets do not establish the 12-outlet daily source frame, exhaustive event identification, or verified zero-event dates. The review packets improve event evidence, but do not meet the all-days incidence coverage gate.

Examples documented in the review records:

- The 2007 Sarkozy ministry departure was provisionally labeled as candidacy. The inspected article instead describes a resignation and replacement, requiring institutional coding and atomicity review.
- A Guinea road crash and a Guinea-Bissau coup entered the French discovery stream through an AFP attribution. That alone does not satisfy the frozen French-state/campaign linkage rule.
- A January 2007 coach crash summary says four injuries; its publisher reports three injured adults. The inclusion threshold is unresolved.
- A March 2012 immigration-proposal listing and its linked article display different dates. The onset and historical availability are not inferred from either field alone.
- The 2012 campaign opening/closing are scheduled boundaries under the current policy. However, the closing-day article also contains distinct final rallies; excluding the boundary must not discard those separate action leads.
- Avalanche reports reveal an unresolved policy distinction between natural-disaster thresholds and casualty-based public-safety inclusion. Applying different rules by year would undermine the comparison.

## Why the all-event incidence comparison remains unvalidated

There are still **zero independently complete windows**. For 2007/2012 and the non-election windows, the approved daily count panels are absent. For 2017/2022, canonical independent review is also pending. The 12-outlet historical source frame has not been exhaustively audited per day, archive/domain aliases remain unresolved, onset/ontology issues remain, and historical first-known times are not established.

The [observation protocol](../../data/trajectories/historical/events/benchmark/observation-protocol-v2.json) explicitly says: “Same-agent or same-model reinspection cannot mark independent acceptance.” The present first-pass source checks cannot substitute for that second coder. Distinct newspaper sources are not two independent coders applying the occurrence/counting policy. No reviewer identity or review status has been invented.

The incidence evaluator therefore excludes all six windows and writes an explicit blocked status with no scores. WCEP summaries are used only in the separately labeled source-defined comparison below; they are not promoted to complete event-incidence counts.

## WCEP-only comparison

The target counts each record in the existing election-window France-candidate WCEP queue once, on its WCEP listing date. It includes all 216 queued rows (31 in 2007, 51 in 2012, 47 in 2017 and 87 in 2022), regardless of whether a separate occurrence-policy review later called that row excluded or uncertain. This keeps the series reproducible as a count of candidate summary listings rather than atomic real-world events.

The evaluator uses the same chronological Bayesian Poisson models in a one-stream form. Week zero conditions history, earlier election windows train later ones, and 2007 is training only. It scores 19 weeks each in 2012, 2017 and 2022; lower CRPS is better.

| Held-out election | Baseline CRPS | Option 1 CRPS | Calendar-only CRPS |
| --- | ---: | ---: | ---: |
| 2012 | 1.1125 | 1.1314 | 1.1032 |
| 2017 | 1.2416 | 1.2052 | 1.2036 |
| 2022 | 1.9826 | 2.1413 | 2.1776 |
| Mean across three windows | 1.4456 | 1.4926 | 1.4948 |

Option 1 beats the baseline only in 2017 and has worse mean CRPS than the baseline (1.4926 vs 1.4456). The 2017 window was used during development, so this is not a clean independent win. The baseline remains the better provisional choice for predicting WCEP summary counts. The full-series WCEP baseline fit is Gamma(shape 216.5, rate 80), with posterior mean 2.70625 summaries/week. This is separate from the original annotation-based event-arrival parameters. The experiment conclusion and fitted parameter are saved in [WCEP-only experiment conclusion](wcep-only-experiment-conclusion.md) and [baseline parameter JSON](../../data/trajectories/historical/events/completion/wcep-only-baseline-parameters.json). This does not establish performance on actual event incidence, and one-stream Option 1 does not test the former cross-stream lag feature. The [weekly WCEP target](../../data/trajectories/historical/events/completion/wcep-only-weekly-summary-counts.json) and [comparison output](../../data/trajectories/historical/events/completion/wcep-only-option1-comparison.json) preserve the exact data and scores.

## Existing independent datasets checked

I also checked already-coded research data rather than assuming a new independent coder was the only possible route:

| Resource | Potential contribution | Why it does not complete this benchmark |
| --- | --- | --- |
| PolDem national election campaigns | Includes France 2007, 2012 and 2017, with actor/issue relationships | Its units are coded core sentences from sampled newspapers over two pre-election months. Those are not atomic event counts over our 20 weeks. See the [official codebook](https://poldem.eui.eu/downloads/cosa/poldem-election_all_codebook.pdf). |
| PolDem protest events | Independently coded protest evidence for the older windows | The inspected release covers 2000–2015, concerns protests, and includes sampling weights. It cannot supply all campaign/context types or the later windows. See the [official codebook](https://poldem.eui.eu/downloads/pea/poldem-protest_30_codebook.pdf). |
| ACLED | Political-violence/protest evidence for recent context windows | Its published France coverage begins January 2020, leaving the older windows uncovered. See [country/time coverage](https://acleddata.com/methodology/countrytime-period-coverage). |
| BnF electoral web archives | Historical campaign sites and media no longer available online | The BnF specifies consultation on research-library workstations and warns that electoral collections can be incomplete. The downloaded catalogue is not access to archived page contents. See [BnF archive access and limits](https://www.bnf.fr/fr/les-archives-du-web-electoral). |

These are useful corroboration/discovery opportunities. Treating their rows as interchangeable with our occurrence targets would change the estimand and would not satisfy the agreed source-frame and count-review contract. No third-party data was relabeled as an independently completed version of our dataset.

The 2017-only diagnostic was rerun on 10 December 2026. On the 12 scored weeks in the single 2017 development campaign, campaign-dependent Option 1 had CRPS 0.9051 versus 0.9035 for the operational baseline; planned-sequence arrivals had CRPS 0.4960 versus 0.4731. Lower is better, so both Option 1 streams trailed that baseline on this rerun. Against the matched baseline trained on the same shorter prefix, campaign-dependent Option 1 had a small CRPS skill of 0.024, but this did not beat the operational all-prefix baseline. The targets remain the incomplete annotation series, not complete incidence, and the 12 weeks are not independent campaign holdouts. This adds no cross-campaign evidence; the baseline remains the provisional operational choice, with no historical model-selection conclusion. See the [2017 comparison output](../../data/trajectories/historical/events/benchmark/france-2017-option1-comparison.json).

## Files and reproduction

- [Window readiness](../../data/trajectories/historical/events/completion/window-readiness.json)
- [Full 485-day target panel with reconciled evidence](../../data/trajectories/historical/events/completion/daily-observation-panel-reconciled.jsonl) and [coverage reconciliation summary](../../data/trajectories/historical/events/completion/daily-observation-panel-reconciliation.json)
- [Independent blind coding cross-pass comparison](../../data/trajectories/historical/events/completion/blind-coding-crosspass-reconciliation.json)
- [Refreshed panel source-coverage audit ledger](../../data/trajectories/historical/events/completion/agent-review-drafts/panel-coverage-gpt-6.1-sol-rerun.jsonl) and [audit report](../../data/trajectories/historical/events/completion/agent-review-drafts/panel-coverage-gpt-6.1-sol-rerun-report.md)
- Blind coding drafts and reports are preserved under [`completion/agent-review-drafts`](../../data/trajectories/historical/events/completion/agent-review-drafts); these are source-only proposals, not accepted annotations.
- [Multi-window comparison attempt](../../data/trajectories/historical/events/completion/option1-multiwindow-comparison.json)
- [Acquisition summary](../../data/trajectories/historical/events/completion/source-acquisition-summary.json) and [individual receipts](../../data/trajectories/historical/events/completion/source-acquisition-receipts.jsonl)
- [Source review queue](../../data/trajectories/historical/events/completion/source-review-queue.jsonl), [26 source inspections](../../data/trajectories/historical/events/completion/first-pass-source-reviews.jsonl), and [23 correction proposals](../../data/trajectories/historical/events/completion/first-pass-scope-corrections.jsonl)
- [Alternative-source review ledger](../../data/trajectories/historical/events/completion/alternative-source-reviews.jsonl), [persistent curated source targets](../../data/trajectories/historical/events/completion/alternative-source-targets.jsonl), and [consolidated independent-review packet](../../data/trajectories/historical/events/completion/different-model-review/README.md)
- [Daily observation panel](../../data/trajectories/historical/events/completion/daily-observation-panel.jsonl) and [independent coding sheets](../../data/trajectories/historical/events/completion/independent-review)
- [Daily panel/source-access reconciliation](../../data/trajectories/historical/events/completion/daily-observation-panel-reconciled.jsonl), [coverage status](../../data/trajectories/historical/events/completion/daily-observation-panel-reconciliation.json), and [underlying coverage audit](../../data/trajectories/historical/events/completion/agent-review-drafts/panel-coverage-gpt-6.1-sol-report.md)
- [Independent source-only coding drafts](../../data/trajectories/historical/events/completion/agent-review-drafts): 2017 draft judgments and 2022 review drafts remain non-canonical proposals pending reconciliation and human acceptance
- [Additional dated discovery passages](../../data/trajectories/historical/events/completion/secondary-discovery-candidates.jsonl)
- [WCEP-only weekly target](../../data/trajectories/historical/events/completion/wcep-only-weekly-summary-counts.json), [WCEP-only comparison](../../data/trajectories/historical/events/completion/wcep-only-option1-comparison.json), and [comparison code](../../scripts/trajectories/wcep_option1_comparison.py)
- [WCEP-only baseline parameters](../../data/trajectories/historical/events/completion/wcep-only-baseline-parameters.json) and [experiment conclusion](wcep-only-experiment-conclusion.md)

```bash
npm run data:collect-historical-sources          # Network acquisition; cached receipts are reused
npm run data:prepare-historical-windows         # Coverage/review packets; never fills unknown counts
npm run data:reconcile-historical-panel         # Joins acquisition/discovery references; never certifies coverage
npm run data:reconcile-blind-review-passes      # Compares independent proposals; never promotes labels
npm run data:compare-historical-windows         # Refuses to score unqualified windows
npm run data:compare-wcep-option1              # Scores the source-defined WCEP listing target
python3 -m scripts.trajectories.historical_window_completion --check
npm run test:trajectories
```

Completed, independently adjudicated daily observations belong in `completion/reviewed-daily-panel.jsonl`, separate from generated templates. They must reconcile with independently accepted canonical occurrences under the shared policy and include actual source/search receipts, distinct coder identities, source-frame completion and search-stopping attestations. The acquisition and coding packets make that work reviewable; they do not certify its completion.

The next required inputs are usable access to the unresolved historical archives and actual independent coding/adjudication. Once those are available, rebuild readiness and rerun the frozen comparison. Option 2 remains deferred until that evidence milestone.

## Verification

The current reconciliation emits all 485 campaign-target days (249 for 2017 and 236 for 2022). Each day remains null and incomplete. The 280-day independent coding sheets cover only the pre-first-round subset. Reconciled access evidence shows cached publisher articles on 21 distinct 2017 target days and 34 distinct 2022 target days; zero days have complete frozen-frame coverage proof. WCEP discovery containers are hash verified, while four GDELT GKG archives represent only two partial timestamps. None of these artifacts makes a complete count or zero.

Two blind source-only passes covered the 2017 packet. Their coarse decision labels differ on 98 of 130 shared source IDs; the other 32 align at that broad level. The detailed occurrence proposals still differ in date, type, actor or atomicity, so none of those 130 shared IDs is marked as a full structured agreement. For 2022, all 776 packet IDs are now covered across separate proposal ledgers. The two primary passes overlap on 26 IDs: 19 have the same coarse decision label and seven differ, while all 26 need occurrence-level reconciliation. The overlap and 19-row follow-up remain proposals. Human acceptance and canonical coding are still pending.

The latest trajectory test run passed 208 tests. The historical benchmark integrity check, completion-manifest check, evidence reconciliation commands and `git diff --check` passed. These checks validate implementation and provenance joins, not historical completeness. The 2017 calibration hashes were last refreshed after the earlier engine changes; this panel reconciliation does not change those calibration inputs.
