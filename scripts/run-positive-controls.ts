// Positive controls (model unit tests): fictional scenarios with known direction and graded dose,
// on the same persona samples as two real subgroups. Output: data/rank-movement-positive-controls/results.json
// Usage: tsx scripts/run-positive-controls.ts
import { readFileSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import { radarEvents } from "../src/data/radarData";
import { loadAnalysis } from "../src/lib/radar/loadAnalysis";
import { qualifyingSegments } from "../src/lib/radar/highlights";
import { evaluateRepeatedRankMovement } from "../pipeline/radar/probabilisticResponse";
import type { RadarEvent } from "../pipeline/radar/pipeline";
import { resolvedModels } from "../pipeline/radar/openaiStructured";

for (const file of [".env", ".env.local"]) try { process.loadEnvFile(file); } catch { /* optional */ }
type Scenario = { id: string; target: string; expected: "improved" | "worsened"; dose: string; occurredAt: string; title: string; summary: string };
const { events: positives } = JSON.parse(readFileSync("scripts/fixtures/positive-control-events.json", "utf8")) as { events: Scenario[] };
// Placebos: 3 neutral events from the existing control fixtures, to measure false positives under the same settings.
const PLACEBO_IDS = ["control-football", "control-sncf", "control-telephone"];
const { events: neutral } = JSON.parse(readFileSync("scripts/fixtures/control-events.json", "utf8")) as { events: Scenario[] };
const placebos = neutral.filter((e) => PLACEBO_IDS.includes(e.id)).map((e) => ({ ...e, target: "*", expected: "none" as never, dose: "placebo" }));
const scenarios = process.env.WITH_PLACEBOS ? [...positives, ...placebos] : positives;
const BATCH = Number(process.env.BATCH ?? 4); // 4 profiles per call, per docs/rank-signal-rules.md
const LABEL = process.env.LABEL ?? `batch${BATCH}`;
// ponytail: 4 subgroups picked by hand to span the electorate; widen further if a gate result looks subgroup-specific.
const subgroups = [
  { eventId: "google-81968", segmentId: "segment_2" }, // ouvriers 50-64
  { eventId: "google-84837", segmentId: "segment_1" }, // jeunes diplômés urbains
  { eventId: "google-81968", segmentId: "segment_3" }, // retraités ruraux 65-74
  { eventId: "google-81968", segmentId: "segment_4" }, // cadres urbains 35-49
];
const RUNS = Number(process.env.RUNS ?? 7);

const jobs = subgroups.flatMap(({ eventId, segmentId }) => {
  const seedEvent = radarEvents.find((e) => e.id === eventId) as unknown as RadarEvent;
  const segment = qualifyingSegments(loadAnalysis(eventId)).find((g) => g.segment.id === segmentId)!.segment;
  return scenarios.map((s) => ({ s, seedEvent, segment, eventId }));
});
const rows = await Promise.all(jobs.map(async ({ s, seedEvent, segment, eventId }) => {
  const event = { ...s, description: s.summary, sourceUrl: "https://example.org/fictional", category: "context", importance: "notable", candidateIds: [], sources: [], editorialStatus: "draft" } as unknown as RadarEvent;
  const result = await evaluateRepeatedRankMovement(event, segment as never, { n: 24, repetitions: RUNS, topK: 4, sampleSeedEvent: seedEvent, batch: BATCH });
  console.log(`${s.id} on ${eventId}/${segment.id}: done`);
  return { scenarioId: s.id, target: s.target, expected: s.expected, dose: s.dose, subgroup: `${eventId}/${segment.id}`, subgroupName: segment.name,
    sampleSize: result.sampledCount, perRun: s.target === "*" ? [] : result.runs.map((r) => r[s.target]),
    raw: result.rawAnswers.map((run) => run.map((a) => ({ id: a.personaId, base: result.baselines[a.personaId], no: a.ifNoEvent, ev: a.ifEvent, reaction: a.text, why: a.why }))),
    otherCandidates: Object.fromEntries(Object.entries(result.runs[0]).map(([k]) => [k, result.runs.map((r) => ({ improved: r[k].improved, worsened: r[k].worsened }))])) };
}));
await mkdir("data/rank-movement-positive-controls", { recursive: true });
const outFile = `data/rank-movement-positive-controls/${LABEL}.json`;
await writeFile(outFile, `${JSON.stringify({ generatedAt: new Date().toISOString(), model: process.env.OPENAI_MODEL ?? "gpt-6-luna", runs: RUNS, batch: BATCH, promptVariant: process.env.RADAR_PROMPT_VARIANT ?? "current", resolvedModels: [...resolvedModels], rows })}\n`);
