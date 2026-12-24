// Method v2: per-persona vote distributions with and without the reported event, on bigger samples,
// repeated to measure stability. Hypothesis only (see docs/radar-trust.md).
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { appendFileSync, readFileSync } from "node:fs";
import { z } from "zod";
import { callStructuredModel } from "./openaiStructured";
import { hydrate, loadPersonas } from "./personaIndex";
import { sampleSegmentPersonas } from "./relativeResponse";
import { OPTIONS, anchored, baseline, pollTarget, type Dist, type Option } from "./baseline";
import type { RadarEvent, SegmentPreview } from "./pipeline";
import type { RadarPersona } from "../../src/lib/radar/ontology";
import { pollCandidates, pollObservations } from "../../src/data/chartData";
import { candidateBloc } from "../../src/lib/radar/highlights";
export { OPTIONS, baseline };

// Backtests replay another election's roster through the same code: OBSV_ROSTER_JSON is a file of [{ id, name }].
const ROSTER: { id: string; name: string }[] = process.env.OBSV_ROSTER_JSON ? JSON.parse(readFileSync(process.env.OBSV_ROSTER_JSON, "utf8")) : pollCandidates;
const CANDIDATE_IDS = ROSTER.map((candidate) => candidate.id) as string[];
const candidateShape = Object.fromEntries([
  ...CANDIDATE_IDS.map((id) => [id, z.number()]),
  ["abstention", z.number()],
]);
const dist = z.strictObject(candidateShape as Record<string, z.ZodNumber>);
const base = { personaId: z.string(), ifNoEvent: dist, ifEvent: dist };
const plain = z.object({ responses: z.array(z.object({ ...base, mechanism: z.string() })) });
const pairedOnly = z.object({ responses: z.array(z.object(base)) });
const pairedReversed = z.object({ responses: z.array(z.object({ personaId: z.string(), ifEvent: dist, ifNoEvent: dist })) });
// Role-play: the persona's own words first (a short first-person reaction), then the numbers.
const roleplay = z.object({ responses: z.array(z.object({ personaId: z.string(), reaction: z.string(), ifNoEvent: dist, ifEvent: dist, why: z.string(), whyFor: z.string() })) });

// Baseline: "survey" = 2022 survey-model prior; "poll" (default) = the same prior re-anchored on the polls of the 45 days before the event.
export const BASELINE_MODE = process.env.ANALYZE_BASELINE === "survey" ? "survey" : "poll";
// Persona view: "roleplay" (default) = the model plays the person from the full profile; "demographic" = a few demographic fields + baseline.
export const PERSONA_MODE = process.env.ANALYZE_PERSONA === "demographic" ? "demographic" : "roleplay"; // role-play is the default: on 30 neutral controls it cut false positives 4.5 % -> 0 % and the far-right bias 4x (docs/radar-trust.md section 9)

const normalise = (d: Dist): Dist => {
  const total = OPTIONS.reduce((sum, key) => sum + Math.max(0, d[key]), 0) || 1;
  return Object.fromEntries(OPTIONS.map((key) => [key, Math.max(0, d[key]) / total])) as Dist;
};

export type CandidateDist = Record<string, number>;
/** A candidate-level state immediately before an event, keyed by persona ID. */
export type CurrentStateMap = Record<string, CandidateDist>;

/** Validate externally supplied per-persona states without silently repairing them. */
export function validateCurrentStates(currentStates: CurrentStateMap, personas: RadarPersona[]): CurrentStateMap {
  const expectedIds = personas.map((persona) => persona.id);
  if (new Set(expectedIds).size !== expectedIds.length) throw new Error("Selected persona roster contains duplicate IDs");
  const expected = new Set(expectedIds);
  const supplied = Object.keys(currentStates);
  if (supplied.length !== expected.size || supplied.some((id) => !expected.has(id))) {
    throw new Error("Current states must contain exactly one entry for every selected persona");
  }
  const keys = [...CANDIDATE_IDS, "abstention", "other"].sort();
  for (const id of expectedIds) {
    const state = currentStates[id];
    if (!state || typeof state !== "object" || Array.isArray(state)) throw new Error(`Missing current state for persona ${id}`);
    const actualKeys = Object.keys(state).sort();
    if (actualKeys.length !== keys.length || actualKeys.some((key, index) => key !== keys[index])) {
      throw new Error(`Current state for persona ${id} must contain exactly the candidate roster, abstention and other`);
    }
    let total = 0;
    for (const key of keys) {
      const value = state[key];
      if (typeof value !== "number" || !Number.isFinite(value) || value < 0) {
        throw new Error(`Current state for persona ${id} has an invalid share for ${key}`);
      }
      total += value;
    }
    if (Math.abs(total - 1) > 1e-6) throw new Error(`Current state for persona ${id} must sum to 1 (got ${total})`);
    if (state.other >= 1) throw new Error(`Current state for persona ${id} must retain positive represented-choice mass`);
  }
  return currentStates;
}

/** OBSV currently models candidates and abstention; keep the unmodeled `other` mass fixed. */
export function stateForObsv(current: CandidateDist): CandidateDist {
  const other = current.other;
  if (typeof other !== "number" || !Number.isFinite(other) || other < 0 || other >= 1) {
    throw new Error("Current state must have represented candidate and abstention mass above zero, plus an `other` share");
  }
  const represented = 1 - other;
  return Object.fromEntries([...CANDIDATE_IDS, "abstention"].map((key) => [key, current[key] / represented]));
}

/** Validate the provider's raw no-event vector before using the supplied baseline.
 * Comparison is in OBSV's represented-choice space, with `other` held outside it.
 * Never normalize a malformed or changed baseline into an apparent match.
 */
export function validateRawNoEventBaseline(current: CandidateDist, raw: unknown): void {
  const expected = stateForObsv(current);
  const keys = [...CANDIDATE_IDS, "abstention"];
  if (!raw || typeof raw !== "object" || Array.isArray(raw)
      || Object.keys(raw).length !== keys.length
      || keys.some((key) => !Object.hasOwn(raw, key))) {
    throw new Error("OBSV raw no-event baseline must contain exactly the represented candidate roster and abstention");
  }
  const baseline = raw as Record<string, unknown>;
  let total = 0;
  for (const key of keys) {
    const value = baseline[key];
    if (typeof value !== "number" || !Number.isFinite(value) || value < 0 || value > 1) {
      throw new Error("OBSV raw no-event baseline contains an invalid share");
    }
    total += value;
  }
  if (Math.abs(total - 1) > 1e-6) {
    throw new Error("OBSV raw no-event baseline must sum to 1");
  }
  if (keys.some((key) => Math.abs((baseline[key] as number) - expected[key]) > 1e-8)) {
    throw new Error("OBSV raw no-event baseline differs from the current represented-choice state");
  }
}

/** Restore the full registered-voter vector after OBSV returns candidate/abstention shares. */
export function restoreOtherMass(current: CandidateDist, representedAfter: CandidateDist): CandidateDist {
  const other = current.other;
  stateForObsv(current);
  const keys = [...CANDIDATE_IDS, "abstention"];
  if (!representedAfter || typeof representedAfter !== "object" || Array.isArray(representedAfter)
      || Object.keys(representedAfter).length !== keys.length
      || keys.some((key) => !Object.hasOwn(representedAfter, key))) {
    throw new Error("OBSV event response must contain exactly the represented candidate roster and abstention");
  }
  const values = Object.fromEntries(keys.map((key) => {
    const value = representedAfter[key];
    if (typeof value !== "number" || !Number.isFinite(value) || value < 0) {
      throw new Error(`OBSV event response has an invalid share for ${key}`);
    }
    return [key, value];
  }));
  const total = keys.reduce((sum, key) => sum + values[key], 0);
  if (Math.abs(total - 1) > 1e-6) throw new Error(`OBSV event response must sum to 1 (got ${total})`);
  const normalizedAfter = Object.fromEntries(keys.map((key) => [key, values[key] / total]));
  return Object.fromEntries([
    ...CANDIDATE_IDS.map((key) => [key, normalizedAfter[key] * (1 - other)]),
    ["abstention", normalizedAfter.abstention * (1 - other)],
    ["other", other],
  ]);
}

