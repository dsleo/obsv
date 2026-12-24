import raw2027 from "../../data/scenario-ensemble-2027.json";
import { pollCandidates } from "../../data/chartData";

export type Year = 2017 | 2022 | 2027;
export const years: Year[] = [2027, 2022, 2017];
export type RunoffEvent = { id: string; title: string; logOddsShift: number };
/** `effect` is the simulated change in shares of registered voters; `byAge` is the change of its first entry per age band. */
export type SimulatedEvent = {
  week: number; type: string; actors: string[]; targets: string[];
  intensity?: string; effect?: Record<string, number>; byAge?: Record<string, number>; strong?: string; weak?: string;
  reception?: "popular" | "unpopular";
};
export type EnsemblePath = {
  seed: number;
  lineup: string;
  weeks: { week: number; shares: Record<string, number> }[];
  firstRound: Record<string, number>;
  events: SimulatedEvent[];
  runoff: { finalists: string[]; winner: string; shares: Record<string, number>; shocks: RunoffEvent[] };
};
export type EnsembleDuel = { key: string; candidates: string[]; count: number; wins: Record<string, number> };
export type EnsembleGroup = { key: string; duel: string; winner: string; withdrawal: boolean; count: number; exampleSeed: number };
type Tally = { paths: number; winners: { candidate: string; count: number }[] };
export type Ensemble = {
  provenance: { paths: number; impactGain: number; policy: string; firstRoundResponse: string; primarySeed: number; validationSeed: number; start: string; weeks: number; pollsAsOf: string };
  baselineShares: Record<string, number>;
  paths: EnsemblePath[];
  duels: EnsembleDuel[];
  winners: { candidate: string; count: number }[];
  pathGroups: EnsembleGroup[];
  lineups: { id: string; openCandidates: string[]; configurations: number; pollsters: number; paths: number; duels: { key: string; count: number }[]; winners: { candidate: string; count: number }[] }[];
  runoffAssumptions: { ownRetention: number; ownCrossVote: number; eliminatedTurnout: number; distanceScale: number; candidatePositions: Record<string, number>; baselineUncommitted: string; secondRoundDates: { first: string; second: string } };
  validation: { paths: number; maxDuelFrequencyDifference: number; maxWinnerFrequencyDifference: number } | null;
  /** Past elections only: candidate names, and what happened (shares of valid votes, in percent). */
  names?: Record<string, string>;
  /** The sentence each event type and level showed the synthetic personas, keyed `type|level`. */
  wording: Record<string, string>;
  /** 2027 only: the publics each event concerns (`type|subject`); other profiles react by `outsideReach`. */
  publics?: { outsideReach: number; events: Record<string, { publics: string[]; share: number }> };
  /** Where a withdrawn candidate's voters go (fractions), and how close the rule is to its source. */
  transfer: { scale: number; nonExpressed: number; meanGap: number; meanGapProportional: number; rows: Record<string, Record<string, number>> };
  /** 2027 only: who wins when recent polls weigh more or less, and with no simulated event at all. */
  sensitivity?: { withoutEvents: Tally; halfLives: (Tally & { days: number })[] };
  observed?: { firstRound: Record<string, number>; runoff: Record<string, number>; finalists: string[]; winner: string };
};
// Only the default year ships with the page; the two past elections are fetched when chosen.
const loaded: Partial<Record<Year, Ensemble>> = { 2027: raw2027 as unknown as Ensemble };
const past = { 2017: () => import("../../data/scenario-ensemble-2017.json"), 2022: () => import("../../data/scenario-ensemble-2022.json") };
export const loadedEnsemble = (year: Year) => loaded[year] ?? null;
export async function loadEnsemble(year: Year): Promise<Ensemble> {
  return loaded[year] ??= (await past[year as keyof typeof past]()).default as unknown as Ensemble;
}

export const candidateName = (ensemble: Ensemble, id: string) =>
  ensemble.names?.[id] ?? pollCandidates.find(c => c.id === id)?.name ?? (id === "bardella" ? "Jordan Bardella" : id);
// Past elections carry full names only; the family name is everything after the first word.
export const candidateShort = (ensemble: Ensemble, id: string) =>
  ensemble.names?.[id]?.split(" ").slice(1).join(" ") ?? pollCandidates.find(c => c.id === id)?.short ?? (id === "bardella" ? "Bardella" : id);
/** The candidate whose share places the lines horizontally. */
export const anchorId = (ensemble: Ensemble) => "le-pen" in ensemble.baselineShares ? "le-pen" : "marine-le-pen";

