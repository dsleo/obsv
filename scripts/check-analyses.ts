// Flags: --strict exits 1 when any artifact's run-hash is stale (built from other inputs or an older model/method).
import { readdir, readFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import { analysisArtifactSchema } from "../src/lib/radar/analysisArtifact";
import { analysisContentHash } from "../src/lib/radar/analysisReview";
import { eventInputHash } from "../src/lib/radar/analysisInput";
import {
  PUBLIC_ANALYSIS_METHOD,
  PINNED_ANALYSIS_MODEL,
  SUPPORTED_ANALYSIS_MODELS,
} from "../src/lib/radar/analysisPolicy";
import {
  analysisInputHash,
  loadHashContext,
  METHOD_VERSION_V2,
  snapshotEventToInput,
} from "./lib/analysis-hash";

const strict = process.argv.includes("--strict");
for (const file of [".env", ".env.local"]) {
  try {
    process.loadEnvFile(file);
  } catch {
    /* optional: CI passes real env vars */
  }
}
const dir = "data/generated/analyses",
  files = (await readdir(dir).catch(() => [])).filter((f) => f.endsWith(".json"));
const snapshot = JSON.parse(await readFile("data/generated/snapshot.json", "utf8"));
const personaIndex =
  process.env.RADAR_PERSONA_INDEX || "data/radar/personas.jsonl";
const geographyIndex =
  process.env.RADAR_GEOGRAPHY_INDEX || "data/radar/geography-2026.json";
// Run-hash needs the same datasets the analysis run used; without them every artifact would look stale.
const runHashReady =
  existsSync(`${personaIndex}.manifest.json`) && existsSync(geographyIndex);
const hashContext = runHashReady
  ? await loadHashContext({
      personaIndex,
      globalPersonaIndex: process.env.RADAR_GLOBAL_PERSONA_INDEX || personaIndex,
      methodVersion: METHOD_VERSION_V2,
      model: process.env.OPENAI_MODEL || PINNED_ANALYSIS_MODEL,
    })
  : null;
let bad = 0,
  pending = 0,
  approved = 0,
  stale = 0,
  runStale = 0;
for (const file of files) {
  try {
    const raw = JSON.parse(await readFile(`${dir}/${file}`, "utf8")),
      a = analysisArtifactSchema.parse(raw);
    if (a.eventId !== file.replace(/\.json$/, "")) throw new Error("eventId mismatch");
    if (!SUPPORTED_ANALYSIS_MODELS.includes(a.model as (typeof SUPPORTED_ANALYSIS_MODELS)[number]) || a.methodVersion !== PUBLIC_ANALYSIS_METHOD)
      throw new Error("unsupported model/method; move legacy experiments out of production");
    const snapshotEvent = snapshot.events.find((e: { id: string }) => e.id === a.eventId);
    // run-hash: the inputHash a fresh run would store today (sources, datasets, model, method, event).
    if (!hashContext || !snapshotEvent) {
      runStale++;
    } else {
      const { id: _id, demo: _demo, ...event } = snapshotEventToInput(snapshotEvent);
      if (a.inputHash !== analysisInputHash(hashContext, event)) runStale++;
    }
    if (!["automatic", "approved"].includes(a.review.status)) {
      pending++;
      continue;
    }
    if (a.demo) throw new Error("demo analysis cannot be published");
    if (a.review.contentHash !== analysisContentHash(raw))
      throw new Error("published content integrity check failed");
    if (!snapshotEvent || a.eventInputHash !== eventInputHash(snapshotEvent)) {
      stale++;
      continue; // loader withholds stale outputs; fresh news need not wait for model inference
    }
    approved++;
  } catch (error) {
    bad++;
    console.error(`${file}: ${error instanceof Error ? error.message : error}`);
  }
}
console.log(
  `${files.length} artifacts: ${approved} publishable, ${pending} pending/withheld, ${stale} stale/withheld, ${bad} invalid, run-hash stale: ${runStale}${hashContext ? "" : " (datasets missing: run-hash not checked)"}`,
);
process.exit(bad || (strict && runStale) ? 1 : 0);