const normaliseCandidate = (d: CandidateDist): CandidateDist => {
  const total = [...CANDIDATE_IDS, "abstention"].reduce((sum, key) => sum + Math.max(0, Number(d[key] ?? 0)), 0) || 1;
  return Object.fromEntries([...CANDIDATE_IDS, "abstention"].map((key) => [key, Math.max(0, Number(d[key] ?? 0)) / total]));
};

function blocDistribution(d: CandidateDist): Dist {
  const out = Object.fromEntries(OPTIONS.map((key) => [key, 0])) as Dist;
  for (const id of CANDIDATE_IDS) {
    const bloc = candidateBloc[id];
    if (bloc) out[bloc as Option] += d[id] ?? 0;
  }
  out.abstention = d.abstention ?? 0;
  return out;
}

function candidateShares(target: Record<string, number> | null): Record<string, number> {
  const fallback = Object.fromEntries(CANDIDATE_IDS.map((id) => [id, 1 / CANDIDATE_IDS.length]));
  if (!target) return fallback;
  const sums = Object.fromEntries(CANDIDATE_IDS.map((id) => [id, Math.max(0, target[id] ?? 0)]));
  const total = CANDIDATE_IDS.reduce((sum, id) => sum + sums[id], 0);
  return total ? Object.fromEntries(CANDIDATE_IDS.map((id) => [id, sums[id] / total])) : fallback;
}

function candidatePollTarget(isoDate: string): Record<string, number> | null {
  const t = Date.parse(isoDate);
  const recent = pollObservations.filter((poll) => Date.parse(poll.fieldworkEnd) <= t && Date.parse(poll.fieldworkEnd) > t - 45 * 86_400_000);
  const use = recent.length ? recent : pollObservations.filter((poll) => Date.parse(poll.fieldworkEnd) <= t).slice(-5);
  if (!use.length) return null;
  const sums = Object.fromEntries(CANDIDATE_IDS.map((id) => [id, 0])) as Record<string, number>;
  for (const poll of use) for (const id of CANDIDATE_IDS) sums[id] += (poll.values as Record<string, number>)[id] ?? 0;
  return Object.fromEntries(CANDIDATE_IDS.map((id) => [id, sums[id] / use.length]));
}

function candidateBaseline(persona: RadarPersona, candidateTarget: Record<string, number> | null, blocTarget: Record<string, number> | null, priorMass: number[]): CandidateDist {
  const base = blocTarget ? anchored(persona, blocTarget, priorMass) : baseline(persona);
  const bloc = base ?? { radical_left: .2, left: .2, center: .2, right: .1, far_right: .2, abstention: .1 };
  const shares = candidateShares(candidateTarget);
  const byBloc = Object.fromEntries(OPTIONS.slice(0, 5).map((key) => [key, 0])) as Record<string, number>;
  for (const id of CANDIDATE_IDS) if (candidateBloc[id]) byBloc[candidateBloc[id]] += shares[id];
  return Object.fromEntries([
    ...CANDIDATE_IDS.map((id) => [id, (bloc as Record<string, number>)[candidateBloc[id] ?? "center"] * (shares[id] / (byBloc[candidateBloc[id] ?? "center"] || 1))]),
    ["abstention", bloc.abstention],
  ]);
}

/** Deterministic base distributions for building an explicitly calibrated synthetic panel. */
export async function createPanelBaselineInputs({ personaIndex, asOf, size, seed, populationWeightArtifact }:
  { personaIndex: string; asOf: string; size: number; seed: string; populationWeightArtifact?: string }) {
  if (!Number.isInteger(size) || size < 1 || !seed) throw new Error("panel size and deterministic seed are required");
  const { personas: indexed, priorMass } = await loadPersonas(personaIndex);
  if (size > indexed.length) throw new Error(`panel size ${size} exceeds persona index size ${indexed.length}`);
  const hash = (value: string) => createHash("sha256").update(`${seed}|${value}`).digest("hex");
  let selectedSlim: typeof indexed;
  let weights: Record<string, number>;
  let weighting: Record<string, unknown>;
  if (populationWeightArtifact) {
    const raw = await readFile(populationWeightArtifact, "utf8");
    const weightById = new Map<string, { weight: number; cell: string }>();
    for (const line of raw.split(/\r?\n/)) {
      if (!line.trim()) continue;
      const row = JSON.parse(line) as { personaId?: string; adultPopulationWeight?: number; cell?: string };
      if (typeof row.personaId !== "string" || typeof row.cell !== "string" ||
          typeof row.adultPopulationWeight !== "number" || !Number.isFinite(row.adultPopulationWeight) ||
          row.adultPopulationWeight < 0 || weightById.has(row.personaId)) {
        throw new Error("population weight sidecar contains an invalid or duplicate row");
      }
      weightById.set(row.personaId, { weight: row.adultPopulationWeight, cell: row.cell });
    }
    if (weightById.size !== indexed.length || indexed.some((persona) => !weightById.has(persona.id))) {
      throw new Error("population weight sidecar must cover the exact persona index");
    }
    const groups = new Map<string, { people: typeof indexed; mass: number }>();
    for (const persona of indexed) {
      const row = weightById.get(persona.id)!;
      if (row.weight <= 0) continue;
      const group = groups.get(row.cell) ?? { people: [], mass: 0 };
      group.people.push(persona);
      group.mass += row.weight;
      groups.set(row.cell, group);
    }
    if (!groups.size || size < groups.size) throw new Error(`panel size ${size} cannot cover all ${groups.size} supported population cells`);
    const quotas = new Map([...groups.keys()].map((cell) => [cell, 1]));
    let remaining = size - groups.size;
    while (remaining > 0) {
      const eligible = [...groups].filter(([cell, group]) => quotas.get(cell)! < group.people.length);
      if (!eligible.length) throw new Error("requested panel size exceeds supported population frame size");
      const totalMass = eligible.reduce((sum, [, group]) => sum + group.mass, 0);
      const allocation = eligible.map(([cell, group]) => ({ cell, group, ideal: remaining * group.mass / totalMass }));
      let assigned = 0;
      for (const item of allocation) {
        const capacity = item.group.people.length - quotas.get(item.cell)!;
        const count = Math.min(capacity, Math.floor(item.ideal));
        if (count > 0) { quotas.set(item.cell, quotas.get(item.cell)! + count); assigned += count; }
      }
      remaining -= assigned;
      if (!remaining) break;
      let assignedRemainder = 0;
      for (const item of allocation.sort((a, b) => (b.ideal % 1) - (a.ideal % 1) || a.cell.localeCompare(b.cell))) {
        if (!remaining) break;
        if (quotas.get(item.cell)! >= item.group.people.length) continue;
        quotas.set(item.cell, quotas.get(item.cell)! + 1);
        remaining -= 1;
        assignedRemainder += 1;
      }
      if (!assigned && !assignedRemainder) throw new Error("could not allocate the panel across supported population cells");
    }
    selectedSlim = [];
    weights = {};
    for (const [cell, group] of [...groups].sort(([a], [b]) => a.localeCompare(b))) {
      const count = quotas.get(cell)!;
      const picked = [...group.people].sort((a, b) => hash(`${cell}|${a.id}`).localeCompare(hash(`${cell}|${b.id}`)) || a.id.localeCompare(b.id)).slice(0, count);
      for (const persona of picked) { selectedSlim.push(persona); weights[persona.id] = group.mass / count; }
    }
    const selectedWeightTotal = Object.values(weights).reduce((sum, value) => sum + value, 0);
    weights = Object.fromEntries(Object.entries(weights).map(([id, value]) => [id, value / selectedWeightTotal]));
    const qa = JSON.parse(await readFile(`${populationWeightArtifact}.qa.json`, "utf8")) as {
      source?: string; scope?: string; geographyLevel?: string; regions?: Record<string, { coverage?: number; total?: number; covered?: number }>;
    };
    const regionRows = Object.values(qa.regions ?? {});
    const targetMass = regionRows.reduce((sum, row) => sum + Number(row.total ?? 0), 0);
    const supportedMass = regionRows.reduce((sum, row) => sum + Number(row.covered ?? 0), 0);
    const normalized = Object.values(weights);
    weighting = {
      method: "stratified_sample_with_INSEE_resident_adult_age_sex_region_poststratification",
      sourceArtifact: populationWeightArtifact,
      sourceSha256: createHash("sha256").update(raw).digest("hex"),
      source: qa.source,
      scope: qa.scope,
      geographyLevel: qa.geographyLevel,
      supportedCells: groups.size,
      supportedResidentAdultMass: [...groups.values()].reduce((sum, group) => sum + group.mass, 0),
      sampleCellCounts: Object.fromEntries(quotas),
      targetAdultPopulationCoverage: targetMass ? supportedMass / targetMass : null,
      effectiveSampleSize: 1 / normalized.reduce((sum, value) => sum + value * value, 0),
      coverageByRegion: qa.regions ?? {},
      weightBasis: "INSEE 2022 resident-adult age × sex × region poststratification on supported cells; not registered-elector weights or a probability sample",
    };
  } else {
    selectedSlim = [...indexed].sort((a, b) => hash(a.id).localeCompare(hash(b.id)) || a.id.localeCompare(b.id)).slice(0, size);
    weights = Object.fromEntries(selectedSlim.map((persona) => [persona.id, 1 / size]));
    weighting = { method: "equal_synthetic_convenience_weights", weightBasis: "equal synthetic convenience weights; not survey-design weights and not nationally representative" };
  }
  const selected = await hydrate(personaIndex, selectedSlim);
  const candidateTarget = BASELINE_MODE === "poll" ? candidatePollTarget(asOf) : null;
  const blocTarget = BASELINE_MODE === "poll" ? pollTarget(asOf) : null;
  return {
    personaIds: selected.map((persona) => persona.id),
    baselines: Object.fromEntries(selected.map((persona) => [persona.id,
      candidateBaseline(persona, candidateTarget, blocTarget, priorMass)])),
    personaIndexSize: indexed.length,
    weights,
    weighting,
    selection: populationWeightArtifact ? "deterministic_stratified_hash_sample_with_population_cell_calibration" : "deterministic_hash_sample_not_probability_sample",
    seed,
    asOf,
    baselineMode: BASELINE_MODE,
  };
}

