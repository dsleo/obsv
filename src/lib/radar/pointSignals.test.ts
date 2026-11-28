import { describe, expect, it } from "vitest";
import { formatPoints, formatSignedPoints } from "./pointSignalTypes";
import { pointSignalsForEvent } from "./pointSignals";
import file from "../../../data/rank-signals/point-signals.json";

describe("point-shift signals (docs/rank-signal-rules.md v3)", () => {
  it("formats points with the French plural from 2", () => {
    expect(formatPoints(-1.47)).toBe("1,5 point");
    expect(formatPoints(1.97)).toBe("2,0 points");
    expect(formatSignedPoints(-0.82)).toBe("−0,8 pt");
    expect(formatSignedPoints(2.3)).toBe("+2,3 pts");
  });

  it("only publishes effects that meet the rule", () => {
    expect(file.signals.length).toBeGreaterThan(0);
    for (const s of file.signals) {
      expect(s.candidate).not.toBe("abstention");
      expect(Math.abs(s.points)).toBeGreaterThanOrEqual(0.5);
      expect(s.low).toBeLessThanOrEqual(s.points);
      expect(s.high).toBeGreaterThanOrEqual(s.points);
      expect(s.low > 0 || s.high < 0).toBe(true);
    }
  });

  it("returns the largest effect first", () => {
    const signals = pointSignalsForEvent("google-81968");
    expect(signals[0]).toMatchObject({ candidate: "le-pen" });
    expect(signals.every((s, i) => i === 0 || Math.abs(s.points) <= Math.abs(signals[i - 1].points))).toBe(true);
  });
});
