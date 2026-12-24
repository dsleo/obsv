/** Independent response-boundary pilot. Raw prompts contain persona data: private output only. */
import { createHash } from "node:crypto";
import { chmod, mkdir, open, readFile, realpath } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { pollCandidates } from "../../src/data/chartData";
import type { SegmentPreview } from "../../pipeline/radar/pipeline";
import { sampleSegmentPersonas } from "../../pipeline/radar/relativeResponse";
import { BASELINE_MODE, evaluateRepeatedRankMovement, PERSONA_MODE } from "../../pipeline/radar/probabilisticResponse";
import { PINNED_MODEL } from "../../pipeline/radar/openaiStructured";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const privateDir = path.join(root, "data/trajectories/private-response-controls");
const arg = (name: string, fallback: string) => { const i = process.argv.indexOf(name); return i < 0 ? fallback : process.argv[i + 1] ?? ""; };
const hash = (value: string | Buffer) => createHash("sha256").update(value).digest("hex");
type Control = { id: string; kind: "independent_aa" | "positive_control"; title: string; description: string; targetChoice: string | null };
type Study = { schemaVersion: number; studyId: string; asOf: string; sampleSize: number; repetitions: number; concurrency?: number; seed: string; acceptance: string; controls: Control[] };
type Vector = Record<string, number>;
type Answer = { personaId: string; ifNoEvent: Vector; ifEvent: Vector };

export function summarizePair(a: Answer[], b: Answer[], keys: string[]) {
  const second = new Map(b.map(row => [row.personaId, row]));
  if (second.size !== b.length || a.length !== b.length || new Set(a.map(row => row.personaId)).size !== a.length) throw new Error("Unmatched persona rows");
  const distances = a.map(row => {
    const other = second.get(row.personaId);
    if (!other) throw new Error("Unmatched persona rows");
    return keys.reduce((sum, key) => sum + Math.abs(row.ifNoEvent[key] - other.ifNoEvent[key]), 0) / 2;
  });
  return { pairs: distances.length, identicalPairs: distances.filter(value => value <= 1e-8).length,
    meanTotalVariation: distances.reduce((sum, value) => sum + value, 0) / distances.length };
}

export function inspectRawResponses(raw: Answer[], normalized: Answer[], keys: string[]) {
  const byId = new Map(normalized.map(row => [row.personaId, row]));
  if (byId.size !== normalized.length || raw.length !== normalized.length) throw new Error("Unmatched raw responses");
  return raw.map(row => {
    const norm = byId.get(row.personaId);
    if (!norm) throw new Error("Unmatched raw responses");
    const stats = (arm: "ifNoEvent" | "ifEvent") => ({
      rawSum: keys.reduce((sum, key) => sum + row[arm][key], 0),
      rawNegativeCount: keys.filter(key => row[arm][key] < 0).length,
      maxNormalizationChange: Math.max(...keys.map(key => Math.abs(row[arm][key] - norm[arm][key]))),
    });
    return { personaId: row.personaId, noEvent: stats("ifNoEvent"), event: stats("ifEvent"),
      rawIdentical: keys.every(key => row.ifNoEvent[key] === row.ifEvent[key]),
      normalizedIdentical: keys.every(key => Math.abs(norm.ifNoEvent[key] - norm.ifEvent[key]) <= 1e-8) };
  });
}