function rng(seed: string) { // small seeded PRNG so bootstrap intervals are reproducible
  let a = parseInt(createHash("sha256").update(seed).digest("hex").slice(0, 8), 16);
  return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

// Experimental (RADAR_PROMPT_VARIANT=v2): positive controls showed the model ignores withdrawals/rallies of secondary
// candidates and caps moves at ~10 points even for decisive news. v2 keeps the "indifference by default" rule but
// states that the size of the move follows the event's weight, and that changes to the candidate field apply mechanically.
const PROMPT_VARIANT = process.env.RADAR_PROMPT_VARIANT ?? "current";
const COMMON = (poll: boolean) => PROMPT_VARIANT === "v2" ? COMMON_V2(poll) : COMMON_CURRENT(poll);
const COMMON_V2 = (poll: boolean) => `Pour chaque personne, donnez deux distributions d’intention de vote à la présidentielle sur les candidats fournis et l’abstention (un nombre entre 0 et 1 par candidat, somme égale à 1) : « ifNoEvent » : le monde où l’événement n’a PAS eu lieu (ignorez-le totalement, y compris ses conséquences) ; « ifEvent » : l’événement a eu lieu et la personne en a connaissance. Partez de la distribution de base fournie (modèle d’enquête 2022${poll ? " recalé sur le niveau des sondages récents" : ""}, contexte faible) ; « ifNoEvent » reste proche de cette base. Dans « ifEvent », écartez-vous-en seulement pour une raison concrète liée à l’événement ; sans raison concrète, rien ne change. L’ampleur suit le poids réel de l’événement pour cette personne : la plupart des nouvelles ne changent rien ou presque ; une nouvelle décisive pour elle peut déplacer beaucoup. Si l’événement modifie l’offre électorale (un candidat se retire, devient inéligible, ou se rallie à un autre), appliquez-le dans « ifEvent » : un candidat qui ne se présente plus reçoit 0, et ses intentions se reportent là où cette personne irait (le candidat soutenu, un autre candidat, ou l’abstention). Un même événement peut mobiliser ou démobiliser : estimez aussi l’abstention. Fournissez exactement une réponse par personne, avec toutes les clés candidat et abstention.`;
const COMMON_CURRENT = (poll: boolean) => `Pour chaque personne, donnez deux distributions d’intention de vote à la présidentielle sur les candidats fournis et l’abstention (un nombre entre 0 et 1 par candidat, somme égale à 1) : « ifNoEvent » : l’événement n’a pas eu lieu ; « ifEvent » : l’événement a eu lieu et la personne en a connaissance. Partez de la distribution de base fournie (modèle d’enquête 2022${poll ? " recalé sur le niveau des sondages récents" : ""}, contexte faible) et écartez-vous-en seulement pour une raison concrète liée à l’événement ; sans raison concrète, les distributions restent égales à la base, y compris pour l’abstention. Un déplacement raisonnable est de quelques points, rarement plus de 10 points, et seulement pour les personnes réellement concernées. Un même événement peut mobiliser ou démobiliser : estimez aussi l’abstention. Fournissez exactement une réponse par personne, avec toutes les clés candidat et abstention.`;

const SYSTEM_DEMOGRAPHIC = (poll: boolean) => `Vous estimez, pour des profils synthétiques français, leur intention de vote à la présidentielle selon deux mondes. ${COMMON(poll)} Ne devinez ni parti préféré ni idéologie à partir de la profession, de l’âge ou du lieu. Expliquez en français, en une phrase, le mécanisme concret ou son absence (champ « mechanism »).`;

const SYSTEM_ROLEPLAY = (poll: boolean) => `Vous incarnez des personnes françaises. On vous décrit chacune en détail (âge, métier, lieu, biographie, contexte électoral de sa commune). Pour chaque personne, mettez-vous à sa place : ce que SA situation, SES habitudes et SES valeurs probables lui feraient penser de l’actualité décrite, comme si vous étiez elle, et non comme un analyste politique. Beaucoup de gens suivent peu l’actualité politique : sans lien concret avec sa vie, son quotidien ou ses convictions, la personne ne change rien à son intention de vote. Chaque personne répond indépendamment des autres. Pour chacune, écrivez d’abord « reaction » : une ou deux phrases à la première personne (ce que vous pensez de cette nouvelle, ou si elle vous laisse indifférent), puis les distributions, puis « why » et « whyFor » : si « ifEvent » s’écarte de « ifNoEvent » d’au moins deux points, « whyFor » est la clé (candidat ou abstention) qui bouge le plus et « why » une phrase à la première personne qui donne la raison concrète de CE déplacement-là, pour ce choix précis (par exemple pourquoi vous vous abstiendriez, ou pourquoi vous voteriez moins pour tel candidat) ; sinon deux chaînes vides. ${COMMON(poll)}`;

const CANDIDATE_DEF = Object.fromEntries([
  ...ROSTER.map((candidate) => [candidate.id, candidate.name]),
  ["abstention", "ne vote pas"],
]);

/** Local electoral context of the persona's commune (observed results), compact. */
function localContext(p: RadarPersona) {
  // OBSV_LOCAL_CONTEXT_ELECTIONS (comma list, may be empty) keeps later results out of a historical backtest prompt.
  const elections = process.env.OBSV_LOCAL_CONTEXT_ELECTIONS?.split(",").filter(Boolean) ?? ["2022_pres_t1", "2024_euro_t1", "2026_muni_t1"];
  return (p.historicalContext ?? []).filter((row) => elections.includes(row.electionId))
    .map((row) => ({ scrutin: row.electionId, abstention_commune: `${Math.round(row.abstentionShare * 100)} %`, premiers_choix_commune: row.voteVectorEligible ? row.choices.slice(0, 2).map((choice) => `${choice.label} ${Math.round(choice.shareOfRegistered * 100)} % des inscrits`) : [] }));
}

type Answer = { personaId: string; ifNoEvent: CandidateDist; ifEvent: CandidateDist; mechanism?: string; reaction?: string; why?: string; whyFor?: string };

const PAIRED_SYSTEM = `Pour chaque profil synthétique, renvoyez uniquement deux distributions d'intention de vote, avec exactement tous les candidats fournis et l'abstention : ifNoEvent (événement absent) et ifEvent (événement connu). Partez de la distribution de base fournie. Par défaut, laissez les deux distributions identiques ; ne les modifiez que si un mécanisme concret lié à l'événement le justifie pour ce profil. Les distributions sont normalisées à 1. Ne produisez aucun commentaire.`;
const STATEFUL_BASELINE_RULE = " La distribution candidate/abstention de base est l'état immédiatement avant l'événement, conditionnellement aux choix modélisés. Recopiez-la exactement dans ifNoEvent ; estimez ifEvent conditionnellement à cet état. La part `other` est maintenue séparément et constante.";
/** Hash of the exact fixed system prompt used by stateful compact-paired calls. */
export const statefulPromptSha256 = createHash("sha256").update(PAIRED_SYSTEM + STATEFUL_BASELINE_RULE).digest("hex");

function personaViews(personas: RadarPersona[], roleplay: boolean, base0: (p: RadarPersona) => Record<string, number>) {
  return personas.map((p) => roleplay ? {
    id: p.id, profil: { age: p.age, sexe: p.sex, diplome: p.education, profession: p.occupation, foyer: p.household, situation: p.maritalStatus, commune: p.commune, departement: p.department, densite: p.geography?.density ?? null },
    biographie: p.profileNarrative, parcours_professionnel: p.professionalNarrative, contexte_local: localContext(p), distribution_de_base: base0(p),
  } : {
    id: p.id, age: p.age, sex: p.sex, education: p.education, occupation: p.occupation, household: p.household, commune: p.commune, department: p.department, baseline: base0(p),
  });
}

type DiagnosticCapture = (record: { system: string; user: string; rawResponses: Answer[]; diagnostics: { model: string; resolvedModel?: string; responseId?: string; outputText: string }; seed: string; armOrder: string }) => void;

async function askBatch(event: Pick<RadarEvent, "title" | "description" | "occurredAt">, personas: RadarPersona[], seed: string, candidateTarget: Record<string, number> | null, blocTarget: Record<string, number> | null, priorMass: number[], compactPaired = false, matchedPaired = false, armOrder: "control_first" | "event_first" = "control_first", capture?: DiagnosticCapture, currentStates?: CurrentStateMap) {
  const order = [...CANDIDATE_IDS, "abstention"].sort((a, b) => createHash("sha256").update(`${seed}${a}`).digest("hex").localeCompare(createHash("sha256").update(`${seed}${b}`).digest("hex"))); // candidates shown in a seeded random order: no positional bias
  const base0 = (p: RadarPersona) => {
    const currentBase = currentStates ? stateForObsv(currentStates[p.id]) : null;
    return Object.fromEntries(order.map((key) => {
      const value = currentBase?.[key] ?? candidateBaseline(p, candidateTarget, blocTarget, priorMass)[key];
      return [key, currentStates ? value : Number(value.toFixed(3))];
    }));
  };
  const rp = PERSONA_MODE === "roleplay", poll = !!candidateTarget;
  const view = personaViews(personas, rp, base0);
  const schema = (compactPaired || matchedPaired ? (armOrder === "event_first" ? pairedReversed : pairedOnly) : rp ? roleplay : plain) as unknown as z.ZodType<{ responses: Answer[] }>;
  const pairedSystem = PAIRED_SYSTEM;
  const armDefinitions = armOrder === "event_first" ? "ifEvent décrit le monde où il se produit avec le niveau d’intensité indiqué. ifNoEvent décrit le monde où cet événement précis ne se produit pas." : "ifNoEvent décrit le monde où cet événement précis ne se produit pas. ifEvent décrit le monde où il se produit avec le niveau d’intensité indiqué.";
  const matchedSystem = `Pour chaque profil synthétique, estimez deux distributions d'intention de vote sur tous les candidats fournis et l'abstention. ${armDefinitions} Gardez les autres circonstances et le profil identiques. Utilisez la distribution de base fournie comme point de départ pour les deux mondes. Une différence peut être positive, négative ou nulle selon le mécanisme plausible pour ce profil. Chaque distribution somme à 1. Renvoyez uniquement les deux distributions par profil.`;
  const baselineRule = currentStates ? STATEFUL_BASELINE_RULE : "";
  const system = (matchedPaired ? matchedSystem : compactPaired ? pairedSystem : rp ? SYSTEM_ROLEPLAY(poll) : SYSTEM_DEMOGRAPHIC(poll)) + baselineRule;
  const user = JSON.stringify({ evenement: { titre: event.title, description: event.description }, definitions_des_candidats: CANDIDATE_DEF, personnes: view });
  const out = await callStructuredModel({
    schema, schemaName: matchedPaired ? "radar_probabilistic_matched_paired_v2" : compactPaired ? "radar_probabilistic_paired_only_v1" : `radar_probabilistic_response_v2${rp ? "_roleplay" : ""}`, stageName: "radar_probabilistic_response",
    system,
    user,
  });
  const wanted = new Set(personas.map((p) => p.id)), seen = new Set<string>();
  for (const r of out.data.responses) { if (!wanted.has(r.personaId) || seen.has(r.personaId)) throw new Error("Unexpected or duplicate persona response"); seen.add(r.personaId); }
  if (seen.size !== wanted.size) throw new Error("The model omitted a sampled persona");
  // Diagnostic collectors can retain the actual structured response even when
  // the raw baseline check below rejects it. The capture destination is private.
  capture?.({ system, user, rawResponses: out.data.responses, diagnostics: out.diagnostics, seed, armOrder });
  if (currentStates) {
    for (const row of out.data.responses) validateRawNoEventBaseline(currentStates[row.personaId], row.ifNoEvent);
  }
  return out.data.responses.map((r) => ({ personaId: r.personaId, ifNoEvent: currentStates?.[r.personaId] ?? normaliseCandidate(r.ifNoEvent), ifEvent: currentStates ? restoreOtherMass(currentStates[r.personaId], r.ifEvent) : normaliseCandidate(r.ifEvent), text: r.mechanism ?? r.reaction ?? "", why: r.why ?? "", whyFor: r.whyFor ?? "" }));
}

/** One state-conditioned OBSV call for an explicit exposed subset of personas. */
export async function evaluateCurrentStateEvent(
  event: Pick<RadarEvent, "title" | "description" | "occurredAt">,
  currentStates: CurrentStateMap,
  { seed = "stateful-panel-event", personaIndex = process.env.RADAR_PERSONA_INDEX || "data/radar/personas.jsonl", batch = 4, concurrency = 4, diagnosticMatchedPrompt = false, diagnosticArmOrder = "control_first" }:
    { seed?: string; personaIndex?: string; batch?: number; concurrency?: number; diagnosticMatchedPrompt?: boolean; diagnosticArmOrder?: "control_first" | "event_first" } = {},
) {
  const ids = Object.keys(currentStates);
  if (diagnosticArmOrder !== "control_first" && diagnosticArmOrder !== "event_first") throw new Error("Invalid diagnostic arm order");
  if (!ids.length) throw new Error("At least one exposed persona with a current state is required");
  if (!Number.isInteger(batch) || batch < 1 || !Number.isInteger(concurrency) || concurrency < 1) {
    throw new Error("batch and concurrency must be positive integers");
  }
  const { personas: indexed, priorMass } = await loadPersonas(personaIndex);
  const requested = new Set(ids);
  const slim = indexed.filter((persona) => requested.has(persona.id));
  if (slim.length !== requested.size) throw new Error("Current states contain persona IDs missing from the configured persona index");
  const personas = await hydrate(personaIndex, slim);
  validateCurrentStates(currentStates, personas);
  const candidateTarget = BASELINE_MODE === "poll" ? candidatePollTarget(event.occurredAt) : null;
  const blocTarget = BASELINE_MODE === "poll" ? pollTarget(event.occurredAt) : null;
  const chunks = Array.from({ length: Math.ceil(personas.length / batch) }, (_, index) => personas.slice(index * batch, (index + 1) * batch));
  const responses: Awaited<ReturnType<typeof askBatch>> = [];
  const diagnostics: { model: string; resolvedModel?: string; responseId?: string; outputText: string; promptSha256: string; requestSha256: string }[] = [];
  for (let offset = 0; offset < chunks.length; offset += concurrency) {
    const group = chunks.slice(offset, offset + concurrency);
    const results = await Promise.all(group.map(async (chunk, index) => {
      const localStates = Object.fromEntries(chunk.map((persona) => [persona.id, currentStates[persona.id]]));
      const capture: DiagnosticCapture = (record) => {
        if (process.env.OBSV_DIAGNOSTIC_CAPTURE_PATH) {
          appendFileSync(process.env.OBSV_DIAGNOSTIC_CAPTURE_PATH, JSON.stringify(record) + "\n", { mode: 0o600 });
        }
        diagnostics.push({ ...record.diagnostics, promptSha256: createHash("sha256").update(record.system).digest("hex"), requestSha256: createHash("sha256").update(JSON.stringify({ system: record.system, user: record.user })).digest("hex") });
      };
      return askBatch(event, chunk, `${seed}|b${offset + index}`, candidateTarget, blocTarget, priorMass,
        !diagnosticMatchedPrompt, diagnosticMatchedPrompt, diagnosticArmOrder, capture, localStates);
    }));
    responses.push(...results.flat());
  }
  return {
    responses: Object.fromEntries(responses.map((row) => [row.personaId, row.ifEvent])),
    baselines: Object.fromEntries(responses.map((row) => [row.personaId, row.ifNoEvent])),
    diagnostics,
    diagnosticPromptVariant: diagnosticMatchedPrompt ? "matched_exploratory" : "compact_default",
    diagnosticArmOrder,
    stateTreatment: "other_mass_fixed; OBSV conditions on represented candidates plus abstention",
    evidenceGrade: "unvalidated_llm_directional_hypothesis" as const,
    claimBoundary: "Synthetic model response conditional on supplied state; not an observed voter effect or causal estimate.",
  };
}

/** Experimental one-transfer representation. No normalization or clipping. */
export type SimplexTransfer = { sourceChoice: string; destinationChoice: string; transferFraction: number };
export function applySimplexTransfer(current: CandidateDist, transfer: SimplexTransfer): CandidateDist {
  validateCurrentStates({ input: current }, [{ id: "input" } as RadarPersona]);
  const allowed = new Set([...CANDIDATE_IDS, "abstention"]);
  if (!transfer || !allowed.has(transfer.sourceChoice) || !allowed.has(transfer.destinationChoice)) {
    throw new Error("Transfer choices must be represented candidates or abstention");
  }
  if (typeof transfer.transferFraction !== "number" || !Number.isFinite(transfer.transferFraction)
      || transfer.transferFraction < 0 || transfer.transferFraction > 1) {
    throw new Error("Transfer fraction must be finite and between zero and one");
  }
  const result = { ...current };
  if (transfer.sourceChoice !== transfer.destinationChoice) {
    const amount = current[transfer.sourceChoice] * transfer.transferFraction;
    result[transfer.sourceChoice] = current[transfer.sourceChoice] - amount;
    result[transfer.destinationChoice] = current[transfer.destinationChoice] + amount;
  }
  return result;
}

const transferSchemaFor = (choices: string[]) => {
  const transferChoice = z.enum(choices as [string, ...string[]]);
  return z.strictObject({ responses: z.array(z.strictObject({
    personaId: z.string(), sourceChoice: transferChoice, destinationChoice: transferChoice,
    transferFraction: z.number().min(0).max(1),
  })) });
};
const TRANSFER_SYSTEM = `Pour chaque profil synthétique, considérez sa distribution de base comme la distribution sans événement. Estimez sa réaction conditionnelle à l'événement, qui peut être positive, négative ou nulle. Renvoyez exactement un transfert entre deux choix représentés : sourceChoice, destinationChoice, et transferFraction entre 0 et 1, fraction de la part de sourceChoice à transférer. Choisissez transferFraction égal à 0 si aucun changement n'est justifié. Les choix autorisés sont les candidats fournis et abstention ; la part other reste fixe. Un transfert unique ne décrit pas tous les changements possibles. Renvoyez uniquement les réponses structurées par profil.`;
class TransferValidationError extends Error {}

/** Diagnostic only: a single bounded transfer per persona, with constructed baseline. */
export async function evaluateDiagnosticSimplexEvent(
  event: Pick<RadarEvent, "title" | "description" | "occurredAt">, currentStates: CurrentStateMap,
  { seed = "stateful-panel-event", personaIndex = process.env.RADAR_PERSONA_INDEX || "data/radar/personas.jsonl", batch = 4, concurrency = 1, inactiveChoices = [] }:
    { seed?: string; personaIndex?: string; batch?: number; concurrency?: number; inactiveChoices?: string[] } = {},
) {
  const ids = Object.keys(currentStates);
  if (!ids.length || !Number.isInteger(batch) || batch < 1 || !Number.isInteger(concurrency) || concurrency < 1) throw new Error("Diagnostic transfer needs personas and a positive batch and concurrency");
  const { personas: indexed } = await loadPersonas(personaIndex);
  const requested = new Set(ids);
  const slim = indexed.filter((persona) => requested.has(persona.id));
  if (slim.length !== requested.size) throw new Error("Current states contain persona IDs missing from the configured persona index");
  const personas = await hydrate(personaIndex, slim);
  validateCurrentStates(currentStates, personas);
  const chunks = Array.from({ length: Math.ceil(personas.length / batch) }, (_, index) => personas.slice(index * batch, (index + 1) * batch));
  const responses: CurrentStateMap = {};
  const diagnostics: { model: string; resolvedModel?: string; responseId?: string; outputText: string; promptSha256: string; requestSha256: string }[][] = chunks.map(() => []);
  // Path runs set OBSV_DROP_PANEL_ZERO_CHOICES: a withdrawn candidate has zero share for every supplied persona, so it is
  // kept out of the prompt and the allowed transfers. ponytail: inferred from the states, which is only safe for a large
  // exposed panel; pass the active roster explicitly if small panels ever run with withdrawals.
  const dropZero = process.env.OBSV_DROP_PANEL_ZERO_CHOICES === "1";
  if (inactiveChoices.some((key) => !CANDIDATE_IDS.includes(key) || ids.some((id) => currentStates[id][key] > 1e-8))) throw new Error("Invalid inactive choice or nonzero inactive mass");
  const activeChoices = [...CANDIDATE_IDS, "abstention"].filter((key) => !inactiveChoices.includes(key) && (!dropZero || key === "abstention" || ids.some((id) => currentStates[id][key] > 0)));
  const activeSet = new Set(activeChoices);
  const activeSchema = transferSchemaFor(activeChoices);
  const activeDefinitions = Object.fromEntries(Object.entries(CANDIDATE_DEF).filter(([key]) => activeSet.has(key)));
  // Chunks are independent requests; results are stored by chunk index so output order does not depend on timing.
  let next = 0;
  const runChunk = async (index: number, chunk = chunks[index], suffix = "") => {
    const batchSeed = `${seed}|b${index}${suffix}`;
    const order = activeChoices.slice().sort((a, b) => createHash("sha256").update(`${batchSeed}${a}`).digest("hex").localeCompare(createHash("sha256").update(`${batchSeed}${b}`).digest("hex")));
    const base0 = (p: RadarPersona) => {
      const state = stateForObsv(currentStates[p.id]);
      return Object.fromEntries(order.map((key) => [key, state[key]]));
    };
    const user = JSON.stringify({ evenement: { titre: event.title, description: event.description }, definitions_des_candidats: activeDefinitions, personnes: personaViews(chunk, PERSONA_MODE === "roleplay", base0) });
    const out = await callStructuredModel({ schema: activeSchema, schemaName: "radar_stateful_single_transfer_diagnostic_v1", stageName: "radar_probabilistic_response", system: TRANSFER_SYSTEM, user });
    if (process.env.OBSV_DIAGNOSTIC_CAPTURE_PATH) {
      appendFileSync(process.env.OBSV_DIAGNOSTIC_CAPTURE_PATH, JSON.stringify({ system: TRANSFER_SYSTEM, user, rawTransfers: out.data.responses, diagnostics: out.diagnostics, seed: batchSeed, armOrder: "constructed_baseline" }) + "\n", { mode: 0o600 });
    }
    const wanted = new Set(chunk.map((p) => p.id));
    const seen = new Set<string>();
    for (const row of out.data.responses) {
      if (!wanted.has(row.personaId) || seen.has(row.personaId)) throw new TransferValidationError("Unexpected or duplicate persona transfer");
      seen.add(row.personaId);
      if (!activeSet.has(row.sourceChoice) || !activeSet.has(row.destinationChoice)) throw new TransferValidationError("Transfer names an inactive choice");
    }
    if (seen.size !== wanted.size) throw new TransferValidationError("The model omitted a sampled persona transfer");
    for (const row of out.data.responses) responses[row.personaId] = applySimplexTransfer(currentStates[row.personaId], row);
    diagnostics[index].push({ ...out.diagnostics, promptSha256: createHash("sha256").update(TRANSFER_SYSTEM).digest("hex"), requestSha256: createHash("sha256").update(JSON.stringify({ system: TRANSFER_SYSTEM, user })).digest("hex") });
  };
  await Promise.all(Array.from({ length: Math.min(concurrency, chunks.length) }, async () => {
    while (next < chunks.length) {
      const index = next++;
      try { await runChunk(index); } catch (first) {
        if (!(first instanceof TransferValidationError)) throw first;
        try { await runChunk(index); } catch (second) {
          if (!(second instanceof TransferValidationError) || chunks[index].length === 1) throw second;
          for (const [i, persona] of chunks[index].entries()) {
            try { await runChunk(index, [persona], `|single${i}`); }
            catch (error) { if (!(error instanceof TransferValidationError)) throw error; await runChunk(index, [persona], `|single${i}`); }
          }
        }
      }
    }
  }));
  return { responses, baselines: currentStates, diagnostics: diagnostics.flat(), diagnosticPromptVariant: "simplex_transfer_exploratory",
    diagnosticArmOrder: "constructed_baseline", stateTreatment: "constructed baseline; one bounded transfer; other fixed",
    evidenceGrade: "unvalidated_llm_directional_hypothesis" as const,
    claimBoundary: "Experimental one-transfer synthetic response, not an observed voter effect or causal estimate." };
}

const retry = async <T>(run: () => Promise<T>) => { try { return await run(); } catch { return run(); } };
type Row = { personaId: string; profile: string; before: CandidateDist; after: CandidateDist; delta: CandidateDist; text: string; why: string; whyFor: string };

/** n personas per run (batches of `batch`, in parallel), `runs` independent samples. Effect = mean(ifEvent - ifNoEvent), bootstrap 95% interval. */
export async function evaluateSegmentEffect(event: RadarEvent, segment: SegmentPreview, { n = 24, batch = PERSONA_MODE === "roleplay" ? 4 : 8, runs = 2 } = {}) {
  const { priorMass } = await loadPersonas(process.env.RADAR_PERSONA_INDEX || "data/radar/personas.jsonl");
  const candidateTarget = BASELINE_MODE === "poll" ? candidatePollTarget(event.occurredAt.slice(0, 10)) : null;
  const blocTarget = BASELINE_MODE === "poll" ? pollTarget(event.occurredAt.slice(0, 10)) : null;
  let matched = 0;
  const diff = (a: CandidateDist, b: CandidateDist) => Object.fromEntries([...CANDIDATE_IDS, "abstention"].map((key) => [key, a[key] - b[key]]));
  const perRun: Row[][] = await Promise.all(Array.from({ length: runs }, async (_, run) => {
    const { matches, selected } = await sampleSegmentPersonas(event, segment, n, `run${run}`);
    matched = matches;
    const chunks = Array.from({ length: Math.ceil(selected.length / batch) }, (_, i) => selected.slice(i * batch, (i + 1) * batch));
    const answers = (await Promise.all(chunks.map((chunk, i) => retry(() => askBatch(event, chunk, `${segment.id}|${run}|${i}`, candidateTarget, blocTarget, priorMass))))).flat();
    const profileOf = (id: string) => { const p = selected.find((x) => x.id === id); return p ? `${p.sex}, ${p.age} ans, ${p.occupation.toLowerCase()}, ${p.commune}` : ""; };
    return answers.map((a) => ({ personaId: a.personaId, profile: profileOf(a.personaId), before: a.ifNoEvent, after: a.ifEvent, delta: diff(a.ifEvent, a.ifNoEvent), text: a.text, why: a.why, whyFor: a.whyFor }));
  }));
  const all = perRun.flat();
  const random = rng(`${event.title}|${segment.id}`);
  const mean = (rows: CandidateDist[], key: string) => rows.reduce((sum, r) => sum + r[key], 0) / (rows.length || 1);
  const summarise = (keys: string[], pick: (r: Row) => Record<string, number> | null) => {
    const sets = perRun.map((rows) => rows.map(pick).filter((d): d is Dist => d != null)), flat = sets.flat();
    if (!flat.length) return undefined;
    return Object.fromEntries(keys.map((key) => {
      const boots = Array.from({ length: 400 }, () => mean(Array.from({ length: flat.length }, () => flat[Math.floor(random() * flat.length)]), key)).sort((a, b) => a - b);
      const runMeans = sets.map((rows) => mean(rows, key));
      return [key, { mean: mean(flat, key), lo: boots[10], hi: boots[389], stable: runMeans.every((m) => Math.sign(m) === Math.sign(runMeans[0]) && Math.abs(m) >= 0.005) }];
    }));
  };
  const candidateKeys = [...CANDIDATE_IDS, "abstention"];
  const candidateEffect = summarise(candidateKeys, (r) => r.delta);
  const candidateLevels = Object.fromEntries(candidateKeys.map((key) => {
    const before = mean(all.map((row) => row.before), key);
    const after = mean(all.map((row) => row.after), key);
    return [key, { before, after, change: after - before }];
  }));
  const argmax = (distribution: CandidateDist) => candidateKeys.reduce((best, key) => distribution[key] > distribution[best] ? key : best, candidateKeys[0]);
  const candidateTransitions: Record<string, Record<string, number>> = Object.fromEntries(candidateKeys.map((key) => [key, {}]));
  for (const row of all) {
    const from = argmax(row.before), to = argmax(row.after);
    candidateTransitions[from][to] = (candidateTransitions[from][to] ?? 0) + 1;
  }
  // Preserve the original bloc-level contract for backtests and consumers.
  const toBloc = (candidate: CandidateDist | null): Dist | null => candidate ? blocDistribution(candidate) : null;
  const blocKeys = [...OPTIONS];
  const effect = summarise(blocKeys, (r) => toBloc(r.delta));
  // Direction counts kept for the existing UI: |per-persona delta| >= 2 points.
  const summary = Object.fromEntries(OPTIONS.map((key) => [key, {
    toward: all.filter((r) => blocDistribution(r.delta)[key] >= 0.02).length,
    away: all.filter((r) => blocDistribution(r.delta)[key] <= -0.02).length,
    noClearChange: all.filter((r) => Math.abs(blocDistribution(r.delta)[key]) < 0.02).length,
  }]));
  const candidateSummary = Object.fromEntries([...CANDIDATE_IDS, "abstention"].map((key) => [key, {
    toward: all.filter((r) => r.delta[key] >= 0.02).length,
    away: all.filter((r) => r.delta[key] <= -0.02).length,
    noClearChange: all.filter((r) => Math.abs(r.delta[key]) < 0.02).length,
  }]));
  // Quotes: for each candidate with a non-zero net balance (toward - away, the figure the site shows), the persona's own stated reason (`why`, written after the numbers, only if it is about this very choice: `whyFor`) from the persona who moved most in that direction (>= 2 points).
  const quotes = Object.fromEntries(candidateKeys.flatMap((key) => {
    const { toward, away } = candidateSummary[key];
    const sign = toward > away ? 1 : away > toward ? -1 : 0;
    if (!sign) return [];
    const best = all.filter((r) => r.why.trim() && r.whyFor === key && sign * r.delta[key] >= 0.02).sort((a, b) => sign * b.delta[key] - sign * a.delta[key])[0];
    return best ? [[key, { text: best.why, profile: best.profile, direction: sign > 0 ? "toward" : "away", points: Math.round(best.delta[key] * 100) }]] : [];
  }));
  return { segmentId: segment.id, segmentName: segment.name, matchedCount: matched, sampledCount: all.length, runs, comparator: segment.counterfactual.comparator,
    selection: "deterministic_diversity_sample_by_2022_prior", evidenceGrade: "unvalidated_llm_directional_hypothesis" as const,
    effect, ...(candidateEffect ? { candidateEffect } : {}), summary, candidateSummary, candidateLevels, candidateTransitions, mechanisms: all.slice(0, 3).map((r) => r.text).filter(Boolean), quotes,
    note: "Effet estimé = différence entre deux distributions de vote simulées (avec / sans l’événement) sur des profils synthétiques, avec intervalle de bootstrap. Hypothèse non validée par des réponses humaines ; ce n’est pas une prévision de vote.",
  };
}

export async function evaluateGlobalEffect(event: RadarEvent, scenario: { intervention: string; comparator: string; outcomeToMeasure: string; reason: string }, index: number, opts?: Parameters<typeof evaluateSegmentEffect>[2]) {
  const segment = {
    id: `global_${index + 1}`, name: "Whole-index scenario", mechanism: scenario.reason, reason: scenario.reason, all: [], any: [], none: [], place: { commune: "", department: "" },
    resolvedPlace: null, membershipGaps: [], measurementNeeds: [scenario.outcomeToMeasure],
    counterfactual: { intervention: scenario.intervention, comparator: scenario.comparator, outcomeToMeasure: scenario.outcomeToMeasure },
    count: 0, countIncludingNarrativeRules: 0, distinctCommunes: 0, samplePersonaIds: [], status: "filterable_discovery_sample",
  } as SegmentPreview;
  return { ...(await evaluateSegmentEffect(event, segment, { n: 48, ...opts })), scope: "global_distributed_discovery_sample" as const };
}

/** Repeated paired calls over one fixed persona sample; aggregate first-choice flows for exploratory transition reports. */
export async function evaluateRepeatedFirstChoiceTransitions(event: RadarEvent, segment: SegmentPreview, { n = 24, repetitions = 3 } = {}) {
  const { priorMass } = await loadPersonas(process.env.RADAR_PERSONA_INDEX || "data/radar/personas.jsonl");
  const candidateTarget = BASELINE_MODE === "poll" ? candidatePollTarget(event.occurredAt.slice(0, 10)) : null;
  const blocTarget = BASELINE_MODE === "poll" ? pollTarget(event.occurredAt.slice(0, 10)) : null;
  const { matches, selected } = await sampleSegmentPersonas(event, segment, n, "fixed-first-choice-sample");
  const keys = [...CANDIDATE_IDS, "abstention"];
  const argmax = (distribution: CandidateDist) => keys.reduce((best, key) => distribution[key] > distribution[best] ? key : best, keys[0]);
  const runs: Record<string, Record<string, number>>[] = [];
  const askComplete = async (run: number) => {
    let error: unknown;
    for (let attempt = 0; attempt < 5; attempt += 1) {
      try { return await askBatch(event, selected, `${segment.id}|first-choice|${run}|attempt${attempt}`, candidateTarget, blocTarget, priorMass); }
      catch (caught) { error = caught; }
    }
    throw error instanceof Error ? error : new Error("Repeated first-choice call failed");
  };
  for (let run = 0; run < repetitions; run += 1) {
    const answers = await askComplete(run);
    const transitions: Record<string, Record<string, number>> = Object.fromEntries(keys.map((key) => [key, {}]));
    for (const answer of answers) {
      const from = argmax(answer.ifNoEvent), to = argmax(answer.ifEvent);
      transitions[from][to] = (transitions[from][to] ?? 0) + 1;
    }
    runs.push(transitions);
  }
  return { matchedCount: matches, sampledCount: selected.length, repetitions, runs };
}

/** Repeated paired calls over the same sample; summarizes candidate rank movement where a candidate is top four before or after. */
export async function evaluateRepeatedRankMovement(event: RadarEvent, segment: SegmentPreview, { n = 24, repetitions = 3, topK = 4, sampleSeedEvent = event, firstRun = 0, batch = n, compactPaired = false, matchedPaired = false, fixedSample, diagnosticArmOrder = "control_first", captureDiagnostic, currentStates }: { n?: number; repetitions?: number; topK?: number; sampleSeedEvent?: RadarEvent; firstRun?: number; batch?: number; compactPaired?: boolean; matchedPaired?: boolean; fixedSample?: { matches: number; selected: RadarPersona[] }; diagnosticArmOrder?: "control_first" | "event_first"; captureDiagnostic?: DiagnosticCapture; currentStates?: CurrentStateMap } = {}) {
  const { priorMass } = await loadPersonas(process.env.RADAR_PERSONA_INDEX || "data/radar/personas.jsonl");
  const candidateTarget = BASELINE_MODE === "poll" ? candidatePollTarget(event.occurredAt.slice(0, 10)) : null;
  const blocTarget = BASELINE_MODE === "poll" ? pollTarget(event.occurredAt.slice(0, 10)) : null;
  const { matches, selected } = fixedSample ?? await sampleSegmentPersonas(sampleSeedEvent, segment, n, "fixed-first-choice-sample");
  if (currentStates) validateCurrentStates(currentStates, selected);
  const keys = [...CANDIDATE_IDS, "abstention"];
  const probabilityTotals = { withoutEvent: Object.fromEntries(keys.map((key) => [key, 0])) as CandidateDist, withEvent: Object.fromEntries(keys.map((key) => [key, 0])) as CandidateDist };
  let responseCount = 0;
  const runs: Record<string, { improved: number; worsened: number; unchanged: number; enteredTopK: number; exitedTopK: number; rankShiftTotal: number; eligibleCount: number; probabilityToward: number; probabilityAway: number; activeImproved: number; activeWorsened: number }>[] = [];
  const askComplete = async (run: number) => {
    let error: unknown;
    for (let attempt = 0; attempt < 5; attempt += 1) {
      try {
        // batch < n splits the sample into independent calls, so one call's reading of the event cannot sway the whole run.
        const chunks = Array.from({ length: Math.ceil(selected.length / batch) }, (_, i) => selected.slice(i * batch, (i + 1) * batch));
        const suffix = batch < selected.length ? "|b" + batch : "";
        return (await Promise.all(chunks.map((chunk, i) => askBatch(event, chunk, `${segment.id}|rank-movement|${run}|attempt${attempt}${suffix}${chunks.length > 1 ? "|" + i : ""}`, candidateTarget, blocTarget, priorMass, compactPaired, matchedPaired, diagnosticArmOrder, captureDiagnostic, currentStates ? Object.fromEntries(chunk.map((persona) => [persona.id, currentStates[persona.id]])) : undefined)))).flat();
      }
      catch (caught) { error = caught; }
    }
    throw error instanceof Error ? error : new Error("Repeated rank movement call failed");
  };
  const rawAnswers: Awaited<ReturnType<typeof askBatch>>[] = [];
  for (let run = firstRun; run < firstRun + repetitions; run += 1) {
    const answers = await askComplete(run);
    rawAnswers.push(answers);
    const counts = Object.fromEntries(keys.map((key) => [key, { improved: 0, worsened: 0, unchanged: 0, enteredTopK: 0, exitedTopK: 0, rankShiftTotal: 0, eligibleCount: 0, probabilityToward: 0, probabilityAway: 0, activeImproved: 0, activeWorsened: 0 }])) as Record<string, { improved: number; worsened: number; unchanged: number; enteredTopK: number; exitedTopK: number; rankShiftTotal: number; eligibleCount: number; probabilityToward: number; probabilityAway: number; activeImproved: number; activeWorsened: number }>;
    const rank = (distribution: CandidateDist) => Object.fromEntries([...keys].sort((a, b) => distribution[b] - distribution[a] || a.localeCompare(b)).map((key, index) => [key, index + 1])) as Record<string, number>;
    for (const answer of answers) {
      const before = rank(answer.ifNoEvent), after = rank(answer.ifEvent);
      responseCount += 1;
      for (const key of keys) {
        probabilityTotals.withoutEvent[key] += answer.ifNoEvent[key];
        probabilityTotals.withEvent[key] += answer.ifEvent[key];
      }
      for (const key of keys) {
        const probabilityDelta = answer.ifEvent[key] - answer.ifNoEvent[key];
        if (probabilityDelta >= 0.02) counts[key].probabilityToward += 1;
        if (probabilityDelta <= -0.02) counts[key].probabilityAway += 1;
        if (before[key] > topK && after[key] > topK) continue;
        const change = before[key] - after[key];
        const count = counts[key];
        count.eligibleCount += 1;
        count.rankShiftTotal += change;
        if (change > 0) count.improved += 1;
        else if (change < 0) count.worsened += 1;
        else count.unchanged += 1;
        // "Active" move: the rank changes AND the candidate's own probability moves >= 2 points the same way (excludes near-tie swaps).
        // 0.015, not 0.02: the model moves in whole points, so an intended 2-point move must not depend on renormalisation noise.
        if (change > 0 && probabilityDelta >= 0.015) count.activeImproved += 1;
        if (change < 0 && probabilityDelta <= -0.015) count.activeWorsened += 1;
        if (before[key] > topK && after[key] <= topK) count.enteredTopK += 1;
        if (before[key] <= topK && after[key] > topK) count.exitedTopK += 1;
      }
    }
    runs.push(counts);
  }
  const probabilityVectors = {
    withoutEvent: Object.fromEntries(keys.map((key) => [key, probabilityTotals.withoutEvent[key] / (responseCount || 1)])),
    withEvent: Object.fromEntries(keys.map((key) => [key, probabilityTotals.withEvent[key] / (responseCount || 1)])),
  };
  if (currentStates) {
    const meanOther = selected.reduce((sum, persona) => sum + currentStates[persona.id].other, 0) / (selected.length || 1);
    probabilityVectors.withoutEvent.other = meanOther;
    probabilityVectors.withEvent.other = meanOther;
  }
  const baselines = Object.fromEntries(selected.map((p) => [p.id, currentStates?.[p.id] ?? candidateBaseline(p, candidateTarget, blocTarget, priorMass)]));
  return { matchedCount: matches, sampledCount: selected.length, repetitions, topK, runs, probabilityVectors, rawAnswers, baselines,
    ...(currentStates ? { otherTreatment: "fixed_other_mass; OBSV response is conditional on represented candidates plus abstention" } : {}) };
}

export { SYSTEM_ROLEPLAY, SYSTEM_DEMOGRAPHIC, CANDIDATE_DEF }; // read by scripts/prompt-map.ts
