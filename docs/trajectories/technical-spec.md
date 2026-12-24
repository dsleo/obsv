# Technical specification

> **Update, 15 December 2026** The [2027 conditional run](2027-conditional-run.md) and [impact audit](../../data/trajectories/impact-library/impact-audit-2027-v1.json) supersede earlier statements about missing artifacts. The library has technical coverage. Its anonymous synthetic responses provide very limited analytical evidence.

> **Backend status, 15 December 2026** The [2027 conditional runner](2027-conditional-run.md) uses the populated v2 library and separate structural transfers. The library has technical coverage but 74 of 75 modeled cells matched control. See [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md).

The [architecture overview](./architecture.md) sets the product boundary, and the [opinion-engine implementation plan](./opinion-engine-implementation-plan.md) fixes the first-release contracts and checks. This document supplies technical detail. It does not authorize changes to the frozen generator. Historical evidence and prototype limitations are documented in [implementation and historical learning](./implementation-and-historical-learning.md). The generator's typed thread replay and current sampling semantics remain as implemented; a provisional 2017 parameter fit is not validated campaign incidence. Any older work on clone search, forecasting, or poll updates is outside this simulator scope.

## 1. Core state types

### Campaign state

The hard state $S_t$ is a finite collection of typed facts. Minimum candidate status is exactly one of `standby`, `active`, or `withdrawn`. Other facts describe election phase, qualification, legal process, endorsements, and fork outcomes.

An event template contains:

```text
EventTemplate {
  event_type, actors[], targets[], requires, forbids, adds, deletes,
  occurrence_id?, generation_key?, scenario_basis?,
  subject_id?, week_index?, details[]
}
```

This is the implemented schema. Intensity, context and recurrence policies beyond rule preconditions remain proposed occurrence-layer fields. Actors need not be candidates. Candidate-specific restrictions are expressed as facts in `requires`; a context event can have a non-candidate actor or no actor.

Sampled occurrences require `occurrence_id` and stable `generation_key`. Generate the latter with `generation_key_for_slot(path_id="…", week_index=…, slot=…)`, then derive the occurrence ID with `generated_occurrence_id(generation_key)`. The generation key names one output slot and is reused when retrying it; it does not describe the event. Candidate and thread samplers filter accepted IDs/keys before selection. The state maintains separate accepted-ID (`H`), accepted-key (`K`), and fixture (`M, F`) indexes. These guards do not infer equivalence from free text; single-fixture types (`debate`, `campaign_visit`, `primary_result`) separately enforce campaign-wide uniqueness on `(event_type, subject_id[, round_id])`, while proposals, statements, and context remain repeatable subjects. Distinct occurrences may share a type when they have distinct slots and pass their state/thread rules. Historical source rows still need external occurrence coding; unresolved repeated groups are quarantined and singleton rows remain unaudited proxies. Rate and impact adapters share `occurrence_records.py` and grouping hashes. Explicit exposure dates include quiet boundaries; never infer exposure from retained-event extrema.

For state $S$, accepted IDs $H$, accepted generation keys $K$, and bound event $e$:

$$S'=(S\setminus\operatorname{Del}(e))\cup\operatorname{Add}(e).$$

Accept only when the occurrence ID and generation key are new, all required facts are present, forbidden facts are absent, $S'$ is well formed, and its candidate roster equals the previous roster. Record both identifiers only after acceptance. Missing facts indicate that the model cannot establish compatibility; they do not prove an observed event false.

Predeclare potential entrants as standby candidates. A politician on the roster can endorse a distinct active target even after withdrawing. A combined withdrawal/endorsement announcement remains one atomic occurrence. `open_inquiry` is a candidate-level indicator; separate cases belong in separate threads. No inquiry or generic judicial label establishes disqualification permission. `disqualify(A,B)` requires a nonempty recorded `scenario_basis` to activate B; this is a scenario choice, not an inferred election-law entitlement.

`LEGAL_EVENT_FLOW` is the sole stage-transition registry. It permits opened → investigation → decision → appeal, with opened → decision also allowed. Broad legal events can only start `unclassified` threads; other families have `reported` roots and no follow-up machine. Every threaded event requires an occurrence ID and generation key. Each follow-up requires `available_from_week`; replay enforces it against `week_index` and retains the last occurrence week to reject backward chronology. `review_threaded_sequence` reports duplicate identities and invalid transitions before `apply_threaded_sequence` commits the full sequence atomically. Source-record ambiguity belongs upstream in ingestion rather than inside the thread reducer; no model is called by the engine. Dates/durations come from evidence or declared assumptions, never an implicit legal-clock model.

