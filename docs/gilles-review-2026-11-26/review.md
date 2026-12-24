# L’Observatoire — review before the Gilles Finchelstein meeting

**Reviewed:** 26 November 2026  
**Scope:** local static preview at `http://127.0.0.1:4173/`; home, radar, event archive and detail, candidate directory and detail, method, about; desktop and 390 px mobile.  
**Purpose assumed:** a research/policy conversation about whether this could be useful for understanding the 2027 campaign. This is a product and presentation review, not a scientific certification or a verification of every news item.

## Verdict

The project has a strong and memorable editorial identity, a real research question, and enough substance to invite a conversation. The current preview is **not ready to be presented as a tool that detects or estimates voter movement**. It is suitable for a private discussion if you frame it as an exploratory hypothesis generator and lead with one source-linked example, its assumptions, and the validation question.

The biggest risk is a mismatch between what the product can currently support and what its interface appears to claim. The home page asks “qui change d’avis ?”, says events “déplacent les intentions de vote des Français”, and features “−15 %” as an “effet simulé”. The method page says numerical effects are not published until the method is validated and that percentages describe synthetic responses, not a share of voters. The candidate detail eventually explains its denominator; the home and event pages do not explain the featured number with equal clarity.

## What is working

- **A credible editorial form.** The warm paper palette, display typography, restrained accent color, and clear hierarchy feel appropriate to a French political research publication. It does not look like a generic analytics dashboard.
- **A product with real intellectual depth.** It brings polls, dated events, source articles, group hypotheses, and method notes into one browsable place. That can make a compelling research conversation when shown as a workflow.
- **Evidence is reachable.** Event details link to original articles, the method is available from the footer, and the candidate page provides a more careful explanation of its synthetic-response denominator.
- **The method page contains useful boundaries.** It says no real respondents are interviewed and explains that synthetic percentages are not a population estimate. The product should bring that honesty into the primary screens.

## Priority actions before presenting

### 1. Remove the ambiguity around every displayed percentage — P1

**Observed:** The home page leads with “−15 %” and “Effet simulé”; the event detail shows “10 % plus enclins à s’abstenir”; the method page says numerical effects remain unpublished pending validation. The number can be read as a percent change in vote intention, a percentage-point shift, or the share of model responses going in a direction. The candidate page defines its percentage lower down as a share of synthetic responses, but that definition is not used consistently.

**Why it matters:** A political researcher will likely ask what the denominator is before discussing the product’s usefulness. If the answer needs several screens and caveats, the opening claim has already spent trust.

**Do before the meeting:** Either hide the numerical effect cards in the demo, or label them at the point of display: **“X % des réponses de profils synthétiques vont dans cette direction — ce n’est ni une part d’électeurs, ni un effet mesuré.”** State the sample/run count, model/method version, and date in a nearby expandable “Détails”. Use “hypothèse de réaction” instead of “effet” and “groupes à explorer” instead of “les plus touchés”. Reconcile this wording with the method page.

**Acceptance check:** A first-time reader can answer “15 % de quoi ?” from the same card, without opening the method page.

### 2. Make the product promise exploratory, not causal — P1

**Observed:** “Quand l’actualité tombe, qui change d’avis ?” and “Les Français qui ont le plus bougé” imply observed change. The method says an LLM simulates conditional reactions among synthetic profiles. On the Acte VI event page, expanding “10 % plus enclins à s’abstenir” reveals a first-person quotation attributed to “Femme, 47 ans, employés, Paris” with “Abstention +3 pts”; it is not marked as generated in that display and the Paris persona is shown in an event about Tours. See [the expanded response screenshot](screenshots/generated-response.png).

**Do before the meeting:** Reframe the opening around a research task: **“Quels publics et quelles réactions mérite-t-on d’étudier après un événement ?”** Mark generated quotes **“Exemple de réponse générée par un profil fictif”**; consider removing direct quotations from the main path and showing a short mechanism summary instead. Check that quoted profiles actually meet the displayed group definition and that event geography is clear. Keep polls and simulations in visibly separate visual and verbal treatments.

**Acceptance check:** No heading, summary, quote, or chart label suggests that a real person changed their vote because of an event.

### 3. Be direct about validation and publication governance — P1

**Observed in the project’s own trust/method notes:** The response-model backtests are not distinguishable from a chance baseline in the reported comparisons. The documented v2 results include 51.6% sign agreement against 50.8% chance at seven days, and 57.4% against 57.6% at fourteen days; the notes also describe systematic directional bias. The README says there is no mandatory human review. The About page says publisher identity and public correction contact are still to be completed.

**Why it matters:** Gilles is deeply familiar with electoral opinion research. He may appreciate the discipline of showing a limitation, but will lose confidence if the product presents a validated-sounding output without stating this boundary.

**Do before the meeting:** Open with the honest status: **“We can generate and inspect hypotheses; we have not shown that these simulations predict real voter movement.”** Explain which checks are automated, what is not human-reviewed, and what evidence would change the status. Present this as a proposal for validation with polling or panel data, not as a finished forecasting method.

**Acceptance check:** You can explain, without hand-waving, what is observed, what is modeled, what is synthetic, what is checked, and what remains unvalidated in under one minute.

### 4. Lead with a source-linked example and label the counterfactual — P1

**Observed:** The event page separates its source articles from analysis, which is good. The “Et si l’événement s’était déroulé autrement ?” section then gives a detailed alternate account and consequences without a nearby label saying that the passage is generated and hypothetical. The page’s “Groupes les plus touchés” heading also gives the selection more authority than the method supports.

