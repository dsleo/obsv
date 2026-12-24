# 2027 Election Causal Explorer — design hand-off summary

Mood board (private canvas, five artboards): https://claude.ai/artifact/4uYoY5YxNWzr7CXY6QTLTz
Status: research round 1–2 plus a first mood board. Nothing here is final; palette and type are proposals to test.

## 1. The project in one paragraph

An interactive web experience for the 2027 French presidential election that goes beyond the polling horse race. Instead of "Candidate X has a 62% chance", it answers: **what chain of events could actually change the outcome?** Readers explore branching 20-week timelines, see how specific shocks (scandal, dropout, endorsement, economic crisis) ripple through voter blocs, and can edit the underlying assumptions (e.g. vote-transfer rates) and watch scenarios recompute live in the browser.

Existing foundation (the `observatoire-presidentielle` repo): events are analysed with AI-simulated voter profiles; effects are shown as **point shifts in expressed vote with 95% confidence intervals**, labelled "Simulation IA", and only retained when the effect is at least 0.5 point and the interval excludes zero. The explorer is the next, more ambitious layer on top of that.

## 2. Positioning and tone

- **Is:** high-craft data journalism meets an interactive strategy map. Calm, intelligent, transparent, exploratory.
- **Is not:** cable-news broadcast, sports-betting app, partisan site, sterile academic PDF, generic SaaS dashboard.
- **Emotional goal:** trust through transparency. Uncertainty should feel legible and honest, never sensational or falsely precise.
- **Avoid:** neon gradients, 3D pies, "breaking news" red banners, terminal-style density.

## 3. Four signature interactions the design must support

1. **Branching causal paths ("cruxes")** — a timeline that splits at the 2–4 decisive events separating one future from another.
2. **Voter flows and blocs** — how a shock hits specific segments and where departing voters go (adjacent candidates or abstention).
3. **The what-if matrix** — a tactile control to change transfer assumptions ("what if 60% of A's voters abstain instead of backing B?") with instant recalculation.
4. **Honest uncertainty and gating** — visual cues that separate exploratory counterfactual paths from hard polling data (soft envelopes, hatching, muted treatments, editorial labels).

## 4. Research findings that shaped the directions

