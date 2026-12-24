import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

// ponytail: guards one legal risk (synthetic series presented as real polls by real institutes).
// Expand the list if counsel names other terms; see docs/legal-review.md.
const REAL_POLLSTERS = /\b(Ifop|Elabe|Odoxa|OpinionWay|Harris Interactive|Toluna|Ipsos|Kantar|BVA|Verian|YouGov)\b/;

// The method page credits the real March 2022 second-choice table: a citation, not a synthetic series.
// Only this exact credit, on this page only.
const CITED = { file: "src/app/scenarios/methode/page.tsx", text: "Ipsos/Cevipof" };

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const file = path.join(dir, name);
    if (statSync(file).isDirectory()) return sourceFiles(file);
    return /\.(tsx?|css)$/.test(name) ? [file] : [];
  });
}

describe("visible wording", () => {
  it("never attributes synthetic series to a real polling institute", () => {
    const offenders = sourceFiles(path.join(process.cwd(), "src"))
      .filter((file) => {
        const text = readFileSync(file, "utf8");
        const checked = path.relative(process.cwd(), file) === CITED.file ? text.replaceAll(CITED.text, "") : text;
        return !file.endsWith("wording.test.ts") && REAL_POLLSTERS.test(checked);
      })
      .map((file) => path.relative(process.cwd(), file));
    expect(offenders).toEqual([]);
  });
});
