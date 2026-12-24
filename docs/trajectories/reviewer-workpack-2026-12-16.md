# Agent-assisted tuning workpack for steps 1–4

Prepared 16 December 2026 from the current local research tree. This workpack is for agent-assisted pipeline tuning and exploratory simulation inputs. Agent outputs may propose mappings, source framing, actor exposure, and hypothetical scenario contexts. They must retain their provenance and provisional status. They do not update the canonical accepted layer or claim that simulated voter responses are empirical.

## 1. Historical occurrence identity and coding

**Agent task:** have one agent inspect the local passages and ontology, then have another agent spot-check ambiguous legal, campaign-status, and event-identity cases. The agent proposal can be used to tune exploratory replay inputs; retain unresolved cases and source IDs.

**Packet:** [78 occurrence review proposals](../../data/trajectories/historical/events/completion/review-packets-2026-12-16/occurrence-review-proposals.csv). Each row contains the current owner proposal for event ID, date, actors, targets, ontology type, structured details, and source passage references. The decision fields are empty. The separate agent-assisted derivative is linked below. It leaves this packet and canonical annotations unchanged. The cited passages are in [evidence-passages.jsonl.gz](../../data/trajectories/historical/events/evidence-passages.jsonl.gz); those passages themselves are marked unreviewed and may point to retrospective summaries. Agents can compare local evidence and flag where contemporaneous sources would strengthen the record.

Record a separate agent proposal for every row, with the original occurrence and passage IDs preserved:

- Does this describe one real event within the campaign scope?
- Is the date the occurrence date, the announcement date, or only the report date? What precision is supported?
- Are the actor, target, announcer, and participants assigned to the right fields?
- Which existing event type fits, and what evidence supports it?
- Is it a duplicate of another occurrence, a separate stage, or a repeated announcement?
- What is the earliest supported public-knowledge date, with a receipt?
- Accept, reject, or leave unresolved, with a short rationale and source receipt IDs.

Prioritize these distinctions during agent coding:

| Records | Specific question | Agent focus |
|---|---|---|
| Jadot withdrawal, endorsement, and later agreement ratification | Are these distinct steps on distinct dates? Does ratification avoid counting a second withdrawal or endorsement? | Political event coding |
| Fillon inquiry, formal investigation, and charge | Do the labels and dates match the legal stages? Does any annotation accidentally imply guilt, conviction, or disqualification? | Legal-process terminology |
| Hollande and Bayrou non-candidacy; Valls primary entry | Are these non-candidacy or primary events rather than presidential candidacy or withdrawal? | Political event coding |
| Juppé / Fillon primary result and support | Does the evidence support two separate events and their ordering? | Political event coding |
| Attal's announcement of a Macron proposal and Macron's later presentation | Is Macron the political actor, Attal the announcer, and is the later presentation materially distinct? | Actor/announcer role coding |
| Debates and interviews, including two France 2 interview fixtures | Are the participant list, format, date, and event identity represented correctly? | Event-format coding |
| Context events such as attacks, storms, legal proceedings, and international affairs | Is the event within campaign scope, and is its date the event date or reporting date? | Domain facts, when needed |
| Two `runoff-debate` records across campaigns | Do campaign and occurrence IDs keep the records distinct throughout downstream references? | ID consistency check |

Use the [agent-assisted coding derivative](../../data/trajectories/historical/events/completion/agent-tuning-2026-12-16/historical-occurrence-proposals.json) for exploratory replay where its status is `usable`. Keep unresolved cases out. The derivative retains pending canonical review status and must not be presented as an independent or complete source census.

## 2. Historical source coverage and daily counts

**Agent task:** use the retained GDELT, WCEP, source-document, and passage data to assemble a bounded historical occurrence trail and identify gaps. Agents can check whether available local evidence supports event candidates and dates. They cannot turn unsearched date/source rows into verified zeros.

**Packet:** the existing [historical review handoff](../../data/trajectories/historical/events/completion/review-handoff-2026-12-15/README.md), containing 485 campaign dates and 5,820 blank date/source rows across 12 proposed outlets. The list includes Le Monde, Le Figaro, Libération, Le Parisien, Franceinfo, Public Sénat, BFMTV, RFI, France 24, Ouest-France, Sud Ouest, and La Voix du Nord. The source panel and query plan are proposals and still need agreement.

For any targeted follow-up searches, first record:

- the campaign date boundaries and time zone;
- outlet aliases, archive locations, search language, and name variants;
- exact query families and pagination rules;
- when a search is complete, including archive failure and unavailable-day handling;
- how duplicate stories and repeated announcements are handled.

For each query or local archive inspection, retain outlet/archive, exact query, retrieval time, pagination or stopping evidence, receipt IDs, content hashes where available, access errors, and source passages. A day without hits remains unresolved when the proposed source frame has not been searched.

**Exploratory output:** an agent-coded occurrence subset with date/type/source provenance, explicitly marked `agent_assisted_lower_bound`. The canonical `reviewed-daily-panel.jsonl` remains a separate input for any completeness or validated-incidence claim. Its contract is [here](historical-reviewed-inputs.md).

