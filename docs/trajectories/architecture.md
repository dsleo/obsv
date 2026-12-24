> **Update, 15 December 2026** The [2027 conditional run](2027-conditional-run.md) and [impact audit](../../data/trajectories/impact-library/impact-audit-2027-v1.json) supersede earlier statements about missing artifacts. The library has technical coverage. Its anonymous synthetic responses provide very limited analytical evidence.

# Campaign path and opinion-impact architecture

## Roadmap decisions and unresolved evidence

The [historical specification](spec-overview.html) remains the scientific roadmap for historical evaluation, whole-election holdouts and eventual weighted outcomes; those stages have not been completed. Its base-plus-buzz vote state and general transfer matrices were superseded for the conditional engine because aggregate event/control contrasts do not identify voter-origin transfers and the earlier additive pilot produced severe drift. The separate attention trace does not move shares. These changes do not establish that the replacement predicts voter behavior.

The frozen 2027 v1 paths used roster conditioning, feasibility scaling and an endorsement transfer assumption. A later v3 experiment reinstated projection; current v4 removes it again. Incompatible impacts are unavailable, infeasible deltas fail, and withdrawals use the proportional structural default. The unmodeled `other` population scaling remains an explicit separate assumption. Historical paths remain unchanged and do not validate v4.

Historical benchmark integrity and provisional calibration freshness checks do not certify independent event coverage, an unbiased 2017 rate, compatible polling, or held-out performance. Those remain prerequisites for the roadmap's analytical and forecasting claims.

## Product and claim boundary

The backend answers a conditional question: **given this starting electorate, event-generation policy, and compatible precomputed aggregate impacts, what joint campaign/opinion path results?** It is a scenario simulator, not a forecast. Two runners now serve different jobs: `opinion_scenario.run_scenario` replays a fixed path for same-path sensitivity and saved-run replay; `coupled_simulation.run_coupled_path` advances opinions after each event and passes current shares into the next event-options callback.

The coupled runner does not invent an opinion-to-event relationship. Its caller supplies the callback that determines whether current shares change the next event-option set; count and type priors remain fixed for that path. This implements event-by-event opinion feedback through opportunity eligibility while keeping event-rate and event-type models separate. `run_coupled_path_pair` uses common seeds for a selected-impact path and a zero-persuasion comparator, and reports when opinion-dependent eligibility causes their event paths to diverge.

The state is a registered-voter share vector over a fixed candidate universe, abstention, and `other`. A valid-vote view is derived only when its denominator assumptions are supplied. Generator probabilities, model-generated opinion shifts, and observed voter transitions are distinct quantities and are never combined into a single evidence grade.

## Separate event and impact responsibilities

1. **Event generation** creates or replays typed occurrences, including event type, actors, targets, details, order, and roster before/after. It answers “what happened in this path?”
2. **Ordinary-event impact lookup** uses the event's exact ontology type and declared intensity to find a paired aggregate response, and requires a reviewed exact binding of actors, targets, structured details, week, date and thread for all nonzero intensity levels. A family/intensity fallback must also have a compatible binding and be explicitly precomputed. Exact source identity and reviewed overrides remain available for legacy replay. No title similarity, actor overlap, or raw-category average selects a response. Missing or context-incompatible cells record `impact_unavailable` and leave shares unchanged; that is not evidence of no effect.
3. **Structural candidate transitions** update eligibility. A withdrawal routes the departing candidate’s current share through a separate transfer row; the default is proportional to the shares of eligible remaining choices. This is a scenario rule and is not an ordinary event persuasion effect. Candidate activation does not invent support.

Ordinary-event impacts use the aggregate update

\[p'_j = p_j + \Delta_{e,j}.\]

The vector must include every choice, sum to zero, leave inactive choices unchanged, and keep all shares in `[0,1]`. The backend rejects an infeasible vector; it does not clip, renormalize, reconstruct prior-choice rows, or apply an extra reach factor. This is necessary because the stored impact is already a population-level event-versus-control contrast.

The separate withdrawal transfer row records where the withdrawing candidate’s current support goes. It is the only use of a vote-transfer matrix in the backend scenario path. Aggregate `obsv` share changes do not identify that row.

## Current lookup and its limits

Generated and supplied path records carry `impactIntensity` (`zero`, `ordinary`, `high`, or `extreme`) and `impactIntensityBasis`. An explicit scenario override wins, followed by a validated response overlay; otherwise the adapter records `ordinary` with basis `default_ordinary`. This supplies the lookup dimension without claiming an intensity probability distribution.

The runtime contract is implemented in [`obsv_runtime.py`](../../scripts/trajectories/obsv_runtime.py). The [2027 library](../../data/trajectories/impact-library/precomputed-impact-v2.json) supplies type and intensity responses, with separate structural transfers. The 112 cells include 25 identity controls and 12 structural cells. The [response audit](../../data/trajectories/impact-library/impact-audit-2027-v1.json) found 74 of 75 modeled cells identical to control. Actor and target context is missing from the anonymous responses. See [Impact diagnostics and next steps](impact-response-diagnostics-and-next-steps.md) for the work needed before analytical use.

The batch roster is explicitly versioned as a working roster from current polling candidates, not an official 2027 ballot. The internal estimator has no `other` choice; the batch records that limitation and equal-weights its synthetic persona sample. At runtime, its candidate/abstention delta is scaled by `1 - otherShare`, under the explicit assumption that the unmodeled `other` group is unaffected. Those outputs are model-generated scenario inputs, not national voter estimates. A registered-voter path baseline is a separate input and must declare its valid-vote residual, valid-vote intention among registered voters, and abstention assumption; a template and builder are provided.

The 247-row legacy `obsv` catalog remains available for exact-identity replay and explicit reviewed overrides. Its fixed candidate universe, omitted `other` category and exploratory model-generated source cases are not a canonical type/intensity library or voter measurements. The matcher contract and the paired batch requirements are described in the [matching guide](obsv-impact-matching.md) and [impact library notes](../../data/trajectories/impact-library/README.md). The opinion-impact evaluator accepts selected hierarchical cells as well as compatible legacy exact cases, but current polls still provide no eligible held-out pair.

## Same-path comparison and replay

The runner records the baseline, typed event path, resolved impact vector or missing reason for every occurrence, structural rows, generator provenance, and source artifact hash. Its zero-impact comparison keeps the same event path and structural withdrawal behavior, while suppressing ordinary aggregate deltas. Saved run schema v4 replays from the stored impact vectors, so a later artifact revision cannot change an old run.

Weekly shares remain fixed in event-free weeks; attention decay is displayed separately and does not move shares. An impact comparison is a model-conditional sensitivity, not causal attribution. A generated path is conditional on the generator assumptions, and the historical incidence benchmark remains a separate evidence project.

## Documents and implementation

- [Opinion-engine implementation plan](opinion-engine-implementation-plan.md)
- [Obsv event-to-case matching](obsv-impact-matching.md)
- [Opinion-impact evaluation contract](opinion-impact-evaluation.md)
- [Technical specification](technical-spec.md)
- [Implementation and historical learning](implementation-and-historical-learning.md)
- [Historical event benchmark status](historical-benchmark-work-status-2026-12-12.md)
- [Legacy illustrative matrix inventory](../../data/trajectories/impact-library/README.md)
