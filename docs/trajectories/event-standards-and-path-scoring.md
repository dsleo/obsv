# Event standards, path equivalence and generator evaluation

Research proposal, **9 December 2026**. This note makes no change to the event
ontology, simulator parameters, accepted annotations or benchmark readiness
policy. The companion [external coding pilot](../../data/trajectories/historical/events/standards-review/external-coding-pilot.json)
audits the existing 47 occurrences and records provisional interpretations.

**Subsequent development decision:** use PLOVER as a manual design reference;
complete six campaign mappings and begin with window-level total/per-type count
CRPS. The [updated coverage and scoring note](counts-and-structural-targets.md)
supersedes the migration/structural-scoring proposals below as the immediate
implementation plan. The external coding pilot preserves its earlier mapping
snapshot. A subsequent ontology extension adds `campaign_interview` for the two
France 2 fixtures; this resolves the mapping gap without promoting independent
review or count readiness.

## Recommended separation

There are three different objects:

1. **Observed occurrences:** what happened, who acted, who was affected, when,
   how it was reported, and the supporting evidence.
2. **Executable campaign events:** the intervention or action, preconditions,
   state effects, mechanism for generating it and links to other events.
3. **A generator's predictive distribution:** probabilities over possible event
   histories, conditional on initial state, known fixtures and observation scope.

An observation can have a valid factual/action label even when our current
simulator has no corresponding transition. A generic standard code can also
lose a distinction the simulator needs. Interoperability and executable coverage
are separate tests.

## Existing coding systems checked

