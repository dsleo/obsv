import { describe, expect, it } from "vitest";
import draws2017 from "../../data/scenario-draws-2017.json";
import draws2022 from "../../data/scenario-draws-2022.json";
import draws2027 from "../../data/scenario-draws-2027.json";
import { loadEnsemble, years, type Ensemble, type Year } from "./ensemble-data";
import { noEdits, recompute, type Draws } from "./recompute";

const draws = { 2017: draws2017, 2022: draws2022, 2027: draws2027 } as unknown as Record<(typeof years)[number], Draws>;
const ensembles = Object.fromEntries(await Promise.all(years.map(async year => [year, await loadEnsemble(year)]))) as Record<Year, Ensemble>;
const counts = (rows: { count: number }[], key: (row: never) => string) => Object.fromEntries(rows.map(row => [key(row as never), row.count]));

describe("recompute", () => {
  it.each(years)("reproduces the %i simulation when nothing is edited", year => {
    const base = ensembles[year];
    const again = recompute(base, draws[year], noEdits);
    expect(counts(again.winners, (w: { candidate: string }) => w.candidate)).toEqual(counts(base.winners, (w: { candidate: string }) => w.candidate));
    expect(counts(again.duels, (d: { key: string }) => d.key)).toEqual(counts(base.duels, (d: { key: string }) => d.key));
  });

  it("removes a candidate pulled out and keeps every share accounted for", () => {
    const base = ensembles[2027];
    const after = recompute(base, draws[2027], { rows: { philippe: { lisnard: 100 } }, out: ["philippe"] });
    expect(after.winners.some(w => w.candidate === "philippe")).toBe(false);
    expect(after.duels.reduce((sum, d) => sum + d.count, 0)).toBe(base.provenance.paths);
    const sum = (shares: Record<string, number>) => Object.values(shares).reduce((a, b) => a + b, 0);
    const [before, moved] = [base.paths[0], after.paths[0]];
    expect(moved.weeks[0].shares.philippe).toBe(0);
    expect(sum(moved.weeks[0].shares)).toBeCloseTo(sum(before.weeks[0].shares), 6);
    // The starting point the page shows has moved the same voters.
    expect(after.baselineShares.philippe).toBe(0);
    expect(sum(after.baselineShares)).toBeCloseTo(sum(base.baselineShares), 6);
  });
});