| Pattern | Source | What to borrow |
|---|---|---|
| Pruned decision tree | NYT "512 Paths to the White House" ([OpenNews](https://source.opennews.org/articles/nyts-512-paths-white-house/)) | Collapse settled subtrees into single nodes; animate re-layout; hover snaps to decision nodes; auto-write the highlighted path as a plain sentence; annotated presets |
| Slider what-if tools | Cook Swingometer ([intro](https://www.cookpolitical.com/analysis/survey-research/swingometer/introducing-2024-cook-political-report-demographic-swingometer)), PollCheck ([Clacton explorer](https://www.pollcheck.co.uk/by-elections/clacton-explorer)) | Baseline beside scenario, dashed deltas, Reset, "not a projection" banner, three-step how-to |
| Uncertainty that builds trust | Northwestern ([In Dice We Trust](https://mucollective.northwestern.edu/?p=551)) | Text plus quantile dotplots built the most trust over time; countable dots, not false decimals |
| Soft probability edges | Bank of England fan charts, Winton Centre ([fuzzy plots](https://nbviewer.jupyter.org/github/WintonCentre/python-fuzzy-plots/blob/master/examples/unemployment_example.ipynb)) | Shaded bands, blurred edges |
| Alternatives beside the likely path | CHI 2019 ([paper](https://mail.zcliu.cs.umd.edu/evtSeqPrediction/evt-sequence-prediction-CHI19.pdf)) | Show less likely branches as a first-class element |
| Live-system feel | En-ROADS ([guide](https://docs.climateinteractive.org/projects/en-roads/en/latest/guide/tutorial.html)) | Move a lever, watch charts ripple (behaviour, not look) |
| Flows | Sankey ([yFiles demo](https://live.yworks.com/demos/layout/sankey/)) | Abstention as its own bottom node |
| Precomputed instant results | Penn Wharton ([simulator](https://budgetmodel.wharton.upenn.edu/tax-policy)) | Precompute a bounded grid of combinations so recalculation feels instant |
| Honest framing | Yale Budget Lab ([PDF](https://budgetlab.yale.edu/node/165/pdf)) | "Illustrative demonstrations of stylized scenarios rather than forecasts" |

Open ground: I found **no election example** of a metro-map timeline (lines that split and merge). It is a distinctive option and needs user testing.

## 5. The two directions explored

### Direction A — Warm Editorial Print
- **Canvas:** warm paper off-white (#F6F1E7), ink #1D1B18, thin rules, double-rule masthead.
- **Type:** Fraunces (headlines), Source Serif 4 (event narrative), Inter (labels), IBM Plex Mono (dates, percentages, deltas).
- **Branching:** NYT-style tidy tree. Baseline is a solid ink line; counterfactuals are dashed. Each path has a plain-sentence caption.
- **Feel:** FT / Economist / Le Monde restraint. Risk: can read as nostalgic or slow on small screens.

### Direction B — Crisp Civic Lab
- **Canvas:** dark slate (#14181D), hairline grids, light text (#E8E6E0).
- **Type:** Source Serif 4 (story), Instrument Sans (interface), JetBrains Mono (numbers).
- **Interaction:** a left control rail of sliders and presets; right side shows baseline versus scenario with a hatched uncertainty band and delta cards (cyan for the user's scenario, amber/green for deltas).
- **Timeline:** metro-map style, a neutral trunk line that splits at cruxes and rejoins, so party colours never compete with the narrative.
- **Feel:** En-ROADS behaviour with modern civic polish. Risk: drifts toward a generic dashboard if cards multiply.

**Likely best: a hybrid** — A's editorial voice and typography for narrative and event text, B's control rail and delta cards for the what-if matrix. This is my suggestion, not a decision.

## 6. Shared system (applies to either direction)

- **Colour tiers:** (1) neutral canvas and text; (2) candidate marks only; (3) an uncertainty layer that changes texture, not hue.
- **Candidate marks (placeholders, not official party colours):** radical left #A8321F, social-democrat #C0506A, ecologists #3F7D4A, centre #D4A22A, centre-right #4F86C6, far right #1F3A5F, hard right #6B4A8A, others #8A8478; abstention is outline-only, never a party colour. Marks are separated by lightness as well as hue and always paired with a text label.
- **Uncertainty states:** solid = hard data only; soft low-opacity envelope = plausible range; hatched = exploratory counterfactual; dashed outline with muted fill = gated (below threshold).
- **Typography rule:** tabular, lining numerals for all figures.

## 7. Caveats and open questions

- Research is mostly written sources; I did not view the NYT, Economist, Pudding or Décodeurs pieces as images, and found no design detail for the latter three.
- Party hues must be tested for contrast on both canvases and for colour-blind safety.
- The sketches are illustrations, not wireframes or a working prototype.
- Open decisions: pick A, B, or the hybrid; whether the metro-map timeline is worth the risk; how many cruxes to show by default (brief says 2–4); French-language typography and date/number formats ("24,6 %").
- Consistency with the live site: it already labels results "Simulation IA" and shows point shifts with confidence intervals; the explorer should keep that wording and thresholds.

## 8. Suggested asks for the designer or developer

1. Choose a direction (or hybrid) and produce high-fidelity screens for: crux timeline, event page, what-if matrix, voter-flow view.
2. Define the uncertainty and gating components (envelope, hatch, gated, label) as a small reusable set.
3. Prototype the what-if matrix on precomputed data to test "instant" feel.
4. Run a quick comprehension test on the metro-map timeline versus a tidy tree.
5. Finalise palette (accessibility-checked) and French-language type specimens.
