// Offline step: event -> persona segments -> directional LLM contrasts -> public artifact.
// Needs OPENAI_API_KEY and the provisioned persona index (see .env.example); never runs in the browser or the build.
// Flags: --dry-run (plan only, no model calls, no writes), --max-events N (default 25), --allow-many (lift the cap),
// --force, --only id1,id2, --since YYYY-MM-DD, --events <file>, --out <dir>, --concurrency N, --reuse-segments <dir>, --method v1.
import { eventInputHash } from "../src/lib/radar/analysisInput";
import { existsSync } from "node:fs";
import { mkdir, readFile, writeFile, rename } from "node:fs/promises";
import path from "node:path";
import { analyzeRadarEvent } from "../pipeline/radar/pipeline";
import { PINNED_MODEL } from "../pipeline/radar/openaiStructured";
import {
  evaluateGlobalContrast,
  evaluateSegmentContrast,
} from "../pipeline/radar/relativeResponse";
import {
  evaluateGlobalEffect,
  evaluateSegmentEffect,
} from "../pipeline/radar/probabilisticResponse";
import {
  ANALYSIS_SCHEMA_VERSION,
  analysisArtifactSchema,
  type AnalysisArtifact,
} from "../src/lib/radar/analysisArtifact";
import { analysisContentHash } from "../src/lib/radar/analysisReview";
import {
  analysisInputHash,
  CALLS_PER_EVENT,
  checkRunCap,
  classifyEvent,
  DEFAULT_MAX_EVENTS,
  TOKENS_PER_EVENT,
  estimateRun,
  loadHashContext,
  METHOD_VERSION_V1,
  METHOD_VERSION_V2,
  snapshotEventToInput,
  type AnalysisEventInput,
} from "./lib/analysis-hash";

// default (v2): per-persona probabilities with/without the event, bigger samples, repeated runs (see docs/radar-trust.md).
const reuseIndex = process.argv.indexOf("--reuse-segments");
const methodIndex = process.argv.indexOf("--method");
const V2 = !(methodIndex >= 0 && process.argv[methodIndex + 1] === "v1"); // v2 is the default; --method v1 = the old directional method
type Contrast = Promise<{ segmentId: string; [key: string]: unknown }>;
const evalSegment = (V2
  ? evaluateSegmentEffect
  : evaluateSegmentContrast) as unknown as (
  event: unknown,
  segment: unknown,
  opts?: unknown,
) => Contrast;
const evalGlobal = (V2
  ? evaluateGlobalEffect
  : evaluateGlobalContrast) as unknown as (
  event: unknown,
  scenario: unknown,
  index: number,
  opts?: unknown,
) => Contrast;
const METHOD_VERSION = V2 ? METHOD_VERSION_V2 : METHOD_VERSION_V1;
const force = process.argv.includes("--force");
const dryRun = process.argv.includes("--dry-run");
const allowMany = process.argv.includes("--allow-many");
const maxIndex = process.argv.indexOf("--max-events");
const maxEvents = maxIndex < 0 ? DEFAULT_MAX_EVENTS : Number(process.argv[maxIndex + 1]);
if (maxIndex >= 0 && !(Number.isInteger(maxEvents) && maxEvents >= 0)) {
  console.error("--max-events expects a non-negative integer");
  process.exit(1);
}
const onlyIndex = process.argv.indexOf("--only");
const only = onlyIndex < 0 ? null : process.argv[onlyIndex + 1].split(","); // --only id1,id2
const sinceIndex = process.argv.indexOf("--since");
const since = sinceIndex < 0 ? null : process.argv[sinceIndex + 1]; // --since YYYY-MM-DD
if (since && !/^\d{4}-\d{2}-\d{2}$/.test(since)) {
  console.error("--since expects an ISO date (YYYY-MM-DD)");
  process.exit(1);
}
const outIndex = process.argv.indexOf("--out"); // --out <dir>: write elsewhere (experiments), default = the published location
const out = path.resolve(
  outIndex < 0 ? "data/generated/analyses" : process.argv[outIndex + 1],
);

for (const file of [".env", ".env.local"]) {
  try {
    process.loadEnvFile(file);
  } catch {
    /* optional: CI passes real env vars */
  }
}
const concurrencyIndex = process.argv.indexOf("--concurrency");
const concurrency = Math.max(
  1,
  Number(
    concurrencyIndex < 0
      ? (process.env.ANALYZE_CONCURRENCY ?? 3)
      : process.argv[concurrencyIndex + 1],
  ) || 3,
); // events analysed at once
const personaIndex =
  process.env.RADAR_PERSONA_INDEX || "data/radar/personas.jsonl";
