// Shared by scripts/analyze-events.ts and scripts/check-analyses.ts.
// The hash must stay byte-identical to the one stored in existing artifacts: changing the
// key order or contents below makes every stored analysis look stale.
import { createHash } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";
import { pollTarget } from "../../pipeline/radar/baseline";

export const METHOD_VERSION_V2 = "radar-probabilistic-v2";
export const METHOD_VERSION_V1 = "radar-directional-v1";

// Measured on the last full analysis run (per event).
export const CALLS_PER_EVENT = 77;
export const TOKENS_PER_EVENT = 330_000;
export const DEFAULT_MAX_EVENTS = 25;

export type AnalysisEventInput = {
  id: string;
  title: string;
  description: string;
  sourceId?: string;
  occurredAt: string;
  sourceUrl: string;
  demo: boolean;
};

export function snapshotEventToInput(e: {
  id: string;
  title: string;
  summary: string;
  sourceId?: string;
  occurredAt: string;
  sources: { url: string }[];
}): AnalysisEventInput {
  return {
    id: e.id,
    title: e.title,
    description: e.summary,
    sourceId: e.sourceId,
    occurredAt: e.occurredAt.slice(0, 10),
    sourceUrl: e.sources[0].url,
    demo: false,
  };
}

export type HashContext = {
  indexManifest: string;
  globalIndexManifest: string;
  geographyVersion: string;
  sources: { file: string; content: string }[];
  methodVersion: string;
  model: string;
  settings: { baseline: string; persona: string };
};

// Reads the prompt-bearing sources (pipeline/radar, src/lib/radar) and the dataset manifests.
// Paths are relative to the repo root, as in the scripts.
export async function loadHashContext({
  personaIndex,
  globalPersonaIndex,
  methodVersion,
  model,
}: {
  personaIndex: string;
  globalPersonaIndex: string;
  methodVersion: string;
  model: string;
}): Promise<HashContext> {
  const sourceFiles = (
    await Promise.all(
      ["pipeline/radar", "src/lib/radar"].map(async (dir) =>
        (await readdir(dir))
          .filter((name) => name.endsWith(".ts") && !name.endsWith(".test.ts"))
          .sort()
          .map((name) => `${dir}/${name}`),
      ),
    )
  ).flat();
  const sources = await Promise.all(
    sourceFiles.map(async (file) => ({
      file,
      content: await readFile(file, "utf8"),
    })),
  );
  return {
    indexManifest: await readFile(`${personaIndex}.manifest.json`, "utf8"),
    globalIndexManifest: await readFile(
      `${globalPersonaIndex}.manifest.json`,
      "utf8",
    ),
    geographyVersion: await readFile("data/radar-geography.lock.json", "utf8"),
    sources,
    methodVersion,
    model,
    settings: {
      baseline: process.env.ANALYZE_BASELINE ?? "poll",
      persona: process.env.ANALYZE_PERSONA ?? "roleplay",
    },
  };
}

// `event` must be the event without id/demo, with keys in the order of snapshotEventToInput.
export function analysisInputHash(
  ctx: HashContext,
  event: Omit<AnalysisEventInput, "id" | "demo">,
): string {
  return createHash("sha256")
    .update(
      JSON.stringify({
        event,
        indexManifest: ctx.indexManifest,
        globalIndexManifest: ctx.globalIndexManifest,
        geographyVersion: ctx.geographyVersion,
        pollBaseline: pollTarget(event.occurredAt),
        METHOD_VERSION: ctx.methodVersion,
        model: ctx.model,
        sources: ctx.sources,
        settings: ctx.settings,
      }),
    )
    .digest("hex")
    .slice(0, 16);
}

export type PlanReason = "up to date" | "no file" | "hash changed";

// previous = parsed stored analysis, or null when the file is missing or unreadable.
export function classifyEvent(
  previous: { inputHash?: unknown } | null,
  inputHash: string,
): PlanReason {
  if (!previous) return "no file";
  return previous.inputHash === inputHash ? "up to date" : "hash changed";
}

export function estimateRun(planned: number) {
  return {
    calls: planned * CALLS_PER_EVENT,
    tokens: planned * TOKENS_PER_EVENT,
  };
}

// Returns an error message when the run must be refused, otherwise null.
export function checkRunCap({
  planned,
  maxEvents,
  allowMany,
}: {
  planned: number;
  maxEvents: number;
  allowMany: boolean;
}): string | null {
  if (allowMany || planned <= maxEvents) return null;
  return `Refusing to analyse ${planned} events (cap --max-events ${maxEvents}). Re-run with --allow-many to proceed, or narrow the selection with --only/--since.`;
}
