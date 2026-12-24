import { describe, expect, it } from "vitest";
import { pollCandidates } from "../../src/data/chartData";
import { applySimplexTransfer } from "../../pipeline/radar/probabilisticResponse";

describe("bounded synthetic transfers", () => {
  it("conserves a variety of valid starting distributions without changing other or the input", () => {
    let seed = 0x13572468;
    const next = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 0x100000000; };
    const represented = [...pollCandidates.map((x) => x.id), "abstention"];
    const keys = [...represented, "other"];
    for (let i = 0; i < 1000; i += 1) {
      const raw = keys.map(() => next());
      const total = raw.reduce((a, b) => a + b, 0);
      const current = Object.fromEntries(keys.map((key, j) => [key, raw[j] / total]));
      const copy = { ...current };
      const sourceChoice = represented[Math.floor(next() * represented.length)];
      const destinationChoice = represented[Math.floor(next() * represented.length)];
      const result = applySimplexTransfer(current, { sourceChoice, destinationChoice, transferFraction: next() });
      expect(current).toEqual(copy);
      expect(result.other).toBe(current.other);
      expect(Object.values(result).every((n) => Number.isFinite(n) && n >= 0)).toBe(true);
      expect(Object.values(result).reduce((a, b) => a + b, 0)).toBeCloseTo(1, 12);
    }
  });
});
