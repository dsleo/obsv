# Simulated event-effect rules

**Current version: v3** (point shift, last section). The sections below keep the full history: v1 was pre-registered on
2026-11-28 before the full-archive run; every later change is a new dated version with its reason.

**Run it**
1. Simulate events: `RADAR_PROMPT_VARIANT=v2 LABEL=<name> tsx scripts/run-rank-signals.ts <event ids>` (or `--since YYYY-MM-DD` / `--all-published`).
   Every filterable subgroup is evaluated; there is no 5% direction-count prefilter. Writes `data/rank-signals/<name>{,.raw}.json`.
   Before a large batch, run the canary below.
2. Publish: `python3 scripts/analyze-point-shift.py` rebuilds `data/rank-signals/point-signals.json`, which the site reads.
   Only events with at least one retained effect get a page.
3. Gates after any prompt, model or persona change (with `RADAR_PROMPT_VARIANT=v2`): `tsx scripts/run-positive-controls.ts`,
   `LABEL=placebos-<name> tsx scripts/run-rank-signals.ts --placebos`, then `python3 scripts/check-rank-gates.py`.

*Historical note:* v1 and v2 below are written in terms of rank movement; v3 replaced it as the published measure.

## Pipeline
- Model: `gpt-6-luna` alias; the served model id is recorded in every output file (`resolvedModels`). As of 2026-11-28 the API returns only the alias (no dated snapshot), so silent model updates cannot be ruled out. Drift is caught by a **canary check** (weekly, and before any large batch): the 3 *strong* scenarios on 2 subgroups (workers 50–64, young urban graduates) plus 5 placebos, ≈ 100–150 calls. Canary passes = strong scenarios still move in ≥ 5/7 runs and no placebo shows an active move. Full gates 1–2 rerun only when the canary fails or the pipeline changes (rule 3 below).
- Prompt: `RADAR_PROMPT_VARIANT=v2` (role-play, indifference by default, magnitude follows the event's weight, withdrawals/rallies applied mechanically).
- 24 synthetic profiles per subgroup, fixed sample, **4 profiles per call**.
- Runs: 3, extended to 7 (same profiles) if any non-abstention candidate moved in any of the first 3 runs.
- Raw per-profile answers are saved.

## What counts as a move
- Within each profile's top 4 (a candidate entering or leaving the top 4 counts).
- **Active move**: the candidate's rank changes **and** its own probability moves ≥ 2 points in the same direction.
- Abstention is never a headline signal.

## What is shown
- A signal = subgroup × candidate × direction with active moves in **≥ 5 of 7 runs** and a pooled share **≥ 5 %**.
- Tier: **net** ≥ 5 %, **fort** ≥ 10 %. Below that: not shown on the homepage (« pas d'effet détectable »).
- Message: « **<Candidat> progresse / recule** chez <sous-groupe> · effet net|fort · Simulation IA ». No percentage on the homepage.

## Release gates (must pass with this exact pipeline before publishing)
1. **Placebos**: on the 59 neutral control events, false-positive rate (signals as defined above) ≤ 1 % of candidate × direction checks.
2. **Positive controls** (`scripts/fixtures/positive-control-events.json`, 4 subgroups):
   - every *strong* scenario moves its target in the expected direction in ≥ 5/7 runs in every subgroup where the target is in the top 4 before or after;
   - weak ≤ medium ≤ strong for each target × subgroup in at least 80 % of series.
3. Any prompt, model snapshot or persona-file change reruns gates 1–2.

## Decided after the archive run (from the saved raw answers, not by rerunning)
- Whether the 2-point floor becomes "≥ 2 points or ≥ 20 % of the candidate's baseline" (low-baseline candidates).
- A breadth rule (minimum number of distinct profiles behind a signal).
Both are evaluated on placebos and positive controls first; they are adopted only if gates 1–2 still pass.

## Gate results

**2026-11-28**, v2, 4 profiles per call, served model `gpt-6-luna`:
- Gate 1 placebos: 59 neutral events, 1,416 candidate × direction checks, **0 false positives** (95 % upper bound ≈ 0.2 %); no placebo needed extension past 3 runs. **PASS**
- Gate 2a strong scenarios: 12/12 (Le Pen, Mélenchon, Philippe × 4 subgroups) move their target in ≥ 5/7 runs. **PASS**
- Gate 2b dose order: 12/12 series weak ≤ medium ≤ strong. **PASS**
- Relative floor (rule B) on the same raw answers: 0 placebo false positives; raises medium-dose detection for low-baseline candidates (e.g. Mélenchon among rural retirees 3.6 % → 18.5 %). Decision still deferred to the archive run, as registered.

Data: `data/rank-movement-positive-controls/final-v2-4subgroups.json`, `data/rank-signals/placebos-v2{,.raw}.json`.
Check: `python3 scripts/check-rank-gates.py <controls> <placebos>`.

## Archive run and post-archive decisions (2026-11-28)

**Implementation clarification (not a rule change):** "≥ 2 points" is tested as ≥ 1.5 points. The model moves probabilities in whole-point steps, so most intended moves are exactly 2 points, and a strict `>= 0.02` made them depend on float/renormalisation noise (0.07 → 0.09 = 0.01999…). Gates 1–2 rechecked with the tolerance: still PASS.

**Archive** (131 events, 303 subgroups, 107 extended to 7 runs, ≈ 8,000 calls, served model `gpt-6-luna`): **4 signals on 4 events** (2 fort, 2 net), each carried by 4–8 of the 24 profiles. The current homepage rule showed 6 events; 2 are kept, 4 dropped, 2 new.

**Decisions, as registered:**
- Relative floor (rule B): **not adopted**. On the archive it changes nothing (same 4 signals), so the simpler absolute floor stays.
- Breadth: **≥ 4 distinct profiles** (1/6 of the sample) behind a signal. It changes nothing on the archive (minimum is 4) but blocks the single-profile signals seen in the controls.
- Reproducibility: the 3 events run twice under this pipeline gave the same verdicts (two signals within 1–2 points; one borderline case below threshold both times).

## v2 (2026-11-28): « léger » tier

**Why, and why after the archive run.** This rule was decided after seeing the archive, so it is a new version, not part of the pre-registration. A manual review of the 4 events dropped from the homepage found 3 with a consistent but small effect that the rank measure cannot see: no profile changes its ranking, yet almost every profile moves the same way by about 1 point (Bardella's antisemitic writings, Le Pen standing by Bardella, Mélenchon's programme). Placebos never produce that pattern.

**Rule** (per subgroup × candidate; abstention excluded; checked only when net/fort does not apply):
- Per answer: `dp = ifEvent[c] − ifNoEvent[c]` (a paired difference within one call).
- Per run: the mean of `dp` over the 24 profiles.
- **Léger** if all three hold:
  1. a 95 % Student's t confidence interval on the run means (3 or 7 runs) excludes 0, with its lower bound ≥ 0.25 point in the direction of the effect;
  2. the pooled mean shift is ≥ 0.5 point (a minimum size worth a headline);
  3. ≥ 4 distinct profiles move by ≥ 1 point in that direction at least once.
- With 3 runs the t-value is 4.30 (against 2.45 with 7), so no new trigger for the 7-run extension is needed.
- Message: « <Candidat> progresse / recule chez <sous-groupe> · effet léger · Simulation IA ». It means the candidate gains or loses intentions, not necessarily that they change rank.
- Homepage: one headline per event, its strongest tier and signal.

**Checks** (saved raw answers, no new calls; the analysis script was removed when v3 superseded this tier, see git history):
- Placebos: 0 léger.
- Positive controls: weak 0/12, medium 12/12, strong 12/12.
- Across 51,000 placebo answers, the largest mean shift for any candidate is 0.02 point; léger hits are 0.5–1.3 point.
- Archive: 16 subgroups on 7 more events (Tondelier's possible withdrawal, Bardella's writings, Retailleau's minimum retirement age, Le Pen standing by Bardella, Mélenchon's programme, Glucksmann's primary win, « Costard en Kevlar »).
- Homepage: 4 net/fort + 7 léger = 11 events.

## v3 (2026-11-28): point shift as the published measure

**Why.** Rank movement overreacts to near-ties (Retailleau / droit du sol: 5.4 % of rankings changed for +0.1 pt), cannot see candidates outside the top 4 (Tondelier), and misses consistent moves that cross no rank (Bardella's writings). The point shift is the quantity real panels and polls will report, so the simulation and the future panels will share one unit. Rank movement stays as a secondary diagnostic. Net/fort/léger tiers are not published.

**Measure** (per event × subgroup × candidate, abstention excluded as a headline):
- Per answer: `d = p_event(c) / (1 − p_event(abstention)) − p_noEvent(c) / (1 − p_noEvent(abstention))`, a change in **expressed-vote share**, within one call.
- Effect `D` = mean of `d` over the 24 profiles and all runs (3, or 7 when extended).
- Uncertainty: average each profile over its runs (24 values), then take a 95 % Student's t interval on those 24 values. This counts differences between people, not only the model's run-to-run noise.
- **Retained** if |D| ≥ 0.5 point and the interval excludes 0.
- The older 5% direction-count prefilter is not used to select subgroups for v3; it could screen out consistent sub-point changes before this test.
- Homepage: per event, the subgroup × candidate with the largest |D|, worded « <Candidat> gagne / perd X point(s) chez les <sous-groupe> · Simulation ».

**Checks** (saved raw answers, no new calls; `python3 scripts/analyze-point-shift.py`):
- Placebos: 0 / 708 checks.
- Positive controls in the expected direction: weak 0/12 (|D| ≤ 0.1 pt), medium 12/12 (0.7–2.5 pt), strong 12/12 (7.9–45.9 pt).
- Archive: 31 subgroup × candidate hits on **10 events**. Compared with v2 (net/fort + léger), the near-tie Retailleau / droit du sol (+0.1 pt) drops out.

**Open:** the 7-run extension is still triggered by rank movement; subgroups left at 3 runs are tested on 3 runs (one archive headline: Retailleau / âge de départ).