### Opinion state

For the new engine, store one registered-voter share vector $p_t$ over fixed candidate IDs, abstention, and `other`. Inactive candidates have zero mass. An ordinary event applies a compatible precomputed aggregate `obsv` share-change vector. A structural withdrawal applies its own transfer row once. A separate scalar attention trace may decay without moving shares. Section 5 defines these distinct transitions. The existing additive $B+M$ pilot remains historical implementation evidence and is not the target state contract.

## 2. Historical event data contract

One record describes one unique occurrence, not one article:

| Field | Requirement |
|---|---|
| `occurrence_id` | Stable ID for the underlying event; articles about one event share this ID. |
| `occurred_at` | Event time, distinct from article publication time. |
| `event_key` | Canonical ontology type/subtype. |
| `actors`, `targets` | Lists of candidate or entity IDs from the versioned universe; optional where irrelevant. |
| `intensity` | Ontology-defined ordered level with written criteria, or unknown. |
| `context` | Only fields that change validity or the effect lookup. |
| `state_before` | Reconstructed state when evidence supports it; otherwise marked unknown. |
| `source_ids`, `coding_version` | Traceable source cluster and ontology version. |

Do not count automatic consequences as separate occurrences. Keep distinct events in the same week, including those with the same event key. Uncertain classification should remain uncertain rather than be forced into a leaf category.

## 3. Event-count and event-type model

Structural forks and ordinary campaign occurrences are separate processes. Sample each joint structural world once at path initialization. Schedule fork resolution at its date; exclude that fork from ordinary weekly event counts. This is target behavior, not part of the current runnable weekly demo.

For campaign-dependent events only, estimate a pooled weekly count distribution and type mix from source-coded historical records. Let $D_C$ be the campaign-dependent occurrences, $N_C$ their count, and $W$ the observed campaign weeks. A simple count baseline is Poisson with an uncertain path-level rate:

$$M_{p,t}\sim\operatorname{Poisson}(\lambda^C_p),\qquad
\lambda^C_p\mid D_C\sim\operatorname{Gamma}(N_C+\tfrac12,\operatorname{rate}=W).$$

The Gamma uses shape/rate parameters. For campaign-dependent type $k$, use a categorical mix with Dirichlet posterior:

$$\boldsymbol\pi^C_p\mid D_C\sim\operatorname{Dirichlet}(n_{C,1}+\tfrac12,\ldots,n_{C,J}+\tfrac12).$$

Independent sequences require a separate sequence-frequency and timing model; their occurrences are excluded from $N_C$ and $n_{C,k}$. The current feed estimate is labeled `mixed_feed`, not `campaign_dependent`. The mechanics pilot uses it only as a descriptive raw-category input; it is not campaign incidence. The weekly state-dependent sampler rejects `mixed_feed` parameters. A provisional 2017 annotation-derived campaign-dependent fit now exists; its incomplete observation frame and unreviewed occurrences prevent treating it as validated incidence.

The weekly ontology sampler uses a flat mix, not the proposed learned hierarchy. Within each week, after applying planned occurrences due that week:

1. Draw the requested number of opportunities once.
2. Ask the caller for valid concrete options in the current state.
3. Draw a type from the full type mix; if no valid instance of that type exists, leave the slot unused (Poisson thinning, no retry or renormalization).
4. Select an instance through the required callback, apply it, then recompute. An invalid offered instance raises an error.
5. Retain the requested count and accepted occurrences; do not redraw counts to compensate.

In the path model, independent event sequences are planned before the run. At week $t$, apply the planned occurrences due that week, then sample campaign-dependent occurrences from the resulting state and refresh eligibility after each occurrence. `simulate_week_with_planned_events` enforces this order for a week's planned thread events and campaign-dependent draws. Roots and follow-ups belong to the sequence plan; there is no separate root-versus-follow-up probability. The current feed prior cannot calibrate the campaign-dependent rate or independent-sequence timing distribution.

Pooled Poisson counts are a baseline subject to posterior predictive checking, not an established campaign law. Rate uncertainty fixed per path does not explain within-campaign overdispersion. Audit identities/coverage before comparing one simple alternative. The current standard-library sampler supports means through 100/week and explicitly rejects larger inputs.

Opinion state does not feed back into event probabilities in this simulator release. Hard preconditions always apply. Distinct occurrences of a recurring template can happen in the same week; recurrence constraints belong to the template, while duplicate-story handling belongs in the input log.

## 4. Ontology/intensity impact lookup