const noon = (iso: string) => new Date(`${iso}T12:00:00Z`);
export const addDays = (iso: string, days: number) => new Date(noon(iso).getTime() + days * 864e5).toISOString().slice(0, 10);
export const weekStart = (ensemble: Ensemble, week: number) => addDays(ensemble.provenance.start, week * 7);
export const frDate = (iso: string, month: "short" | "long" = "short", year = false) => noon(iso).toLocaleDateString("fr-FR", { day: "numeric", month, ...(year ? { year: "numeric" } : {}), timeZone: "UTC" });
export type GroupedEvent = EnsemblePath["events"][number] & { count: number };
// Same week + type + actors + targets collapse into one row. Context events carry no actors, so two
// independent draws of "context:justice" in one week look identical even though they are distinct occurrences.
export const groupEvents = (events: EnsemblePath["events"]): GroupedEvent[] => {
  const rows = new Map<string, GroupedEvent>();
  for (const event of events) {
    const key = [event.week, event.type, event.actors.join(), event.targets.join()].join("|");
    const row = rows.get(key);
    if (row) row.count++; else rows.set(key, { ...event, count: 1 });
  }
  return [...rows.values()];
};
/** Effects under 0.1 point are never displayed. */
export const visible = (share: number) => Math.abs(share) >= 0.001;
/** The events of one campaign that moved the given candidates most (both finalists, for a duel). */
export const strongestEvents = (path: EnsemblePath, ids: string[], limit = 5) =>
  path.events.map((event, key) => ({ event, key, size: ids.reduce((sum, id) => sum + (visible(event.effect?.[id] ?? 0) ? Math.abs(event.effect![id]) : 0), 0) }))
    .filter(row => row.size > 0).sort((a, b) => b.size - a.size).slice(0, limit);
/** Court cases are simulated, but the site never says which candidate one concerns. */
const judicial = new Set(["judicial_matter_opened", "investigation_opened", "charge_issued", "decision_issued", "appeal_filed"]);
export const isJudicial = (event: Pick<SimulatedEvent, "type">) => judicial.has(event.type);
const unnamed = (sentence: string) => {
  const text = sentence.replace("{name}", "un candidat").replaceAll("{name}", "le candidat")
    .replaceAll("de un candidat", "d’un candidat").replaceAll("de le candidat", "du candidat").replaceAll("à le candidat", "au candidat");
  return text[0].toUpperCase() + text.slice(1);
};
/** What the synthetic personas read for one event: two sentences for a debate, none for a withdrawal. */
const subjectsOf = (event: Pick<SimulatedEvent, "type" | "actors" | "reception" | "strong" | "weak">): [string, string | undefined][] =>
  event.type === "debate" ? [["debate_strong", event.strong], ["debate_weak", event.weak]]
    : [[event.reception === "unpopular" ? `${event.type}_unpopular` : event.type, event.actors[0]]];
export const eventPublics = (ensemble: Ensemble, event: Parameters<typeof subjectsOf>[0]) =>
  subjectsOf(event).flatMap(([kind, id]) => {
    const found = ensemble.publics?.events[kind.startsWith("context:") ? kind : `${kind}|${id}`];
    return found ? [{ ...found, id }] : [];
  });
export const eventWording = (ensemble: Ensemble, event: Pick<SimulatedEvent, "type" | "actors" | "intensity" | "reception" | "strong" | "weak">) => {
  if (isJudicial(event)) {
    const sentence = ensemble.wording[`${event.type}|${event.intensity}`];
    return sentence ? [unnamed(sentence)] : [];
  }
  return subjectsOf(event).flatMap(([kind, id]) => ensemble.wording[`${kind}|${event.intensity}`]?.replaceAll("{name}", id ? candidateName(ensemble, id) : "") ?? []);
};
export const duelKey = (finalists: string[]) => [...finalists].sort().join("|");
export const hasWithdrawal = (path: EnsemblePath) => path.events.some(event => event.type === "withdrawal" || event.type === "withdrawal_with_endorsement");
export const groupFor = (path: EnsemblePath) => `${duelKey(path.runoff.finalists)}|${path.runoff.winner}|${hasWithdrawal(path) ? "withdrawal" : "no_withdrawal"}`;

export const eventLabels: Record<string, string> = { ticket_replacement: "Changement de candidat", "context:security": "Contexte de sécurité", "context:institutional": "Contexte institutionnel", "context:justice": "Contexte judiciaire", "context:social": "Contexte social", "context:economy": "Contexte économique", withdrawal_with_endorsement: "Retrait avec soutien", withdrawal: "Retrait", campaign_interview: "Entretien de campagne", campaign_visit: "Déplacement de campagne", agreement_ratified: "Accord politique", judicial_matter_opened: "Affaire judiciaire", investigation_opened: "Ouverture d’enquête", decision_issued: "Décision judiciaire", charge_issued: "Mise en examen", appeal_filed: "Appel", endorsement: "Soutien politique", proposal: "Proposition", statement: "Déclaration", debate: "Débat" };
export const eventName = (type: string) => eventLabels[type] ?? type.replaceAll("_", " ");
