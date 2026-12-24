import { duelKey, type Ensemble, type EnsemblePath } from "./ensemble-data";

/** `[from][to]` weights typed by the visitor, and the candidates they pull out at the starting point. */
export type Edits = { rows: Record<string, Record<string, number>>; out: string[] };
export const noEdits: Edits = { rows: {}, out: [] };
type Exit = [candidate: string, week: number, gains: Record<string, number>, lost: number];
type Draw = [lineup: number, day: number[], shift: number, z: number, exits: Exit[], aliases: Record<string, string>];
export type Draws = {
  model: { ids: string[]; positions: number[]; ownRetention: number; ownCrossVote: number; eliminatedTurnout: number; distanceScale: number;
    pairs: Record<string, number>; unpolledSd: number; duelSd: number; lineups: number[][];
    /** Weekly duel drift (logits), weeks simulated, and how old each duel average already is, in weeks. */
    weeklySd: number; weeks: number; pairAges: Record<string, number> };
  draws: Draw[];
};
type Shares = Record<string, number>;

const logit = (p: number) => Math.log(p / (1 - p));
const logistic = (x: number) => 1 / (1 + Math.exp(-Math.max(-50, Math.min(50, x))));

/** Give `amount` to the candidates still standing, following `row` (abstention takes its own part). */
function give(shares: Shares, amount: number, row: Shares, gone: Set<string>) {
  const open = Object.entries(row).filter(([id]) => id !== "abstention" && !gone.has(id) && shares[id] > 0);
  const total = open.reduce((sum, [, v]) => sum + v, 0);
  if (!total) return;
  const expressed = 1 - (row.abstention ?? 0);
  for (const [id, v] of open) shares[id] += amount * expressed * v / total;
  if ("abstention" in shares) shares.abstention += amount * (row.abstention ?? 0);
}

/** Apply the edits to one campaign's shares; `week` undefined means election day. */
function applyEdits(shares: Shares, exits: Exit[], edits: Edits, defaults: Ensemble["transfer"]["rows"], week?: number) {
  const next = { ...shares };
  const gone = new Set([...edits.out, ...exits.filter(([, when]) => week === undefined || when <= week).map(([c]) => c)]);
  for (const [candidate, when, gains, lost] of exits) {
    // A withdrawal the campaign drew anyway: undo what each candidate received and hand it out again.
    if (!edits.rows[candidate] || edits.out.includes(candidate) || (week !== undefined && when > week)) continue;
    for (const [id, v] of Object.entries(gains)) next[id] = Math.max(0, next[id] - v);
    if ("abstention" in next) next.abstention = Math.max(0, next.abstention - (lost - Object.values(gains).reduce((a, b) => a + b, 0)));
    give(next, lost, edits.rows[candidate], gone);
  }
  for (const candidate of edits.out) {
    const held = next[candidate] ?? 0;
    if (!held) continue;
    next[candidate] = 0;
    give(next, held, edits.rows[candidate] ?? defaults[candidate], gone);
  }
  return next;
}

/** The two rounds of runoff_ensemble.py, from first-round shares. */
function runoff(model: Draws["model"], day: Shares, [lineup, , shift, z, , aliases]: Draw) {
  const { ids, positions, ownRetention: own, ownCrossVote: cross, eliminatedTurnout: turnout, distanceScale: scale } = model;
  const [a, b] = ids.filter(id => day[id] > 0).sort((x, y) => day[y] - day[x]);
  const position = (id: string) => positions[ids.indexOf(id)];
  const share = (shares: Shares, push: number) => {
    let va = own * shares[a] + cross * shares[b], vb = own * shares[b] + cross * shares[a];
    for (const id of ids) {
      if (id === a || id === b) continue;
      const fraction = logistic((Math.abs(position(id) - position(b)) - Math.abs(position(id) - position(a))) / scale + push);
      va += shares[id] * turnout * fraction;
      vb += shares[id] * turnout * (1 - fraction);
    }
    return va / (va + vb);
  };
  const [namedA, namedB] = [a, b].map(id => aliases[id] ?? id);
  const sign = namedA < namedB ? 1 : -1;
  let value = sign * logit(share(day, shift));
  const pair = duelKey([namedA, namedB]);
  const poll = model.pairs[pair];
  const drift = model.weeklySd * Math.sqrt(model.weeks + (poll === undefined ? 0 : model.pairAges[pair] ?? 0));
  if (poll === undefined) value += z * Math.hypot(model.unpolledSd, drift);
  else {
    const base = Object.fromEntries(ids.map((id, i) => [id, model.lineups[lineup][i]]));
    value += logit(poll) - sign * logit(share(base, 0)) + z * Math.hypot(model.duelSd, drift);
  }
  const first = logistic(sign * value);
  return { finalists: [namedA, namedB], winner: first >= 0.5 ? namedA : namedB, shares: { [namedA]: first, [namedB]: 1 - first } };
}

/** The ensemble the page would show with these transfers. Events already drawn are not replayed. */
export function recompute(ensemble: Ensemble, data: Draws, edits: Edits): Ensemble {
  const { model, draws } = data;
  const duels = new Map<string, Ensemble["duels"][number]>();
  const winners = new Map<string, number>();
  const results = draws.map(draw => {
    const day = applyEdits(Object.fromEntries(model.ids.map((id, i) => [id, draw[1][i]])), draw[4], edits, ensemble.transfer.rows);
    const result = runoff(model, day, draw);
    const key = duelKey(result.finalists);
    const duel = duels.get(key) ?? { key, candidates: key.split("|"), count: 0, wins: Object.fromEntries(key.split("|").map(id => [id, 0])) };
    duel.count++; duel.wins[result.winner]++;
    duels.set(key, duel);
    winners.set(result.winner, (winners.get(result.winner) ?? 0) + 1);
    return { day, result, draw };
  });
  const paths: EnsemblePath[] = ensemble.paths.map(path => {
    const { day, result, draw } = results[path.seed - ensemble.provenance.primarySeed];
    const named = Object.fromEntries(Object.entries(day).map(([id, v]) => [draw[5][id] ?? id, v]));
    return { ...path, firstRound: { ...path.firstRound, ...named },
      weeks: path.weeks.map(week => ({ week: week.week, shares: applyEdits(week.shares, draw[4], edits, ensemble.transfer.rows, week.week) })),
      runoff: { ...path.runoff, ...result } };
  });
  return { ...ensemble, paths,
    baselineShares: applyEdits(ensemble.baselineShares, [], edits, ensemble.transfer.rows),
    duels: [...duels.values()].sort((x, y) => y.count - x.count),
    winners: [...winners].map(([candidate, count]) => ({ candidate, count })).sort((x, y) => y.count - x.count) };
}