const globalPersonaIndex =
  process.env.RADAR_GLOBAL_PERSONA_INDEX || personaIndex;
const geographyIndex =
  process.env.RADAR_GEOGRAPHY_INDEX || "data/radar/geography-2026.json";
const model = process.env.OPENAI_MODEL || PINNED_MODEL;

const missing = [
  !dryRun && !process.env.OPENAI_API_KEY && "OPENAI_API_KEY is not set",
  !existsSync(personaIndex) &&
    `persona index not found: ${personaIndex} (RADAR_PERSONA_INDEX)`,
  !existsSync(`${personaIndex}.manifest.json`) &&
    `persona index manifest not found: ${personaIndex}.manifest.json`,
  !existsSync(geographyIndex) &&
    `geography index not found: ${geographyIndex} (RADAR_GEOGRAPHY_INDEX)`,
].filter(Boolean);
if (missing.length) {
  console.error(
    `Cannot analyze events:\n${missing.map((item) => `- ${item}`).join("\n")}\nThe persona/geography datasets are not versioned; provision them first (see tweenverse scripts).`,
  );
  process.exit(1);
}

const eventsIndex = process.argv.indexOf("--events"); // --events <file>: another events file (e.g. scripts/fixtures/control-events.json)
async function loadEvents(): Promise<AnalysisEventInput[]> {
  try {
    const payload = JSON.parse(
      await readFile(
        eventsIndex < 0
          ? "data/generated/snapshot.json"
          : process.argv[eventsIndex + 1],
        "utf8",
      ),
    );
    return payload.events.map(snapshotEventToInput);
  } catch (error) {
    if ((error as NodeJS.ErrnoException)?.code !== "ENOENT") throw error;
    console.warn(
      "Public snapshot missing: no production analysis can be generated.",
    );
    throw error;
  }
}

// Same hash as the one stored in each artifact (inputHash). Reads sources only; no model calls.
const hashContext = await loadHashContext({
  personaIndex,
  globalPersonaIndex,
  methodVersion: METHOD_VERSION,
  model,
});

async function analyzeOne(
  { id, demo, ...event }: AnalysisEventInput,
  inputHash: string,
) {
  const file = path.join(out, `${id}.json`);
  console.log(`${id}: analyzing…`);
  const retry = async <T>(run: () => Promise<T>) => {
    try {
      return await run();
    } catch {
      return run();
    }
  }; // one retry: the model occasionally omits a persona
  // --reuse-segments <dir>: reuse the segments/scenarios of a previous run (freezes step 2 so only the response prompt differs between experiments).
  const reuse =
    reuseIndex < 0
      ? null
      : await readFile(
          path.join(path.resolve(process.argv[reuseIndex + 1]), `${id}.json`),
          "utf8",
        ).then(JSON.parse, () => null);
  const analysis = reuse
    ? ({
        event: { ...event },
        ontologyVersion: reuse.ontologyVersion,
        evidenceGrade: reuse.evidenceGrade,
        index: reuse.index,
        note: reuse.note,
        globalScenarios: reuse.globalScenarios,
        segments: reuse.segments.map((segment: Record<string, unknown>) => ({
          ...segment,
          place: { commune: "", department: "" },
          resolvedPlace: null,
          countIncludingNarrativeRules: 0,
          samplePersonaIds: [],
        })),
      } as unknown as Awaited<ReturnType<typeof analyzeRadarEvent>>)
    : await analyzeRadarEvent(event);
  const contrasts: AnalysisArtifact["contrasts"] = {};
  const keep = (contrast: {
    segmentId: string;
    responses?: unknown;
    [key: string]: unknown;
  }) => {
    const { responses: _private, ...publicPart } = contrast; // per-persona answers stay offline
    // Magnitudes (method v2 `effect`) stay out of the published folder until a backtest beats chance (docs/radar-trust.md). Experiments (--out) keep them.
    if (outIndex < 0 && !process.env.PUBLISH_MAGNITUDES) {
      delete publicPart.effect;
    }
    contrasts[contrast.segmentId] = publicPart as never;
  };
  const warn = (label: string) => (error: unknown) =>
    console.warn(
      `${id}/${label}: ${error instanceof Error ? error.message : error}`,
    );
  await Promise.all([
    // segments and global scenarios of one event are independent LLM calls
    ...analysis.segments
      .filter((segment) => segment.status === "filterable_discovery_sample")
      .map((segment) =>
        retry(() => evalSegment(analysis.event, segment)).then(
          keep,
          warn(segment.id),
        ),
      ),
    ...analysis.globalScenarios.map((scenario, index) =>
      retry(() => evalGlobal(analysis.event, scenario, index)).then(
        keep,
        warn(`global_${index + 1}`),
      ),
    ),
  ]);
  const expectedContrasts =
    analysis.segments.filter((s) => s.status === "filterable_discovery_sample")
      .length + analysis.globalScenarios.length;
  if (!expectedContrasts || Object.keys(contrasts).length < expectedContrasts)
    throw new Error(
      "Incomplete analysis: a model response failed; refusing partial publication",
    );
  const artifact = analysisArtifactSchema.parse({
    schemaVersion: ANALYSIS_SCHEMA_VERSION,
    review: { status: "automatic" },
    eventId: id,
    methodVersion: METHOD_VERSION,
    model,
    ontologyVersion: analysis.ontologyVersion,
    inputHash,
    eventInputHash: eventInputHash({
      sourceId: event.sourceId,
      title: event.title,
      summary: event.description,
      occurredAt: event.occurredAt,
      sources: [{ url: event.sourceUrl }],
    }),
    computedAt: new Date().toISOString(),
    evidenceGrade: analysis.evidenceGrade,
    ...(demo ? { demo: true } : {}),
    index: { frame: analysis.index.frame, rowCount: analysis.index.rowCount },
    segments: analysis.segments,
    globalScenarios: analysis.globalScenarios,
    contrasts,
    note: analysis.note,
  });
  artifact.review.contentHash = analysisContentHash(
    artifact as unknown as Record<string, unknown>,
  );
  await writeFile(`${file}.tmp`, `${JSON.stringify(artifact, null, 2)}\n`);
  await rename(`${file}.tmp`, file);
  console.log(`${id}: wrote ${file}`);
}