async function main() {
  const studyPath = path.resolve(root, arg("--study", "data/trajectories/impact-library/response-control-study-v1.json"));
  const studyBytes = await readFile(studyPath);
  const study = JSON.parse(studyBytes.toString()) as Study;
  const concurrency = study.concurrency ?? 1;
  const keys = [...pollCandidates.map(c => c.id), "abstention"];
  if (study.schemaVersion !== 1 || !study.studyId || !study.acceptance || !/^\d{4}-\d{2}-\d{2}$/.test(study.asOf) ||
      !Number.isInteger(study.sampleSize) || study.sampleSize < 3 || !Number.isInteger(study.repetitions) || study.repetitions < 2 || !Number.isInteger(concurrency) || concurrency < 1 || concurrency > 4 || !study.seed ||
      !Array.isArray(study.controls) || !study.controls.some(c => c.kind === "independent_aa") || !study.controls.some(c => c.kind === "positive_control") ||
      new Set(study.controls.map(c => c.id)).size !== study.controls.length || study.controls.some(c => !c.id || !c.title || !c.description || !["independent_aa", "positive_control"].includes(c.kind) || (c.kind === "positive_control" && (!c.targetChoice || !keys.includes(c.targetChoice))) || (c.kind === "independent_aa" && c.targetChoice !== null))) throw new Error("Invalid control study design");
  const tasks = study.controls.flatMap(control => Array.from({ length: study.repetitions }, (_, repetition) =>
    Array.from({ length: control.kind === "independent_aa" ? 2 : 1 }, (_, copy) => ({ control, repetition, copy,
      armOrder: ((parseInt(hash(`${study.seed}|${control.id}|arm-order`).slice(0, 2), 16) + repetition) % 2 === 0 ? "control_first" : "event_first") as "control_first" | "event_first" }))).flat())
    .sort((a, b) => hash(`${study.seed}|${a.control.id}|${a.repetition}|${a.copy}`).localeCompare(hash(`${study.seed}|${b.control.id}|${b.repetition}|${b.copy}`)));
  if (process.argv.includes("--dry-run")) {
    console.log(JSON.stringify({ status: "dry_run_no_model_calls", studyId: study.studyId, studySha256: hash(studyBytes), calls: tasks.length,
      independentAAPairs: tasks.filter(t => t.control.kind === "independent_aa").length / 2,
      positiveControlCalls: tasks.filter(t => t.control.kind === "positive_control").length, sampleSize: study.sampleSize, repetitions: study.repetitions, concurrency,
      acceptance: study.acceptance, privateOutputDirectory: privateDir }, null, 2));
    return;
  }
  const name = arg("--output", "");
  if (!name || path.basename(name) !== name || !name.endsWith(".jsonl")) throw new Error("Provide a new private filename with --output NAME.jsonl");
  await mkdir(privateDir, { recursive: true, mode: 0o700 });
  if (await realpath(privateDir) !== privateDir) throw new Error("Private output directory must not be a symlink");
  await chmod(privateDir, 0o700);
  const file = await open(path.join(privateDir, name), "wx", 0o600);
  let writeQueue = Promise.resolve();
  const write = (value: unknown) => { writeQueue = writeQueue.then(async () => { await file.writeFile(JSON.stringify(value) + "\n"); await file.sync(); }); return writeQueue; };
  try {
    const indexPath = path.resolve(root, process.env.RADAR_PERSONA_INDEX || "data/radar/personas.jsonl");
    const globalIndexPath = path.resolve(root, process.env.RADAR_GLOBAL_PERSONA_INDEX || "data/radar/personas.jsonl");
    const baselinePriorIndexSha256 = hash(await readFile(indexPath));
    const globalSelectionIndexSha256 = hash(await readFile(globalIndexPath));
    const codePaths = ["scripts/trajectories/response-controls.ts", "pipeline/radar/probabilisticResponse.ts", "pipeline/radar/openaiStructured.ts", "pipeline/radar/relativeResponse.ts", "pipeline/radar/personaIndex.ts", "pipeline/radar/baseline.ts", "src/data/chartData.ts"];
    const sourceHashes = Object.fromEntries(await Promise.all(codePaths.map(async p => [p, hash(await readFile(path.join(root, p)))])));
    const sampleSeedEvent = { title: "Synthetic national baseline sample for the 2027 election", description: "A fixed seed used only to select the same distributed synthetic persona sample for every paired scenario cell.", occurredAt: study.asOf, sourceUrl: "https://example.invalid/synthetic-impact-sample" };
    const segment = { id: "global_2027_opinion_impact_batch", name: "Distributed synthetic discovery sample", mechanism: "Paired whole-index discovery sample", reason: "Fixed across all impact cells", all: [], any: [], none: [], place: { commune: "", department: "" }, resolvedPlace: null, membershipGaps: [], measurementNeeds: [], counterfactual: { intervention: "", comparator: "", outcomeToMeasure: "" }, count: 0, countIncludingNarrativeRules: 0, distinctCommunes: 0, samplePersonaIds: [], status: "filterable_discovery_sample" } as unknown as SegmentPreview;
    const fixedSample = await sampleSegmentPersonas(sampleSeedEvent, segment, study.sampleSize, "fixed-first-choice-sample");
    if (fixedSample.selected.length !== study.sampleSize) throw new Error("Sample is smaller than the prespecified size");
    if (hash(await readFile(indexPath)) !== baselinePriorIndexSha256 || hash(await readFile(globalIndexPath)) !== globalSelectionIndexSha256) throw new Error("Persona index changed during sampling");
    await write({ type: "study", study, studySha256: hash(studyBytes), sourceHashes, personaIndexSha256: baselinePriorIndexSha256,
      baselinePriorIndexSha256, globalSelectionIndexSha256, personaIndicesSamePath: indexPath === globalIndexPath,
      sampleSha256: hash(JSON.stringify(fixedSample)), requestedModel: process.env.OPENAI_MODEL || PINNED_MODEL, baselineMode: BASELINE_MODE, personaMode: PERSONA_MODE, concurrency, createdAt: new Date().toISOString(), taskOrder: tasks.map(t => ({ id: t.control.id, repetition: t.repetition, copy: t.copy, armOrder: t.armOrder })), limitations: "Synthetic convenience sample; no voter or causal interpretation. File contains private persona prompts." });
    const aa = new Map<string, Answer[]>();
    const processTask = async (task: typeof tasks[number]) => {
      const captures: Array<{ rawResponses: Answer[]; [key: string]: unknown }> = [];
      const event = { title: task.control.title, description: task.control.description, occurredAt: study.asOf, sourceUrl: "https://example.invalid/response-control" };
      const result = await evaluateRepeatedRankMovement(event, segment, { n: study.sampleSize, repetitions: 1, batch: study.sampleSize, firstRun: 0,
        sampleSeedEvent, fixedSample, matchedPaired: true, diagnosticArmOrder: task.armOrder,
        captureDiagnostic: capture => captures.push({ ...capture, promptSha256: hash(capture.system), inputSha256: hash(capture.user) }) });
      const normalized = result.rawAnswers[0] as Answer[];
      if (captures.length !== 1) throw new Error("Expected exactly one successful capture per call");
      await write({ type: "call", controlId: task.control.id, kind: task.control.kind, repetition: task.repetition, copy: task.copy, armOrder: task.armOrder, targetChoice: task.control.targetChoice, captures, normalized, normalizationDiagnostics: inspectRawResponses(captures[0].rawResponses, normalized, keys) });
      if (task.control.kind === "independent_aa") {
        const key = `${task.control.id}|${task.repetition}`;
        const prior = aa.get(key);
        if (prior) { await write({ type: "independent_aa_summary", controlId: task.control.id, repetition: task.repetition, ...summarizePair(prior, normalized, keys) }); aa.delete(key); }
        else aa.set(key, normalized);
      } else {
        const meanDelta = Object.fromEntries(keys.map(key => [key, normalized.reduce((sum, row) => sum + row.ifEvent[key] - row.ifNoEvent[key], 0) / normalized.length]));
        await write({ type: "positive_control_summary", controlId: task.control.id, repetition: task.repetition, targetChoice: task.control.targetChoice, meanDelta, meanTotalVariation: Object.values(meanDelta).reduce((sum, value) => sum + Math.abs(value), 0) / 2 });
      }
    };
    let nextTask = 0;
    let failure: unknown;
    const workers = Array.from({ length: Math.min(concurrency, tasks.length) }, async () => {
      while (nextTask < tasks.length && !failure) {
        const task = tasks[nextTask++];
        try { await processTask(task); } catch (error) { failure = error; }
      }
    });
    await Promise.all(workers);
    if (failure) throw failure;
    if (aa.size) throw new Error("Incomplete independent A/A pairs");
    if (hash(await readFile(indexPath)) !== baselinePriorIndexSha256 || hash(await readFile(globalIndexPath)) !== globalSelectionIndexSha256) throw new Error("Persona index changed during collection");
    await write({ type: "complete", completedAt: new Date().toISOString(), status: "descriptive_only_no_acceptance_decision" });
    console.log(`Completed descriptive response controls in private file ${name}`);
  } finally { await file.close(); }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main().catch(error => { console.error(error instanceof Error ? error.message : String(error)); process.exitCode = 1; });