| System | Relevant contribution | Limit for this project |
| --- | --- | --- |
| [CAMEO 1.1b3](https://eventdata.parusanalytics.com/cameo.dir/CAMEO.Manual.1.1b3.pdf) | Established hierarchical political action coding; e.g. `051` endorsement, `091` investigation of crime/corruption | Conflict/mediation origins; its general labels do not encode all electoral statuses, fixtures or process transitions |
| [PLOVER](https://github.com/openeventdata/PLOVER) | Separates action, mode and context; explicitly includes election context; offers broader legal-action coverage | Research ontology rather than a complete campaign simulator. Several campaign outcomes/appearances need domain detail or text-level interpretation |
| [IPTC EventsML-G2](https://iptc.org/standards/eventsml-g2/) | News-industry event information interchange and coverage information | Data interchange, not a replacement political action taxonomy or transition grammar |

The PLOVER repository provides a CAMEO-to-PLOVER crosswalk. That does not make
conversion from our labels automatic or invertible. The pilot pins the inspected
PLOVER manual commit and records its SHA-256, plus the CAMEO version.

Our GDELT download is **GKG article metadata**. It is not the separate GDELT
Events table carrying CAMEO codes. Metadata themes/persons are not inherited
event labels, and machine-coded records still need occurrence matching.

Dated note, 18 December 2026: this is incomplete. GDELT 1.0 daily **event**
archives (CAMEO-coded) are also collected: the 2017 window has 140/140 daily
archives, and the 2018 and 2023 non-election windows have 140/140 and 139/140
(2023-03-23 returns 404 and is marked unknown, not zero). These records are
machine-coded and unadjudicated; they are not reviewed occurrences.

### Concrete mapping findings

- An endorsement can project to PLOVER `SUPPORT` and CAMEO `051` while retaining
  a campaign-specific subtype.
- PLOVER has `ACCUSE/investigate` and `ACCUSE/allege`, distinguishing investigation
  from accusation/charging without claiming conviction. The codebook's legal
  context is useful, but a case-stage transition remains a separate concern.
- Current legal `actorIds` name the person concerned. For a standard action
  record, the prosecutor/judicial institution belongs in the source role and the
  investigated/charged person in the recipient or subject role. A projection
  must not simply copy our arrays.
- Candidate visits to workers can have a broad consultation/visit projection,
  but a mass rally is not automatically a consultation. Candidate debates and
  broadcast interviews also need their electoral format preserved.
- Candidacy, non-candidacy, primary outcomes and electoral withdrawal cannot be
  forced into an arbitrary cooperation, military-retreat or endorsement code.
  A broad public-statement projection may be possible but is deliberately lossy.
- A policy announced by a surrogate should distinguish speaker, represented
  candidate and policy beneficiary. The speaker need not be an active candidate.

The pilot contains **13 tentative PLOVER action projections** and **34 cases
requiring domain extensions or more text-level interpretation**. Eight of the
tentative projections require actor-role enrichment. These are conservative
research decisions, not a measured PLOVER coverage rate. No unresolved record
has been relabelled as accepted training data.

### Proposed annotation contract

Use a shared, versioned observation vocabulary for historical and generated
occurrences, with optional standard projections:

```text
occurrence_id
action + electoral_subtype + context/topic
source_actor + recipient + represented_candidate + affected_entities
actuality: occurred / planned / hypothetical / negated / uncertain
event_time + publication_time + first_known_time + source evidence
contest_id + fixture_id + thread_id
preconditions + state_effects + dependency links, when known
standard_projections: codebook version + code + lossiness + evidence
simulator_projection: supported / composite / missing_rule / not_applicable
```

PLOVER's action **mode** and our **generation mode** are different fields. Do not
confuse `investigate` with `planned_sequence` or `campaign_dependent`.

Audit categories should include: full representation; lossy broad projection;
missing domain distinction; missing role; source ambiguity; and outside scope.
Report these categories on the same inspected historical sample and on a
stratified sample of unreviewed discovery records. Irrelevant news and source
uncertainty are not ontology failures. Retain one canonical occurrence identity
when a composite action has several standard-coded facets, so it is not counted
twice merely because it has two labels.

## Represent paths as partially ordered event graphs

Represent a history as `G = (V, E, labels, times)`:

- Each node is one occurrence with action, actors, contest and factual details.
- Edges encode supported enabling, process-stage or other required dependencies.
- Do not add a dependency merely because two reports have consecutive dates or
  share a story. A `triggered_by` modeling link is not automatically a proven
  causal relationship in observed history.

The comparison ignores accidental ordering between independent occurrences.
The established mathematical connection is trace equivalence under commuting
independent actions; [partially ordered stochastic conformance checking](https://link.springer.com/article/10.1007/s10115-024-02280-7)
also compares probability-weighted partial-order traces.

Two distinct meanings of an absent edge must be kept separate:

- **Known independence:** either ordering is acceptable for the structural test.
- **Unknown order/dependency:** the evidence cannot establish which occurred;
  use uncertainty or sensitivity bounds, rather than silently asserting independence.

### Invariances for the requested 20-week comparison

For a structural score, declare equivalent paths to have:

1. Permutable independent event sequences.
2. Translationally movable independent components, when no calendar anchor or
   other component depends on their position and all relevant events remain in
   the observation window.
3. Preserved within-component order and, if relevant to the question, preserved
   internal waiting times. Events added/deleted, changed actors, changed action
   types and changed dependency edges still matter.

Thus `A → B` plus independent `C → D` is structurally equivalent when the two
chains swap chronological positions. Replacing `A → B` by `B → A`, changing a
two-week stage delay to ten weeks, or removing B is not free.

A graph-edit or graph-matching dissimilarity can provide an interpretable
explanation of the differences. With these invariances it is naturally a
pseudometric on raw timestamped paths, or a distance on the resulting equivalence
classes if the chosen construction satisfies the metric axioms. Do not assume
that arbitrary weighted matching, normalization or minimization over linear
extensions necessarily supplies a mathematical metric.

Structural commutativity does not establish stochastic independence: histories
can have the same valid orderings while their probabilities depend on shared
state, election phase or common shocks. For our STRIPS-like rules, noninterference
between required/read facts and added/deleted facts is a useful sufficient check
for some commuting actions, but callback selection probabilities also matter.

### Timing is a separate target

Apply the requested translation invariance in the structural score. If calendar
placement is also a forecasting target, score it separately relative to ballot
dates, campaign phase or fixed fixtures. A sequence can be structurally correct
yet occur too late relative to the election. Windows with censored prefixes or
suffixes need explicit handling; shifting a chain must not hide events beyond
the observed boundary.

## Comparing generators: distance alone is insufficient

For generator `P`, historical outcome `h` and a distance `d`,

```text
average_distance = E[d(X, h)],  X drawn from P
```

is generally not a proper probabilistic forecast score. In expected evaluation it
can prefer a deterministic typical outcome to the true predictive distribution.
The nearest of many simulated paths is even more optimistic and mechanically
improves as more paths are drawn.

For a concrete count example, suppose the true count is zero with probability
0.9 and ten with probability 0.1. Averaging over both historical outcomes and
forecast draws:

| Forecast distribution | Expected absolute draw-to-history distance | Expected CRPS |
| --- | ---: | ---: |
| Correct 90%/10% mixture | 1.8 | 0.9 |
| Always predicts zero | 1.0 | 1.0 |

Raw average distance rewards the wrong, collapsed distribution. This example
also explains why one historical realization can legitimately favor the wrong
model on a proper score: the guarantee concerns expectation over real outcomes,
not recovery of truth from one observed campaign.

### A practical simulation-based score

Define a fixed feature vector `z = phi(G)` with components such as:

- occurrence counts by campaign subtype and actor role;
- case/sequence-root counts separately from legal follow-up counts;
- counts of completed and censored chains;
- supported dependency motifs;
- binned within-chain waiting times and actor allocations.

Features used for the structural score must honor the invariances above.
Calendar-anchored features belong in a separate timing score. Use fixed bins
and scales chosen on development data; normalize using fixed constants, not
the evaluated historical outcome or a forecast-dependent variance.

For independent generated feature vectors `Z, Z'`, the lower-is-better energy
score is

```text
ES(P, z_h) = E ||Z - z_h|| - (1/2) E ||Z - Z'||.
```

Monte Carlo can estimate both terms. In one dimension this is CRPS, suitable
for count forecasts. Euclidean energy scores provide a proper score for the
feature distribution. See [Gneiting and Raftery](https://sites.stat.washington.edu/raftery/Research/PDF/Gneiting2007jasa.pdf).
If the features lose information, this does not become a strictly identifying
score for the full path distribution. A generic graph-edit distance cannot be
substituted into the formula with a guarantee of propriety: a suitable
negative-type distance or positive-definite kernel is required.

Keep count, type-mix, structure and optional calendar scores visible. A fixed
nonnegative weighted sum of proper component scores is proper, but whether it
is strictly identifying depends on the components and information retained;
[aggregation/transformation scoring theory](https://ascmo.copernicus.org/articles/11/23/2025/index.html)
provides the relevant framework.

### Likelihood, when it is available

The most direct target is the predictive probability/density of the historical
realization under a fully specified model. For a continuous-time marked process,
the usual negative log-likelihood form is

```text
sum_k integral_0^T lambda_k(t | history_t) dt
    - sum_observed_events log lambda_event_mark(t_event | history_event).
```

This is a proposed formulation for an eventual intensity model, not the current
implementation's likelihood. Our generator is weekly, has latent attempted
slots, state-dependent thinning, actor callbacks and separately generated legal
sequences. Its observable-history likelihood must account for those mechanisms;
rejected slots are unobserved, and legal stages cannot all be treated as
independent Poisson arrivals. Day/week uncertainty requires integration or
discrete bin probabilities, not invented exact timestamps.

If the target identifies independent orderings/translations as equivalent,
evaluate probability over that equivalence class by summing/integrating the
distinct allowed realizations. Scoring one arbitrary serialized ordering would
contradict the intended invariance. Such marginalization may be expensive, which
is one reason simulation-based feature scores are a practical first step.

### Counts and fitting

Getting the historical event count plausible is necessary but not sufficient.
For a homogeneous Poisson baseline, `N ~ Poisson(lambda * T)` and the training
estimate is `lambda_hat = N / T`; this matches the fitted mean by construction.
It does not demonstrate predictive performance, correct variance, correct
type counts or realistic chains. Report predictive intervals, zero-count
probabilities, burstiness and count CRPS/log scores on held-out observations.

Evaluate **accepted, observable occurrences**, not the simulator's attempted
slots. Estimate arrival and stage-duration parameters separately, or optimize
the simulator's predictive scores on training windows while holding later
campaigns/windows out. A declared observation policy must be applied consistently
to history and predictions. The 47 selected milestones are useful for semantic
and mapping tests; their total cannot stand in for all campaign events.

## Comparing A and B

For the same historical windows `h_j`, initial information, observation policy,
label system, horizon and forecast protocol, calculate

```text
Delta_j = Score(P_A, h_j) - Score(P_B, h_j).
```

Positive values favor B when lower scores are better. Aggregate paired score
differences and state uncertainty across actual campaign episodes or suitable
dependent-data blocks. Many simulations improve the Monte Carlo precision of
each score; they are not additional historical campaigns. Keep simulation error
separate from uncertainty due to the small number of observed histories.

A Wasserstein/earth-mover or kernel distance between distributions from A and B
can describe how differently they behave. It cannot establish which is better
without comparison to observed outcomes. Also, Wasserstein distance from a model
to a single point-mass historical path reduces to average path distance; it does
not solve the probabilistic scoring problem by itself.

## Proposed implementation order

1. Agree on and version the observation coding contract and standard projections;
   code the existing occurrences and a stratified discovery sample, preserving
   partial mappings and actor-role gaps.
2. Record typed dependencies with evidence/assumption/unknown provenance. Define
   structural invariances explicitly before writing a distance function.
3. Start with subtype counts and fixed structural features, scored with CRPS and
   Euclidean energy scores. Keep alignment explanations as diagnostics.
4. Compare a pooled Poisson/type-mix baseline, phase-conditioned rates, and the
   current state-dependent sequence generator on identical observation scopes.
5. Add a full observable-history likelihood only when all generation mechanisms
   and censoring are represented well enough to calculate it correctly.