An existing audit lists 587 retrieval attempts, but it is an access audit. Some pages have not had their claims and dates checked, and some retrievals failed or returned insufficient text. It cannot certify complete source coverage or verified zero-event days.

## 3. Actor status and eligible exposure

**Agent task:** infer provisional status intervals from local dated records and the explicit ontology/state rules. A second agent can flag inconsistencies. Keep assumptions and unresolved dates visible.

**Packet:** [33 actor exposure review proposals](../../data/trajectories/historical/events/completion/review-packets-2026-12-16/actor-exposure-review-proposals.csv), which connect each campaign/actor key to related occurrences. The [agent state/exposure derivative](../../data/trajectories/historical/events/completion/agent-tuning-2026-12-16/actor-state-exposure-proposals.json) covers all 33 keys. It has only partial 2017 intervals and dated-only 2022 intervals; full-campaign exposure fields remain null.

For each actor, the exploratory derivative should record:

1. A dated, contiguous status history covering the full campaign using the project states `standby`, `active`, and `withdrawn`.
2. The proposed eligible-day count for **each** campaign-dependent type in the sheet. Do not infer opportunity from the final ballot or from the events that happened to be observed.
3. Source passage IDs for status boundaries and type-specific eligibility, plus the agent/model provenance.
4. First-known-time evidence separately where a prediction as-of date is being claimed.

Examples to assess include Hollande's status before and after his non-candidacy announcement; Valls's status while contesting a primary; Jadot's status through withdrawal and the later agreement ratification; and whether Attal belongs in a proposal's actor field or only its announcer details. These examples identify questions, not prefilled answers.

## 4. Event context and intensity before precomputation

**Agent task:** draft scenario contexts and intensity bands for matched hypothetical vignettes. A separate agent should check type/actor/target consistency and state-transition rules. These are scenario definitions for simulation, not observed events or response estimates.

**Packet:** [75 matched stimulus context rows](../../data/trajectories/impact-library/review-packets-2026-12-16/stimulus-context-review.csv), arranged as 25 event-type/context groups with ordinary, high, and extreme levels. The rows contain the hypothetical vignette and current `public_awareness` descriptions. Actor, target, structured details, week, date, subject/thread, and agent tuning fields are blank by design. The agent-generated companion scenarios are in [hypothetical-scenario-tuning-v1.json](../../data/trajectories/impact-library/agent-tuning-2026-12-16/hypothetical-scenario-tuning-v1.json).

For each proposed scenario family, inspect the ordinary, high, and extreme rows together. Use the same `contextGroupId` and one shared actor/target/details/week/date/subject binding across all three levels. Only the predeclared intensity dimension should vary. Record a cross-level consistency decision before any precompute. The agents should decide:

- What observable evidence distinguishes ordinary, high, and extreme levels? If the dimension is public awareness, define a measurement source and thresholds. Do not call media attention event severity.
- Does the same event core remain fixed across the three levels? Are reach, exposure, attention, event content, and response assumptions kept distinct?
- Who performed the action, who was affected, who announced it, and which candidate or subject is actually implicated?
- What exact structured event details, campaign week, event date, subject/thread ID, and ordered actor/target IDs define the match?
- What evidence supports a proposed response assumption? Keep response deltas unset unless a separate, explicitly synthetic sensitivity profile is intentionally being run.
- Is this one of the three roster-changing structural event types: `withdrawal`, `withdrawal_with_endorsement`, or actual `disqualification`? Those use the separate structural transfer route. A permission to seek disqualification, an inquiry, investigation, charge, decision, or appeal is not itself a roster change and must not be assigned a structural transfer.

**Impact-library rule:** empirical precomputes still require a compatible reviewed binding that describes the actual generated occurrence closely enough to match its event type, intensity, ordered actors and targets, structured details, week, date, and subject/thread. Unknown date or thread must remain unknown. A generic category average or an anonymous vignette cannot be attached to a newly generated named-actor event. If the generated event has no reviewed compatible cell, record `impact_unavailable` and leave it out of the applied share changes.

The 112-row manifest has 75 modeled event/intensity cells, 25 constructed zero identity controls, and 12 structural rows. Those are design/inventory counts, not 112 measured effects. The 25 matched scenario groups include seven public-context variants. The current stimuli use public awareness as the matched intensity dimension. It does not establish severity or voter exposure. The existing synthetic libraries do not carry reviewed named actor/target bindings, so they cannot presently supply nonzero impacts for new generated events. The agent scenario template file provides 25 hypothetical cores and role slots, with all impact deltas null. Agent review of scenario wording and a binding improves context coding for simulation; it does not demonstrate actual voter responses.

## Scope for this phase

Use the first four tasks to tune and exercise event generation, historical replay, actor-state handling, and hypothetical context matching. The current objective is a reproducible scenario pipeline. The agent-tuned scenario companion is design input only and does not provide nonzero impacts. Current generated 2027 paths can be run with `--allow-unavailable` for mechanics diagnostics; their summary keeps every missing impact visible. Keep event simulations and any opinion-response assumptions clearly labeled by source and evidence grade. Polling validation and empirical response validation are outside this phase.