Every adapted path event records an impact intensity: `zero`, `ordinary`, `high`, or `extreme`. The adapter uses an explicit event-level override, then a validated response overlay, then the documented `ordinary` default. It records the value and basis in the path hash and run trace. This default is a scenario convention, not a fitted intensity distribution.

The ordinary-event runtime looks up a paired response by exact ontology `eventType × intensity`; it may use a `family × intensity` cell only if that parent cell exists as a precomputed response. It never picks an effect from lexical similarity, raw category, or title/actor overlap. Missing cells stay `impact_unavailable`. The legacy 247-case `obsv` catalog can still serve exact source identity and explicit reviewed overrides for replay compatibility, but it does not supply the canonical event/intensity grid.

The 112 rows in `data/trajectories/impact-library/manifest-v1.json` define 28 ontology types across four intensity levels. The illustrative matrices remain separate from the [paired batch](../../data/trajectories/impact-library/paired-opinion-batch-v1.json) and [precompute](../../data/trajectories/impact-library/precomputed-impact-v2.json). The builder records aggregate contrasts and bootstrap intervals. The v4 2027 policy assigns scenario intensities, does not condition impacts on roster changes, and requires reviewed exact actor/target bindings. Review [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md) before interpreting effects.

The precompute requires the registered-voter share basis, exact versioned choice universe, A/A checks, and model/prompt/input/code, sampling-unit, seed, weight and cutoff provenance. Model-generated responses are synthetic scenario inputs, not voter observations, causal effects, or event probabilities. The distinct structural withdrawal mechanism alone uses a candidate transfer row. See the [matching and precompute guide](obsv-impact-matching.md) and [evaluation contract](opinion-impact-evaluation.md).

## 5. Aggregate opinion deltas and structural withdrawals

For an ordinary event with pre-event registered-voter shares $p$ and a selected compatible precomputed population-level contrast $\Delta_e$, the runtime computes

$$p' = p + \Delta_e.$$

The vector must cover every choice, sum to zero within the declared numerical tolerance, leave inactive choices unchanged, and keep every resulting share in `[0,1]`. Reject a nonconserving or infeasible vector. Do not clip, renormalize, reconstruct source-to-destination flows, or apply an additional reach factor: the stored vector is already a population-level event-versus-control contrast.

An aggregate contrast does not reveal who moved from which prior choice. Therefore it is not converted into a transfer matrix. A transfer row is used for a structural withdrawal: route the departing candidate's current share once to eligible active choices, including abstention and `other`, then mark that candidate inactive. The default row is proportional to the pre-withdrawal shares of eligible destinations and is labeled `neutral_proportional_default`; it is a scenario assumption, not measured transition evidence. A sourced, denominator-compatible withdrawal transition may replace it. A withdrawal with endorsement does not also receive an ordinary aggregate endorsement effect in this release. Candidate activation changes eligibility but does not invent support.

At each week, decay attention for display, then consume planned and sampled events in generator order. Apply roster changes first. Apply an ordinary `obsv` delta only if the occurrence has a compatible lookup. An event with unavailable impact leaves ordinary shares unchanged and records that unavailable status. The zero-impact comparison uses the same path and structural transfer rows while suppressing all ordinary deltas. Event-free weeks leave shares unchanged; attention decay alone never moves shares.

## 6. Required scenario run record

Every saved run records:

- baseline source, field dates, `asOf` cutoff, registered-voter denominator assumptions, active roster, and choice-universe version;
- generator code/input versions, provisional parameter source, path ID and seed, emitted ordered trace, adapter/ontology version, and hashes;
- `obsv` catalog version/hash, each event-to-case match and review record, exact aggregate delta or missing reason, evidence grade, and structural withdrawal rows;
- all supplied structural withdrawal-row edits and optional valid-vote conversion assumptions;
- event-level and weekly shares, structural state, attention trace, aggregate impact contributions, invalid-path diagnostics, and any separate scenario comparison;
- the exact comparison invariant: which baseline, event path, random streams, and assumptions were held fixed.

A replay of this record must reproduce its shares. Distinguish variability under the event generator, alternative baseline assumptions, and user-chosen impact ranges. None supplies real-world outcome probabilities.

## 7. Integration boundary

The frozen event generator, ontology, sampling behavior, and path order remain unchanged. The backend adapter adds path-level intensity and owns exact hierarchy lookup, choice-universe checks, aggregate-delta feasibility, structural withdrawal rows, same-path comparison, and deterministic replay. The illustrative matrix manifest is not consumed as impact data. The paired type/intensity precompute is versioned separately, and missing cells remain unavailable.
