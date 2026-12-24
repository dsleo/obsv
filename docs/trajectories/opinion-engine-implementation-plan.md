# Opinion engine: scenario simulator implementation plan

**Status (15 December 2026)** The [2027 conditional runner](2027-conditional-run.md) uses the poll baseline, a scenario policy and a complete synthetic impact library. The [impact audit](../../data/trajectories/impact-library/impact-audit-2027-v1.json) found 74 of 75 modeled cells identical to control. The 20 generated paths establish technical execution, with severe limits on interpretation. Historical incidence and impact validation remain unresolved.

**Stateful OBSV extension:** the aggregate mean-delta integration described below remains the default 2027 backend contract. The coupled-path API now also has an opt-in persistent persona panel, explicit exposure policy, current-state OBSV callback, simplex checks, and per-event state trace. The 2027 CLI has an opt-in stateful provider bridge and scenario exposure plans; the default remains aggregate-delta, and the stateful bridge has not been operationally validated with a bounded live pilot. Details and blockers are in [Stateful OBSV responses on campaign paths](stateful-obsv-persona-panel.md).

## Objective and release slice

Deliver replayable fixed-path sensitivities and a coupled runner in which a user can inspect a generated path, start from a declared electorate, and apply compatible ordinary-event aggregate impacts before the next event options are generated. Candidate withdrawal uses a separate transfer row. Unsupported or incompatible impacts remain explicitly unavailable; they are not replaced with a guessed matrix.

## Frozen boundary and document precedence

Preserve the existing generator's ontology, state transitions, schedules, sampling, thinning, request/emission counts, and outputs when its existing API is used. The opt-in coupled orchestrator adds an event callback between applied events; the next valid-option request can inspect the resulting opinion shares. This is a new path mode and does not silently change existing generator calls. The adapter records impact intensity and basis: explicit event override, validated scenario overlay, or a transparent `ordinary` default. This supplies a lookup key without treating it as an estimated probability. Dates and audience are not guessed.

The observed-news pipeline owns source collection, occurrence identity, coding, dates, and provenance. Reviewed observations can inform presets, but are never inserted into simulated paths merely because an article was collected. No automatic news classifier or LLM adjudication is part of this engine.