// Plan first: classify every selected event (no model calls), then apply the cap before any work starts.
const selected = (await loadEvents()).filter(
  (event) => (!only || only.includes(event.id)) && (!since || event.occurredAt >= since),
);
const plan = await Promise.all(
  selected.map(async (input) => {
    const { id, demo: _demo, ...event } = input;
    const inputHash = analysisInputHash(hashContext, event);
    const previous = await readFile(path.join(out, `${id}.json`), "utf8").then(
      JSON.parse,
      () => null,
    );
    const reason = classifyEvent(previous, inputHash);
    return { input, id, inputHash, reason, run: force || reason !== "up to date" };
  }),
);
const toRun = plan.filter((item) => item.run);
const { calls, tokens } = estimateRun(toRun.length);
const capError = checkRunCap({ planned: toRun.length, maxEvents, allowMany });

if (dryRun) {
  for (const item of plan) {
    console.log(
      `${item.id}: ${item.reason}${item.run ? " -> would analyse" : " -> skip"}`,
    );
  }
  const byReason = (reason: string) =>
    toRun.filter((item) => item.reason === reason).length;
  console.log(
    `DRY RUN: ${plan.length} selected, ${toRun.length} planned${force ? " (--force: all selected)" : ""} (no file: ${byReason("no file")}, hash changed: ${byReason("hash changed")}, up to date: ${byReason("up to date")})`,
  );
  console.log(
    `estimated calls: ${calls} (${toRun.length} x ${CALLS_PER_EVENT})  estimated tokens: ${tokens.toLocaleString("en-US")} (${toRun.length} x ${TOKENS_PER_EVENT.toLocaleString("en-US")})`,
  );
  console.log(
    capError
      ? `cap: ${maxEvents}, EXCEEDED: a real run would be refused (exit 2) unless --allow-many is passed`
      : `cap: ${maxEvents}, within limit`,
  );
  console.log("no model calls made, no files written");
  process.exit(0);
}

if (capError) {
  console.error(capError);
  process.exit(2);
}
await mkdir(out, { recursive: true });
for (const item of plan) {
  if (!item.run) console.log(`${item.id}: up to date (${item.inputHash})`);
}

// Worker pool: `concurrency` events at a time. A failed event never stops the others; the exit code reports it (for CI).
const queue = toRun.map((item) => ({ input: item.input, inputHash: item.inputHash }));
const failed: string[] = [];
await Promise.all(
  Array.from({ length: Math.min(concurrency, queue.length) }, async () => {
    for (let job = queue.shift(); job; job = queue.shift()) {
      try {
        await analyzeOne(job.input, job.inputHash);
      } catch (error) {
        failed.push(job.input.id);
        console.error(
          `${job.input.id}: FAILED ${error instanceof Error ? error.message : error}`,
        );
      }
    }
  }),
);
if (failed.length) {
  console.error(`${failed.length} event(s) failed: ${failed.join(", ")}`);
  process.exit(1);
}
