import { expect, test } from "vitest";
import late from "../../data/scenario-late.json";

test("later-start summaries account for every campaign", () => {
  for (const view of Object.values(late)) {
    expect(view.winners.reduce((sum, row) => sum + row.count, 0)).toBe(view.paths);
    expect(view.duels.reduce((sum, row) => sum + row.count, 0)).toBe(view.paths);
  }
});
