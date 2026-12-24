import { describe, expect, it } from "vitest";
import { loadEnsemble, years, type Ensemble, type Year, strongestEvents, eventWording, isJudicial, duelKey, groupEvents, groupFor } from "./ensemble-data";

const ensembles = Object.fromEntries(await Promise.all(years.map(async year => [year, await loadEnsemble(year)]))) as Record<Year, Ensemble>;
const ensemble = ensembles[2027];

describe("groupEvents", () => {
  it("merges identical same-week events and keeps distinct actors apart", () => {
    const ev = (week: number, type: string, actors: string[] = []) => ({ week, type, actors, targets: [] });
    const rows = groupEvents([ev(13, "context:justice"), ev(13, "context:institutional"), ev(13, "context:justice"), ev(14, "context:justice"), ev(14, "statement", ["le-pen"]), ev(14, "statement", ["melenchon"])]);
    expect(rows.map(r => [r.week, r.type, r.count])).toEqual([[13, "context:justice", 2], [13, "context:institutional", 1], [14, "context:justice", 1], [14, "statement", 1], [14, "statement", 1]]);
  });
  it("conserves the event total on every example path", () => {
    for (const path of ensemble.paths) expect(groupEvents(path.events).reduce((n, r) => n + r.count, 0)).toBe(path.events.length);
  });
});

describe("two-round ensemble artifact", () => {
  it("reconciles all duel, conditional winner, overall winner, and path-family counts", () => {
    const total = ensemble.provenance.paths;
    expect(total).toBe(2000);
    expect(ensemble.duels.reduce((sum, duel) => sum + duel.count, 0)).toBe(total);
    expect(ensemble.winners.reduce((sum, winner) => sum + winner.count, 0)).toBe(total);
    expect(ensemble.pathGroups.reduce((sum, group) => sum + group.count, 0)).toBe(total);
    for (const duel of ensemble.duels) {
      expect(duel.candidates).toHaveLength(2);
      expect(Object.values(duel.wins).reduce((a, b) => a + b, 0)).toBe(duel.count);
      for (const candidate of duel.candidates) {
        expect(ensemble.pathGroups.filter(group => group.duel === duel.key && group.winner === candidate).reduce((sum, group) => sum + group.count, 0)).toBe(duel.wins[candidate]);
      }
    }
    for (const winner of ensemble.winners) {
      expect(ensemble.duels.reduce((sum, duel) => sum + (duel.wins[winner.candidate] ?? 0), 0)).toBe(winner.count);
    }
  });
  it("provides a valid, selectable example of every path family", () => {
    expect(new Set(ensemble.paths.map(path => path.seed)).size).toBe(ensemble.paths.length);
    expect(ensemble.validation?.paths).toBe(1000);
    for (const group of ensemble.pathGroups) {
      const example = ensemble.paths.find(path => path.seed === group.exampleSeed);
      expect(example).toBeDefined();
      expect(groupFor(example!)).toBe(group.key);
      expect(duelKey(example!.runoff.finalists)).toBe(group.duel);
      expect(example!.runoff.finalists).toContain(example!.runoff.winner);
      expect(Object.values(example!.runoff.shares).reduce((a,b) => a+b, 0)).toBeCloseTo(1);
    }
  });
});

describe("the same experiment for past elections", () => {
  it.each(years)("reconciles %i and names every candidate it shows", (year) => {
    const run = ensembles[year];
    expect(run.provenance.paths).toBe(2000);
    expect(run.duels.reduce((sum, duel) => sum + duel.count, 0)).toBe(2000);
    expect(run.winners.reduce((sum, winner) => sum + winner.count, 0)).toBe(2000);
    if (year === 2027) return;
    const known = Object.keys(run.names!);
    for (const winner of run.winners) expect(known).toContain(winner.candidate);
    for (const id of run.observed!.finalists) expect(known).toContain(id);
  });
});

describe("strongestEvents", () => {
  it("ranks events by what they did to the two finalists only", () => {
    const base = ensembles[2027].paths[0];
    const ev = (type: string, effect?: Record<string, number>) => ({ week: 0, type, actors: [], targets: [], effect });
    const path = { ...base, events: [ev("statement", { lisnard: -0.008 }), ev("debate", { a: 0.001, b: -0.002 }), ev("proposal", { a: 0.004 }), ev("visit", { a: 0.0009, b: -0.0009 }), ev("withdrawal")] };
    expect(strongestEvents(path, ["a", "b"]).map(r => r.event.type)).toEqual(["proposal", "debate"]);
  });
});

describe("eventWording", () => {
  it("quotes a sentence naming the candidate for every simulated event but withdrawals and replacements", () => {
    for (const year of years) {
      const ensemble = ensembles[year];
      for (const event of ensemble.paths.flatMap(path => path.events)) {
        const sentences = eventWording(ensemble, event);
        expect(sentences.length).toBe(["withdrawal", "ticket_replacement"].includes(event.type) || event.intensity === "zero" ? 0 : event.type === "debate" ? 2 : 1);
        expect(sentences.join()).not.toContain("{name}");
      }
    }
  });
  it("never names anyone in a simulated court case", () => {
    for (const year of years) {
      const events = ensembles[year].paths.flatMap(path => path.events).filter(isJudicial);
      expect(events.length).toBeGreaterThan(0);
      for (const event of events) {
        expect([...event.actors, ...event.targets]).toEqual([]);
        expect(event.effect).toBeUndefined();
      }
    }
    const say = (type: string, intensity: string) => eventWording(ensemble, { type, actors: [], intensity })[0];
    expect(say("charge_issued", "ordinary")).toContain("Une mise en examen d’un candidat");
    expect(say("charge_issued", "high")).toMatch(/^Un candidat est mis en examen.* le candidat maintient/);
  });
});