**Do before the meeting:** Choose one event with a clear original source, show the source first, then the proposed mechanism and group hypothesis, then the synthetic reaction. Label the alternate scenario **“Scénario fictif de comparaison, pas un fait ni une prévision.”** Explain how the group was selected and where the synthetic population does not cover the place or group.

**Acceptance check:** A reader can distinguish the source-reported event, the model’s interpretation, and the invented comparison scenario at a glance.

### 5. Fix the mobile headline clipping — P2

At 390×844, the home card’s event title is cut off inside its frame (“…place de / la Nation à Paris”), with part of the final line hidden. This is visible in [the mobile screenshot](screenshots/home-mobile.png). It is a small fix but an avoidable first-impression defect if the meeting happens on a phone or a shared narrow browser window.

## Demo flow to maximize interest

Keep the live walkthrough to about three minutes:

1. **Start from the real question:** news can move attention and campaign dynamics, but the product does not claim to measure that movement.
2. **Open one event and its source.** Establish the factual record before showing any model output.
3. **Show one group hypothesis and why it was selected.** Describe it as a question to test with people, not a finding about French voters.
4. **Show the poll radar as context.** Point out the difference between observed poll points and smoothed display, and say when the latest fieldwork occurred.
5. **End on the research invitation:** “What would be the right validation design for this—panel, event study, or another approach?”

For the meeting, do not lead with the homepage’s large percentage card until its unit and status are fixed. Have the method page and one testable source-linked example ready. Call the current version a **prototype** or **exploratory observatory**, not a validated impact-measurement tool.

## Questions Gilles is likely to ask

These are informed guesses, not claims about what he will ask. The official Fondation Jean-Jaurès profile describes his work on opinion tracking and political questions; the Fondation’s “Fractures françaises” work is an established annual quantitative survey. That makes questions about measurement, validation, and complementarity especially likely. [Gilles Finchelstein’s profile](https://www.jean-jaures.org/expert/gilles-finchelstein/), [Fractures françaises](https://www.jean-jaures.org/publication/fractures-francaises-les-resultats/).

| Likely question | Strong, honest answer to prepare |
|---|---|
| “What does this tell me that a poll or panel does not?” | It can organize source-linked events and generate hypotheses about mechanisms and groups worth testing between survey waves. It does not replace a poll, panel, or causal estimate. |
| “What exactly is the −15%? Who is in the denominator?” | Be ready with the exact artifact definition, sample count, run count, and unit. If these cannot be made clear in one sentence, remove the number from the demo. |
| “How do you know these profiles represent French voters?” | Explain the synthetic frame and historical survey prior, including geography and population coverage limits. Do not imply that the synthetic rows are a representative electorate. |
| “Have you tested whether the simulations predict real movements?” | Say that current backtests have not beaten the chance baseline in the documented comparisons. The next step is a pre-registered validation against suitable panel or poll data, with controls and a stopping rule. |
| “How do you guard against political or model bias?” | Show the documented systematic bias and controls. Explain model/version logging, placebo events, independent human checks, and a policy for suppressing outputs that fail validation. Do not claim current automated checks remove political bias. |
| “Who decides what gets published, and who corrects a false story?” | State plainly that publication is currently automatic under configured quality rules, not mandatory human editorial approval. The preview still lacks a public publisher identity and corrections contact; do not present it as publication-ready. |
| “What would you want from us?” | Ask for methodological critique and a partner to shape a validation protocol—not endorsement of the current percentages. Offer a small pilot question with a measurable pass/fail criterion. |

## Design health (expert heuristic score)

This is a qualitative review of the observed preview, not a usability study. **22/40 — significant improvements needed before a public-facing research claim.**

| Heuristic | Score /4 | Main issue |
|---|---:|---|
| Visibility of system status | 2 | Freshness, model version, and analysis status are not beside the leading claims. |
| Match with real world | 1 | “Qui change d’avis ?” implies real observed behavior. |
| User control and freedom | 3 | Navigation and archive controls are clear; no major trap observed. |
| Consistency and standards | 2 | Home, event, candidate, and method pages define the percentages differently. |
| Error prevention | 1 | A reader can mistake simulated responses and generated quotes for measured evidence. |
| Recognition over recall | 2 | Readers must remember caveats or seek them on another page. |
| Flexibility and efficiency | 2 | Useful exploration, but no obvious one-screen way to compare a hypothesis with the supporting evidence. |
| Aesthetic and minimalist design | 4 | Distinctive editorial design and strong hierarchy. |
| Error recovery | 2 | Not a central workflow in this read-only publication; correction path is not yet public. |
| Help and documentation | 3 | The method page is accessible and unusually candid, but the key explanations need to move closer to claims. |

**Cognitive load:** moderate (3/8 checklist failures): the visitor must reconcile competing meanings for the percentage; distinguish poll observations, smoothed lines, and simulations; and retain caveats across pages. The typography and content grouping otherwise support scanning.

## Review evidence and limits

Screenshots: [home desktop](screenshots/home-desktop.png), [home mobile](screenshots/home-mobile.png), [poll radar](screenshots/radar-desktop.png), [event detail](screenshots/event-detail.png), [expanded synthetic response and alternate scenario](screenshots/generated-response.png), [candidate detail](screenshots/candidate-detail.png), [method](screenshots/method.png).

I navigated the built local preview and checked the browser error log on the main pages; no browser errors were reported. I did not rerun the project’s full automated test or release suite. The repository’s existing [prelaunch register](../prelaunch-fixes.md) and [trust notes](../radar-trust.md) provide broader prior evidence; their findings are not a substitute for validation with real participants. The repository-level `AGENTS.md` references `RTK.md`, but that file was not present. The pre-existing uncommitted edit to `src/components/radar/impact.css` was preserved.
