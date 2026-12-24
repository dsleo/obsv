import { describe, expect, it } from "vitest";
import {
  CALLS_PER_EVENT,
  checkRunCap,
  classifyEvent,
  estimateRun,
  TOKENS_PER_EVENT,
} from "./analysis-hash";

describe("analysis dry-run classification", () => {
  it("classifies missing, stale and current analyses", () => {
    expect(classifyEvent(null, "abc")).toBe("no file");
    expect(classifyEvent({ inputHash: "old" }, "abc")).toBe("hash changed");
    expect(classifyEvent({}, "abc")).toBe("hash changed");
    expect(classifyEvent({ inputHash: "abc" }, "abc")).toBe("up to date");
  });

  it("estimates calls and tokens from the measured per-event cost", () => {
    expect(estimateRun(15)).toEqual({
      calls: 15 * CALLS_PER_EVENT,
      tokens: 15 * TOKENS_PER_EVENT,
    });
    expect(CALLS_PER_EVENT).toBe(77);
    expect(TOKENS_PER_EVENT).toBe(330_000);
  });
});

describe("analysis run cap", () => {
  it("refuses more than the cap unless allowMany is set", () => {
    expect(checkRunCap({ planned: 25, maxEvents: 25, allowMany: false })).toBeNull();
    expect(checkRunCap({ planned: 26, maxEvents: 25, allowMany: false })).toMatch(
      /Refusing to analyse 26 events/,
    );
    expect(checkRunCap({ planned: 26, maxEvents: 25, allowMany: true })).toBeNull();
    expect(checkRunCap({ planned: 0, maxEvents: 0, allowMany: false })).toBeNull();
  });
});
