import { describe, expect, it } from "vitest";
import { inspectRawResponses, summarizePair } from "./response-controls";

describe("response control diagnostics", () => {
  it("compares independent no-event arms by persona rather than row order", () => {
    const a = [{ personaId: "a", ifNoEvent: { x: 0.6, y: 0.4 }, ifEvent: { x: 0.6, y: 0.4 } }, { personaId: "b", ifNoEvent: { x: 0.2, y: 0.8 }, ifEvent: { x: 0.2, y: 0.8 } }];
    const b = [{ ...a[1] }, { ...a[0], ifNoEvent: { x: 0.5, y: 0.5 } }];
    const summary = summarizePair(a, b, ["x", "y"]);
    expect(summary).toMatchObject({ pairs: 2, identicalPairs: 1 });
    expect(summary.meanTotalVariation).toBeCloseTo(0.05);
    expect(() => summarizePair(a, [b[0]], ["x", "y"])).toThrow("Unmatched");
  });
  it("reveals proportional raw vectors that normalization makes identical", () => {
    const raw = [{ personaId: "a", ifNoEvent: { x: 0.4, y: 0.4 }, ifEvent: { x: 0.5, y: 0.5 } }];
    const normalized = [{ personaId: "a", ifNoEvent: { x: 0.5, y: 0.5 }, ifEvent: { x: 0.5, y: 0.5 } }];
    const [diagnostic] = inspectRawResponses(raw, normalized, ["x", "y"]);
    expect(diagnostic.rawIdentical).toBe(false);
    expect(diagnostic.normalizedIdentical).toBe(true);
    expect(diagnostic.noEvent.rawSum).toBe(0.8);
    expect(diagnostic.noEvent.maxNormalizationChange).toBeCloseTo(0.1);
  });
});
