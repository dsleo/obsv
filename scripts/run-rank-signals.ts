// Pre-registered pipeline (docs/rank-signal-rules.md): 4 profiles per call, 3 runs extended to 7 if anything moved,
// raw per-profile answers saved, served model snapshots recorded.
// Usage:
//   tsx scripts/run-rank-signals.ts --placebos                 (59 neutral controls, rotated over the 4 control subgroups)
//   tsx scripts/run-rank-signals.ts --all-published            (every event with an analysis, all its qualifying subgroups)
//   tsx scripts/run-rank-signals.ts google-6926 google-4172    (selected real events)
//   tsx scripts/run-rank-signals.ts --since 2026-11-22        (real events since a date)
// Env: RADAR_PROMPT_VARIANT (v2 per the rules), LABEL. Output: data/rank-signals/<LABEL>.json and <LABEL>.raw.json,
// then `python3 scripts/analyze-point-shift.py` rebuilds the published signals from every raw file.
import { readFileSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import { radarEvents } from "../src/data/radarData";
import { loadAnalysis } from "../src/lib/radar/loadAnalysis";
import { qualifyingSegments, rankedSegments } from "../src/lib/radar/highlights";
import { evaluateRepeatedRankMovement } from "../pipeline/radar/probabilisticResponse";
import { resolvedModels } from "../pipeline/radar/openaiStructured";
import type { RadarEvent } from "../pipeline/radar/pipeline";

for (const file of [".env", ".env.local"]) try { process.loadEnvFile(file); } catch { /* optional */ }
const args = process.argv.slice(2);
const LABEL = process.env.LABEL ?? (args.includes("--placebos") ? "placebos" : "real");
const BATCH = 4, FIRST = 3, FULL = 7;
const CONTROL_SUBGROUPS = [
  { eventId: "google-81968", segmentId: "segment_2" }, // ouvriers 50-64
  { eventId: "google-84837", segmentId: "segment_1" }, // jeunes diplômés urbains
  { eventId: "google-81968", segmentId: "segment_3" }, // retraités ruraux 65-74
  { eventId: "google-81968", segmentId: "segment_4" }, // cadres urbains 35-49
];
const segmentOf = (eventId: string, segmentId: string) => qualifyingSegments(loadAnalysis(eventId)).find((g) => g.segment.id === segmentId)!.segment;
const realEvent = (id: string) => radarEvents.find((e) => e.id === id) as unknown as RadarEvent;

type Job = { eventId: string; title: string; event: RadarEvent; segment: ReturnType<typeof segmentOf>; segmentId: string; name: string; sampleSeedEvent: RadarEvent };
let jobs: Job[];
if (args.includes("--placebos")) {
  const { events } = JSON.parse(readFileSync("scripts/fixtures/control-events.json", "utf8")) as { events: { id: string; title: string; summary: string }[] };
  jobs = events.map((c, i) => {
    const sg = CONTROL_SUBGROUPS[i % CONTROL_SUBGROUPS.length];
    const segment = segmentOf(sg.eventId, sg.segmentId);
    const event = { ...c, description: c.summary, sourceUrl: "https://example.org/control" } as unknown as RadarEvent;
    return { eventId: c.id, title: c.title, event, segment, segmentId: `${sg.eventId}/${sg.segmentId}`, name: segment.name, sampleSeedEvent: realEvent(sg.eventId) };
  });
} else {
  // Real events: every filterable subgroup. Do not prefilter with qualifyingSegments:
  // its 5% direction-count gate belongs to the superseded rank-signal rule and can
  // hide smaller point shifts that v3 is specifically designed to retain.
  const ids = new Set(args.filter((a) => !a.startsWith("--")));
  const sinceIndex = args.indexOf("--since");
  const since = sinceIndex < 0 ? null : args[sinceIndex + 1];
  if (since && !/^\d{4}-\d{2}-\d{2}$/.test(since)) throw new Error("--since expects YYYY-MM-DD");
  jobs = radarEvents.filter((e) => args.includes("--all-published") || ids.has(e.id) || (since != null && e.isoDate >= since)).flatMap((e) =>
    rankedSegments(loadAnalysis(e.id)).map(({ segment }) => {
      const event = realEvent(e.id);
      return { eventId: e.id, title: e.title, event, segment, segmentId: segment.id, name: segment.name, sampleSeedEvent: event };
    }));
}
console.log(`${jobs.length} subgroup jobs`);

// Checkpoint: each finished job is appended to <LABEL>.partial.jsonl; a restart skips jobs already there.
const { appendFileSync, existsSync, unlinkSync } = await import("node:fs");
await mkdir("data/rank-signals", { recursive: true });
const partial = `data/rank-signals/${LABEL}.partial.jsonl`;
const prior = existsSync(partial) ? readFileSync(partial, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l) as { row: Record<string, unknown>; raw: Record<string, unknown> }) : [];
const doneKeys = new Set(prior.map((p) => `${p.row.eventId}|${p.row.segmentId}`));
jobs = jobs.filter((j) => !doneKeys.has(`${j.eventId}|${j.segmentId}`));
if (prior.length) console.log(`resuming: ${prior.length} done, ${jobs.length} left`);
const slim = (d: Record<string, number>) => Object.fromEntries(Object.entries(d).map(([k, v]) => [k, Math.round(v * 1000) / 1000]));
let cursor = 0, done = 0;
const rows: Record<string, unknown>[] = prior.map((p) => p.row), raw: Record<string, unknown>[] = prior.map((p) => p.raw);
// ponytail: 8 subgroups in flight (x 6 calls each); raise if the API rate limit allows.
await Promise.all(Array.from({ length: 8 }, async () => {
  while (cursor < jobs.length) {
    const job = jobs[cursor++];
    const opts = { n: 24, topK: 4, batch: BATCH, sampleSeedEvent: job.sampleSeedEvent };
    const first = await evaluateRepeatedRankMovement(job.event, job.segment as never, { ...opts, repetitions: FIRST });
    const moved = first.runs.some((run) => Object.entries(run).some(([k, v]) => k !== "abstention" && v.improved + v.worsened > 0));
    const extra = moved ? await evaluateRepeatedRankMovement(job.event, job.segment as never, { ...opts, repetitions: FULL - FIRST, firstRun: FIRST }) : null;
    const runs = [...first.runs, ...(extra?.runs ?? [])];
    const answers = [...first.rawAnswers, ...(extra?.rawAnswers ?? [])];
    const row = { eventId: job.eventId, title: job.title, segmentId: job.segmentId, name: job.name, sampleSize: first.sampledCount, extended: moved,
      runs: runs.map((run) => Object.fromEntries(Object.entries(run).map(([k, v]) => [k, { improved: v.improved, worsened: v.worsened, activeImproved: v.activeImproved, activeWorsened: v.activeWorsened, probabilityToward: v.probabilityToward, probabilityAway: v.probabilityAway }]))) };
    const rawRow = { eventId: job.eventId, segmentId: job.segmentId, baselines: Object.fromEntries(Object.entries(first.baselines).map(([id, b]) => [id, slim(b)])),
      runs: answers.map((run) => run.map((a) => ({ id: a.personaId, no: slim(a.ifNoEvent), ev: slim(a.ifEvent) }))) };
    rows.push(row); raw.push(rawRow);
    appendFileSync(partial, `${JSON.stringify({ row, raw: rawRow })}\n`);
    console.log(`[${++done}/${jobs.length}] ${job.eventId}/${job.segmentId}${moved ? " (extended to 7)" : ""}`);
  }
}));
const meta = { generatedAt: new Date().toISOString(), rules: "docs/rank-signal-rules.md", promptVariant: process.env.RADAR_PROMPT_VARIANT ?? "current", batch: BATCH, runs: `${FIRST}, extended to ${FULL}`, resolvedModels: [...resolvedModels] };
await writeFile(`data/rank-signals/${LABEL}.json`, `${JSON.stringify({ ...meta, rows })}\n`);
await writeFile(`data/rank-signals/${LABEL}.raw.json`, `${JSON.stringify({ ...meta, raw })}\n`);
unlinkSync(partial);
