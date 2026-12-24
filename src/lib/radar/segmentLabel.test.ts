import { describe, expect, it } from "vitest";
import { segmentLabel } from "./segmentLabel";

describe("segmentLabel", () => {
  it("says only what the filter requires", () => {
    expect(segmentLabel({ all: ["geo.rural"], any: [], none: [] })).toBe("Commune rurale");
    expect(segmentLabel({ all: ["geo.dense", "sex.female"], any: ["age.25_34", "age.35_49"], none: [] })).toBe("Femmes · 25 à 49 ans · commune dense");
    expect(segmentLabel({ all: ["occupation.retired"], any: ["age.65_74", "age.75_plus"], none: ["household.single"] })).toBe("Retraités · 65 ans et plus · hors vivant seuls");
    expect(segmentLabel({ all: ["cluster.urban_executive"], any: [], none: [] })).toBe("Cadres · commune dense");
    expect(segmentLabel({ all: [], any: ["occupation.worker", "age.18_24"], none: [] })).toBe("Ouvriers ou 18 à 24 ans");
  });
});
