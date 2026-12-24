# Campaign ontology coverage and a minimal scoring plan

Development decision, **9 December 2026**. Keep the campaign ontology and its
candidate-centred actor convention. Use PLOVER manually as a design reference
when historical examples expose missing distinctions. Do not adopt its full
schema or build a PLOVER conversion/extraction layer. This project directly
simulates events. The first evaluation target is total and per-type event counts
over the declared campaign window; structural feature scores are deferred.

## Ontology audit

The [47-occurrence coverage audit](../../data/trajectories/historical/events/standards-review/campaign-coverage-audit.json)
records the initial coverage assessment and the six targeted resolutions. The
current result is:

| Assessment | Occurrences |
| --- | ---: |
| Supported typed mapping (39 original + 6 targeted resolutions) | 45 |
| Multi-candidate interview format/aggregation needs an explicit representation | 2 |

These are coverage assessments on selected examples, not independent correctness
labels or an estimate of completeness over French campaigns. Six occurrences
previously needed broad, lossy categories. They now have explicit mappings:

- `non_candidacy` for Hollande and Bayrou: records a declaration while preserving
  standby status; an active candidate must use the withdrawal transition.
- `primary_candidacy` for Valls: records participation in a named nomination
  contest without activating the presidential lineup.
- `agreement_ratified` for the Jadot–Hamon agreement: records ratification even
  after Jadot's withdrawal, without repeating the endorsement or reactivating him.
- `charge_issued` for Fillon: advances the same case from investigation to charged,
  without a conviction, disqualification or new case arrival. The schedule can
  generate this optional step when its transition probabilities are specified;
  the new probabilities default to zero and are not fitted from these examples.
- `proposal` with `announcer_id` for Attal's announcement: Macron remains the
  candidate actor; Attal is the speaker. The later programme presentation shares
  the same policy subject but remains a separate occurrence.

Annotation version 2 retains previous mappings and participant attribution in
`mappingHistory`. Source evidence, occurrence dates/IDs and independent-review
status are preserved. The two France 2 broadcast-interview fixtures now map to
the explicit `campaign_interview` event type and remain pending independent review.

PLOVER offers future design checks: action subtypes such as accusation,
criticism, threats and protest modes; topic/context attributes that can apply
across action types; and distinctions between actual, future, hypothetical and
negated events. These should be added only when historical tagging shows that
our existing types lose a distinction relevant to generation or evaluation.
News-extraction distinctions are not simulator requirements merely because
PLOVER includes them.
See the inspected [PLOVER manual](https://github.com/openeventdata/PLOVER/blob/5e0c24fba623f2d8df5ae3c7de7a94dba90d5b6f/PLOVER_MANUAL.tex).

The next historical tagging pass should review each source record for actual
electoral relevance, occurrence identity and supporting dates before coding it.
For every occurrence, record the best existing type, needed details, whether a
broad fallback loses meaning, and whether an executable rule is missing. Count
neither irrelevant news nor ambiguous reporting as an ontology failure. The
discovery corpus is not already a complete deduplicated event list.

## What the energy correction means

For scalar counts, the lower-is-better CRPS is

`E|N - n_observed| - 0.5 E|N - N'|`,

where N and N' are independent forecasts from the generator. The second term is
half the expected pairwise absolute difference (a Gini mean difference), not
variance. Both terms have count units. Replacing absolute distances by squared
distances changes the objective: `E(N-n)^2 - 0.5 E(N-N')^2` equals
`(E N - n)^2` and loses sensitivity to the predictive distribution beyond its
mean. That is why the unsquared-distance form matters.

The multivariate energy score applies the same construction to a fixed vector
of observable properties using Euclidean distance. Its distributional target is
the chosen vector, not every detail of a path. See the [scoring-rule reference](https://sites.stat.washington.edu/raftery/Research/PDF/Gneiting2007jasa.pdf).

## Start without optimizing a feature extractor

The first scoring layer can use total accepted count CRPS and one CRPS per event
type over a declared historical window. This has a fixed, interpretable feature
choice and directly tests event-rate/type-frequency behavior. Keep the component
scores visible; use fixed development-time weights if combining them.

Window-level counts are already invariant to swapping independent events or
moving independent chains within the window, provided no event crosses its
boundaries. Calendar-week count targets would deliberately remove some of that
invariance, so they are not the initial target.

Total counts alone cannot identify the type mix. Marginal per-type scores also
cannot identify cross-type dependencies, event order or within-sequence waiting
times. Two generators with identical type-count distributions can disagree
completely about those properties and tie on the count scores.

## A structural feature is simply a specified property of the event graph

For a legal-process example, possible targets include:

- number of distinct cases progressing from investigation to decision;
- number of cases reaching decision within a predeclared duration;
- number of cases still unresolved at the observation boundary.

These are observable statistics, not an embedding learned from historical
outcomes. They can respect permutation of independent chains and translation
of their start dates while retaining dependencies and internal delays. Treat
unknown links and censored cases explicitly; absence of a later observed stage
does not establish that it never happens.

A structural-feature energy score would score the joint predictive distribution
of a small vector of such statistics. It becomes useful if we specifically want
to compare their joint behavior. It is not required as the first scoring layer:
each scalar structural statistic can initially receive its own CRPS, and a binary
structural outcome can receive a Brier score. This avoids an arbitrary large
feature vector or a learned feature-extractor selection exercise.

The agreed initial evaluation is historical ontology mapping, window-level
count/type CRPS and existing validity checks. Dependency/duration targets and a
joint structural score are future extensions only if count evaluation leaves a
specific important question unanswered. More simulation
draws reduce score-estimation error, not the uncertainty from limited historical
campaigns or incomplete collection.
