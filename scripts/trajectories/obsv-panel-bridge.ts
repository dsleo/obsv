/** Persistent JSONL bridge from the Python path runner to state-conditioned OBSV. */
import { createInterface } from "node:readline";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

// Fingerprint the execution sources and lockfile, including uncommitted changes.
function codeFingerprint() {
  const files: string[] = [];
  function collect(path: string) {
    if (statSync(path).isDirectory()) {
      for (const name of readdirSync(path).sort()) collect(join(path, name));
    } else files.push(path);
  }
  for (const path of ["pipeline/radar", "src/lib/radar", "src/data/chartData.ts", "scripts/trajectories/obsv-panel-bridge.ts", "package-lock.json", "tsconfig.json"]) collect(path);
  const entries = files.sort().map((path) => ({ path, sha256: createHash("sha256").update(readFileSync(path)).digest("hex") }));
  return { codeVersion: createHash("sha256").update(JSON.stringify(entries)).digest("hex"), codeFiles: entries };
}
const code = codeFingerprint();
import { evaluateCurrentStateEvent, evaluateDiagnosticSimplexEvent, statefulPromptSha256, type CurrentStateMap } from "../../pipeline/radar/probabilisticResponse";
import type { RadarEvent } from "../../pipeline/radar/pipeline";

type Request = {
  event: Pick<RadarEvent, "title" | "description" | "occurredAt"> & { inactiveChoices?: string[] };
  currentStates: CurrentStateMap;
  seed: string;
  personaIndex: string;
  batch?: number;
  concurrency?: number;
};

// Persona-index cache notices must not corrupt the JSONL response channel.
console.log = (...values: unknown[]) => console.error(...values);

if (process.argv.includes("--describe-code")) {
  process.stdout.write(JSON.stringify({ ...code, promptSha256: statefulPromptSha256 }) + "\n");
  process.exit(0);
}

const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
for await (const line of input) {
  if (!line.trim()) continue;
  try {
    const request = JSON.parse(line) as Request;
    const simplex = process.argv.includes("--diagnostic-simplex");
    if (simplex && (process.argv.includes("--diagnostic-matched") || process.argv.includes("--diagnostic-event-first"))) throw new Error("Conflicting diagnostic modes");
    const options = { seed: request.seed, personaIndex: request.personaIndex, batch: request.batch ?? 4, concurrency: request.concurrency ?? 4 };
    const result = simplex
      ? await evaluateDiagnosticSimplexEvent(request.event, request.currentStates, { ...options, inactiveChoices: request.event.inactiveChoices })
      : await evaluateCurrentStateEvent(request.event, request.currentStates, {
          ...options,
          // Explicit process-level opt-in for a diagnostic comparison only.
          diagnosticMatchedPrompt: process.argv.includes("--diagnostic-matched"),
          diagnosticArmOrder: process.argv.includes("--diagnostic-event-first") ? "event_first" : "control_first",
        });
    process.stdout.write(`${JSON.stringify({ ok: true, result, ...code })}\n`);
  } catch (error) {
    process.stdout.write(`${JSON.stringify({ ok: false, error: error instanceof Error ? error.message : String(error) })}\n`);
  }
}