This plan, [architecture.md](architecture.md), and the [updated technical specification](technical-spec.md#5-conserving-opinion-transition) define the **new** opinion engine. The additive base-plus-buzz and clipping behavior remains part of the older mechanics prototype and must not be copied into this implementation. The generator's existing technical contracts remain in force.

## Fixed contracts for the first release

### 1. Choice universe, units, and baseline

The state is a row vector `p` over stable candidate IDs, `abstention`, and `other`, with each entry in `[0,1]` and total one. All stored and primary reported shares are fractions of **registered voters**. Inactive candidates remain addressable by ID but hold zero share. A roster change activates or withdraws choices through the structural transition; an event may not create an unknown candidate ID.

The baseline input has an `asOf` date, source/field dates, active roster, choice-universe version, share basis, and provenance. Accept either:

1. A direct, complete registered-voter vector that sums to one; or
2. Poll fractions of **valid-vote intentions** plus explicit scenario inputs for the fraction of registered voters intending a valid vote (`q`) and abstaining (`a`). If `v_i` are fractions of valid-vote intentions, including an explicit `valid_other` residual, require `sum(v)=1`, `0 <= q`, `0 <= a`, and `q+a <= 1`. Set `p_i=q*v_i`, `p_abstention=a`, and `p_other=q*v_valid_other+(1-q-a)`. Preserve the two components of `other` in metadata.

A poll missing its denominator, valid-other residual meaning, `q`, or `a` cannot initialize a registered-voter baseline until the analyst supplies and labels the missing assumptions. Rounding tolerance is explicit; normalization cannot silently absorb missing choices. First release scenarios hold this baseline fixed between events. Later poll updates and free-running background drift are outside scope. Baseline uncertainty can be represented by named alternative starting vectors, each replayed against the same path and stored impact inputs.

The primary output remains registered-voter shares. Optional official-style valid-vote shares require a declared scenario assumption `validOtherFraction` in `[0,1]` for the valid-vote portion of `other`. For each reported state, set `validOtherMass = validOtherFraction * p_other` and `candidateValidShare_i = p_i / (sum(active candidate shares) + validOtherMass)`. Suppress that view if the fraction or positive denominator is unavailable; never label registered-voter shares as election-result percentages. A fixed fraction across weeks is an analyst assumption, not an observed composition of undecided voters.

### 2. Versioned event adapter

For each emitted event, expose `pathId`, `weekIndex`, `order`, `origin` (`planned_sequence` or `campaign_dependent`), `occurrenceId`, `generationKey`, `eventType`, actor IDs, target IDs, structured details, and the active roster immediately before and after the event. The adapter can obtain the before/after states while orchestrating the existing typed generator results; a serialized demo trace alone is not the authority for structural changes. Preserve the generator's order: all planned events due in a week, then sampled campaign-dependent events in their applied order. The calendar maps weeks to intervals; `eventDate` is nullable and is never fabricated from the week index.

Every adapted path event carries `impactIntensity` and `impactIntensityBasis`. An explicit per-event scenario value takes precedence, then a validated response overlay, then `ordinary` with basis `default_ordinary`. The adapter validates the four supported levels and persists them in the event path/run hash. The default is a scenario convention, not a probability estimate. Unsupported event types and missing impact cells remain `impact_unavailable`.

### 3. Ordinary-event impact lookup and structural transfer

Ordinary events use precomputed population contrasts indexed by exact ontology `eventType × impactIntensity`, with an explicit reviewed exact binding for actors, targets and structured event details at nonzero levels. If an exact event-type cell is absent, lookup may use an explicitly precomputed `family × intensity` cell with the same compatible binding. It never uses lexical title similarity, actor overlap, or raw-category averaging. Exact source identity and a reviewed override remain available only for legacy occurrence-level replay. If no compatible cell exists, store `impact_unavailable`; do not treat it as a zero effect. A zero-intensity control must be an exact constructed identity, not a claim about a real event.

The 112-row manifest remains an illustrative design. The [paired batch](../../data/trajectories/impact-library/paired-opinion-batch-v1.json) and [precompute](../../data/trajectories/impact-library/precomputed-impact-v2.json) now provide technical coverage. The audit found 74 of 75 modeled cells identical to control. The legacy 247-row catalog remains for exact identity or reviewed overrides. See [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md).

The aggregate update must include the complete choice universe, sum to zero, leave inactive choices unchanged, and keep each share in `[0,1]`. Infeasible effects are rejected without clipping or renormalization. A paired artifact response is graded `synthetic_scenario`: model-generated scenario input, not measured voter response or causal effect.

A transfer row is used for **structural candidate withdrawal only**. Before deactivating the departing candidate, route their current share through the selected row. The default distributes it proportionally over eligible remaining choices, including abstention and `other`; a separately sourced withdrawal-transition row may replace that assumption when its denominator matches. Withdrawal with endorsement still routes the candidate's existing share once. No ordinary-event matrix or extra endorsement effect is inferred. Candidate activation changes eligibility but does not invent support.

### 4. Same-path comparison, attention, and run record

The selected run applies the stored ontology/intensity aggregate delta for each compatible ordinary event. The zero-impact comparison reuses the exact baseline, intensity-tagged event path and structural withdrawal rows while suppressing ordinary deltas. It reports percentage-point differences by week and by event/choice. These are model-conditional sensitivities, not causal voter effects.

`buzz` remains a separate scalar attention trace. It may decay for display but never applies a share change. Event-free weeks leave shares unchanged.

Run schema v4 records the baseline, ordered intensity-tagged path, resolved aggregate vector or missing reason for every event, hierarchy scope and cell ID, artifact hash/cutoff, structural rows, generator provenance, and resulting trace. Replay uses stored vectors instead of looking up a possibly changed artifact. Existing v4 records remain replayable; new lookups do not produce category means. The record is reproducible and auditable; the stored hash is an integrity check, not an evidence-quality claim.

### 5. Precompute improvements still needed

The paired precompute builder consumes already frozen event/control responses; it does not call a model. Each leaf row references one of the 112 ontology type/intensity design cells. An optional `familyCases` list accepts explicitly designed and independently sampled family/intensity parent cells; family responses are never calculated by averaging leaf cells. The artifact preserves paired joint vectors, choice universe, stimulus/model versions, independent sampling unit, seeds, weights, uncertainty and hashes. Aggregate deltas are sufficient for ordinary impacts. Transition diagnostics are optional and cannot be substituted for evidence about candidate withdrawals. Keep synthetic model responses separate from descriptive voter transitions.

The 112-case manifest supplies design criteria. The 2027 batch is frozen, but its responses need independent repeatability checks and actor and target context. The next steps are in [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md).

## Implementation phases and exit checks

### Phase 1 — Freeze and adapt the event path — complete for backend v1

**Work:** record generator code/input versions and representative emitted traces. Build the versioned adapter above, including before/after roster and nullable date/context fields. Support generated-path and supplied-path modes without modifying generation.

**Check:** same seed and inputs yield byte-equivalent generator traces before and after adapter integration; planned/sampled order and thinning diagnostics match; missing optional fields remain unknown; invalid structural path data fail with a precise error.

**Exit:** one representative complete path can be replayed as ordered typed events with no change to generator behavior.

### Phase 2 — Baseline and conserving transition core — complete for backend v1

**Work:** implement the registered-voter baseline contract, strict aggregate-delta application for ordinary events, and the separate structural withdrawal row. Reject non-conserving, inactive-choice, nonfinite, or infeasible impacts. Do not reuse the additive pilot's bounds reconciliation.

**Check:** identity and event-free weeks preserve every share; all valid transitions stay nonnegative and total one without clipping; a withdrawal removes all of `c`'s share exactly once; a candidate activation does not invent support; missing baseline assumptions fail explicitly.

**Exit:** no-event, zero-persuasion, and structural-only paths are deterministic and have no unexplained drift.

### Phase 3 — Precomputed obsv impact integration — backend complete

**Work:** connect the ordinary-event path to compatible precomputed ontology/intensity aggregate effects; keep candidate-withdrawal transfer rows separate; add same-path zero-impact comparison and saved-run replay.

**Check:** exact ontology/intensity matching and choice-universe compatibility are enforced; selected deltas conserve mass; missing cells remain visible; withdrawal routes one departing share once; replay preserves the exact stored effect input.

**Exit:** compatible ordinary events use stored aggregate `obsv` effects; ordinary events do not use transfer matrices; structural withdrawal remains independently explainable and reproducible.

### Phase 4 — Sequential integration and run record — complete for backend v1

**Work:** run the opinion reducer after each adapter event; store week and event-level shares, rosters, attention, aggregate impact vectors, structural withdrawal rows, coverage flags, and diagnostics. Keep generator and opinion random streams separate. Record code/model versions, ontology and adapter versions, baseline source/field dates and cutoff, calendar, generator inputs and seed, emitted path hash, preset versions, user edits, and any optional valid-vote conversion assumptions.

**Check:** planned-before-sampled order is preserved; same run record replays the same shares; withdrawal plus endorsement is not counted twice; attention decay alone never changes shares; no path depends on future poll data or unrecorded fallback; invalid paths have an explicit failure record.

**Exit:** every output cell is traceable to the baseline, a stored aggregate event delta, or a structural withdrawal row, and a saved run can be reproduced.

### Phase 5 — Runtime coverage checks and impact diagnostics — complete for backend v1

The illustrative 112-case inventory remains a separate design artifact. The backend runtime now resolves exact ontology/intensity paired aggregate cells and supports an explicit family/intensity parent cell. The UI remains outside this backend readiness decision.

**Work:** add path-level intensity, connect the frozen path to the paired ontology-type/intensity artifact, validate exact choice universe and resulting shares, retain evidence grade and hashes, compare against zero impact, and persist the exact selected cell or missing reason. Keep legacy source cases and withdrawal transfer rows distinct.

**Check:** generated paths contain an intensity and basis; exact type/intensity and explicit family fallback fixtures apply zero-sum aggregate vectors; absent cells and incompatible rosters are visibly unavailable; aggregate deltas remain usable without transfer matrices; withdrawals use only their structural row; selected and zero-impact runs share the same path; saved records replay. Run historical and poll-pair readiness separately.

**Exit:** generated events resolve by ontology type and intensity when a frozen paired response cell exists; structural transfers remain withdrawal-only; missing coverage, intensity basis, provenance and evidence grade are explicit. The runtime contract is implemented; response-cell generation and compatible evaluation data remain.

## Backend v1 readiness

The backend resolves compatible type and intensity cells in the 2027 library. It can use explicitly computed family cells as fallback. Missing or incompatible cells remain unavailable. Aggregate ordinary deltas do not identify prior-choice transitions. Candidate withdrawal retains its separate transfer row. See [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md) for response quality limits.

The builder requires frozen paired responses, a registered-voter denominator, exact versioned choice universe, A/A checks, and complete model/prompt/input/code and sampling provenance. It produces mean aggregate deltas, bootstrap intervals, and explicit coverage for missing cells. The evaluation runner accepts selected hierarchical impacts as well as compatible legacy exact cases, but current polls have zero eligible pairs because the cutoff/lineup/poll basis gates fail. There is no empirical voter-impact evidence or election forecast claim. Historical incidence readiness is separate and remains blocked on its documented evidence requirements.

## Release and reporting rules

Continue conditional scenarios with explicit evidence limits. The populated library has technical coverage and `releaseReady: false`. Prioritize [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md) before interpreting persuasion outputs. Do not describe this tool as a predictor.

- Label every chart and comparison as a conditional simulation. Show registered-voter share units, baseline and event-path provenance, generator limitations, applied `obsv` aggregate deltas and their evidence grade, structural withdrawal rows, and the zero-impact comparison.
- Label the neutral withdrawal default as an illustrative assumption. Show missing or incompatible `obsv` coverage; do not present it as an estimated zero effect.
- Keep simulator variability, alternative baseline inputs, and analyst-chosen scenario ranges distinct. Repeated paths quantify variation under the generator assumptions; they do not establish real-world event probabilities.
- Call same-path impact differences **model-conditional sensitivities**. Do not call them causal voter effects. Do not present simulated event/outcome associations as measured event impacts.

## Out of scope

- Forecast probabilities, forecast labels, clone search, or forecast-readiness gates.
- Changes to event generation, its historical rate assumptions, or its ontology.
- Opinion-dependent event-rate or event-type distributions; the coupled callback may change event-option eligibility, while the path's rate/type draw remains fixed.
- Automatic news classification or source adjudication; offline internal-estimator impact batches remain explicitly synthetic and non-representative.
- Automatic within-campaign poll updating, baseline drift, or temporary reversal of past transfers.
- An unbounded Cartesian effect grid or automatic fitting of fine-grained effects without compatible evidence. The old broad illustrative matrix inventory is retained for audit but does not define ordinary-event runtime coverage.

## References

- [Architecture overview](architecture.md)
- [Frozen generator ontology](event-ontology.html), [validity rules](logic-constraints-review.html), and [sampling review](probabilistic-sampling-review.html)
- [Current implementation and evidence limits](implementation-and-historical-learning.md)
- [Technical specification and safe work boundaries](technical-spec.md)
