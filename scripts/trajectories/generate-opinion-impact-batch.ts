/**
 * Collect paired, synthetic opinion responses for the frozen impact inventory.
 * This calls the existing internal Radar response estimator; it does not turn
 * synthetic personas into a representative voter sample or causal evidence.
 */
import { createHash } from "node:crypto";
import { access, mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { pollCandidates } from "../../src/data/chartData";
import { filterSchema } from "../../src/lib/radar/ontology";
import type { SegmentPreview } from "../../pipeline/radar/pipeline";
import { sampleSegmentPersonas } from "../../pipeline/radar/relativeResponse";
import { BASELINE_MODE, evaluateRepeatedRankMovement, PERSONA_MODE } from "../../pipeline/radar/probabilisticResponse";
import { PINNED_MODEL, resolvedModels } from "../../pipeline/radar/openaiStructured";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const rosterRelativePath = "data/trajectories/impact-library/choice-universe-2027-working-v1.json";
const stimuliTemplatePath = "data/trajectories/impact-library/impact-stimuli-2027-template.json";
const outputDefault = path.join(root, "data/trajectories/impact-library/paired-opinion-batch-matched-v2.json");
const today = new Date().toISOString().slice(0, 10);
const candidateIds: string[] = pollCandidates.map(({ id }) => id);
const choices = [...candidateIds, "abstention", "other"];
const segmentConfigPath = "data/trajectories/impact-library/response-segments-age-v1.json";
const structuralEventTypes = new Set(["withdrawal", "withdrawal_with_endorsement", "disqualification"]);


function argument(name: string, fallback: string) {
  const index = process.argv.indexOf(name);
  return index < 0 ? fallback : process.argv[index + 1] ?? fallback;
}
function sourceHash(relativePath: string) {
  const bytes = sourceBytes.get(relativePath);
  if (!bytes) throw new Error(`Missing provenance input ${relativePath}`);
  return createHash("sha256").update(bytes).digest("hex");
}
const sourceBytes = new Map<string, Buffer>();

function fullVector(input: Record<string, number>, label: string) {
  const vector = Object.fromEntries(choices.map((choice) => [choice, choice === "other" ? 0 : Number(input[choice])])) as Record<string, number>;
  if (Object.values(vector).some((value) => !Number.isFinite(value) || value < 0)) {
    throw new Error(`${label} contains a missing or invalid choice share`);
  }
  const total = Object.values(vector).reduce((sum, value) => sum + value, 0);
  if (Math.abs(total - 1) > 1e-8) throw new Error(`${label} sums to ${total}, not 1`);
  return vector;
}

async function main() {
  const n = Number(argument("--n", "24"));
  const repetitions = Number(argument("--repetitions", "3"));
  const batch = Number(argument("--batch", String(n)));
  const concurrency = Number(argument("--concurrency", "4"));
  const checkpointDirInput = argument("--checkpoint-dir", "");
  const dryRun = process.argv.includes("--dry-run");
  const stimuliInput = argument("--stimuli", "");
  const globalOnly = process.argv.includes("--global-only");
  const segmentsPath = argument("--segments", segmentConfigPath);
  const segmentBytes = globalOnly ? null : await readFile(path.resolve(root, segmentsPath));
  const segmentConfig = segmentBytes ? JSON.parse(segmentBytes.toString("utf8")) : { segments: [] };
  if (!Array.isArray(segmentConfig.segments)) throw new Error("segments must be an array");
  const segmentDefinitions: Array<{ id: string; name: string; filter: ReturnType<typeof filterSchema.parse> }> = [];
  for (const row of segmentConfig.segments) {
    if (typeof row.id !== "string" || !row.id || row.id.startsWith("global_") ||
        segmentDefinitions.some((entry) => entry.id === row.id) || typeof row.name !== "string" || !row.name) {
      throw new Error("Each segment needs a unique non-global id and name");
    }
    segmentDefinitions.push({ id: row.id, name: row.name, filter: filterSchema.parse(row.filter) });
  }
  const output = path.resolve(root, argument("--output", path.relative(root, outputDefault)));
  if (![n, repetitions, batch, concurrency].every(Number.isInteger) || n < 3 || repetitions < 2 || batch < 1 || concurrency < 1 || concurrency > 32) {
    throw new Error("--n, --repetitions, --batch, and --concurrency must be integers; n >= 3, repetitions >= 2, and concurrency between 1 and 32");
  }
  for (const relativePath of [
    "scripts/trajectories/generate-opinion-impact-batch.ts",
    "pipeline/radar/probabilisticResponse.ts",
    "pipeline/radar/relativeResponse.ts",
    "pipeline/radar/personaIndex.ts",
    "pipeline/radar/baseline.ts",
    "src/lib/radar/ontology.ts",
    "pipeline/radar/openaiStructured.ts",
    "src/data/chartData.ts",
    "data/trajectories/impact-library/manifest-v1.json", rosterRelativePath,
  ]) sourceBytes.set(relativePath, await readFile(path.join(root, relativePath)));

  const manifest = JSON.parse((sourceBytes.get("data/trajectories/impact-library/manifest-v1.json")!).toString("utf8"));
  const roster = JSON.parse(sourceBytes.get(rosterRelativePath)!.toString("utf8"));
  if (JSON.stringify(roster.candidateIds) !== JSON.stringify(candidateIds)) {
    throw new Error("Working choice-universe roster differs from the internal estimator poll candidates; update and version both deliberately");
  }
  if (JSON.stringify(roster.specialChoiceIds) !== JSON.stringify(["abstention", "other"])) {
    throw new Error("Working choice-universe special choices are unsupported");
  }
  const specs = manifest.cases as Array<Record<string, unknown>>;
  if (!Array.isArray(specs) || specs.length !== 112) throw new Error("Expected the frozen 112-cell event/intensity inventory");
  const modelSpecs = specs.filter((row) => row.intensity !== "zero" && !structuralEventTypes.has(String(row.eventType)));
  const expectedModelCells = modelSpecs.length;
  const expectedRequests = expectedModelCells * (1 + segmentDefinitions.length) * repetitions * Math.ceil(n / batch);
  let stimuli: Record<string, Record<string, string>> = {};
  let stimuliVersion = "";
  if (stimuliInput) {
    const stimuliPath = path.resolve(root, stimuliInput);
    const stimuliBytes = await readFile(stimuliPath);
    sourceBytes.set("impact-stimuli-input.json", stimuliBytes);
    const input = JSON.parse(stimuliBytes.toString("utf8"));
    if (input.schemaVersion !== 2 || !Array.isArray(input.stimuli)) throw new Error("Use schemaVersion 2 matched stimuli with comparisonGroup and intensityDimension");
    if (typeof input.version !== "string" || !input.version.trim()) throw new Error("stimuli input must declare a non-empty version");
    stimuliVersion = input.version;
    stimuli = Object.fromEntries(input.stimuli.map((row: Record<string, string>) => [row.caseId, row]));
    const expectedIds = new Set(modelSpecs.map((row) => String(row.caseId)));
    if (Object.keys(stimuli).length !== expectedIds.size || Object.keys(stimuli).some((id) => !expectedIds.has(id))) {
      throw new Error(`stimuli input must contain exactly ${expectedIds.size} non-zero, non-structural case IDs`);
    }
    for (const [caseId, row] of Object.entries(stimuli)) {
      if (!row || typeof row.description !== "string" || row.description.trim().length < 100
          || !["source_event", "analyst_scenario"].includes(row.kind)
          || typeof row.reference !== "string" || row.reference.trim().length < 8
          || typeof row.rationale !== "string" || row.rationale.trim().length < 20
          || typeof row.effectiveDate !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(row.effectiveDate)) {
        throw new Error(`stimulus ${caseId} must include a concrete description, kind, reference, rationale, and effectiveDate`);
      }
      if (typeof row.comparisonGroup !== "string" || !row.comparisonGroup ||
          typeof row.intensityDimension !== "string" || !row.intensityDimension ||
          typeof row.levelDescription !== "string" || row.levelDescription.trim().length < 8) {
        throw new Error(`stimulus ${caseId} requires comparisonGroup, intensityDimension and levelDescription`);
      }
      if (/hypothetical (ordinary|high|extreme) scenario overlay|does not define generator facts|candidate_a|candidate_b|transfer to candidate/i.test(row.description)) {
        throw new Error(`stimulus ${caseId} appears to contain a generic inventory placeholder or matrix transfer rule`);
      }
    }
  }
  if (stimuliInput) {
    const groups = new Map<string, { core: string; date: string; dimension: string; levels: Set<string> }>();
    for (const spec of modelSpecs) {
      const row = stimuli[String(spec.caseId)];
      const key = row.comparisonGroup;
      const group = groups.get(key) ?? { core: row.description, date: row.effectiveDate, dimension: row.intensityDimension, levels: new Set<string>() };
      if (key !== String(spec.eventType) || group.core !== row.description || group.date !== row.effectiveDate ||
          group.dimension !== row.intensityDimension || group.levels.has(String(spec.intensity))) {
        throw new Error(`Unmatched intensity group ${key}: core, date and dimension must agree`);
      }
      group.levels.add(String(spec.intensity));
      groups.set(key, group);
    }
    for (const [key, group] of groups) if (group.levels.size !== 3) throw new Error(`Incomplete intensity group ${key}`);
  }
  if (dryRun) {
    console.log(JSON.stringify({
      status: "dry_run_no_model_calls",
      totalInventoryCells: specs.length,
      nonZeroCells: specs.filter((row) => row.intensity !== "zero").length,
      estimatorCells: expectedModelCells,
      structuralTransferOnlyCells: specs.filter((row) => structuralEventTypes.has(String(row.eventType))).length,
      expectedStructuredModelRequests: expectedRequests,
      readyToCall: Object.keys(stimuli).length === expectedModelCells,
      requiredConcreteStimuli: expectedModelCells,
      suppliedConcreteStimuli: Object.keys(stimuli).length,
      sampleSize: n, repetitions, batchSize: batch, concurrency, segmentCount: segmentDefinitions.length,
      choiceUniverseVersion: roster.choiceUniverseVersion,
      output,
    }, null, 2));
    return;
  }
  try {
    await access(output);
    throw new Error(`Output already exists: ${output}`);
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error;
  }
  if (Object.keys(stimuli).length !== expectedModelCells) {
    throw new Error(`Supply a completed stimulus file with ${expectedModelCells} concrete per-cell scenarios via --stimuli; generic type labels cannot support internal impact estimation. Start from ${stimuliTemplatePath}.`);
  }
  const sampleSeedEvent = {
    title: "Synthetic national baseline sample for the 2027 election",
    description: "A fixed seed used only to select the same distributed synthetic persona sample for every paired scenario cell.",
    occurredAt: "2026-12-14",
    sourceUrl: "https://example.invalid/synthetic-impact-sample",
  };
  const segment = {
    id: "global_2027_opinion_impact_batch", name: "Distributed synthetic discovery sample",
    mechanism: "Paired whole-index discovery sample", reason: "Fixed across all impact cells",
    all: [], any: [], none: [], place: { commune: "", department: "" }, resolvedPlace: null,
    membershipGaps: [], measurementNeeds: [], counterfactual: { intervention: "", comparator: "", outcomeToMeasure: "" },
    count: 0, countIncludingNarrativeRules: 0, distinctCommunes: 0, samplePersonaIds: [],
    status: "filterable_discovery_sample",
  } as const;
  // Hydrate each discovery sample once. Reuse it for every intensity and run.
  const fixedSamples = new Map<string, Awaited<ReturnType<typeof sampleSegmentPersonas>>>();
  const allSegments = [segment as unknown as SegmentPreview, ...segmentDefinitions.map((definition) => ({
    ...segment, id: definition.id, name: definition.name, ...definition.filter,
  }) as unknown as SegmentPreview)];
  for (const definition of allSegments) {
    fixedSamples.set(definition.id, await sampleSegmentPersonas(sampleSeedEvent, definition, n, "fixed-first-choice-sample"));
  }
  const checkpointDir = checkpointDirInput ? path.resolve(root, checkpointDirInput) : null;
  const checkpointFingerprint = createHash("sha256").update(JSON.stringify({
    sources: [...sourceBytes].map(([name, bytes]) => [name, createHash("sha256").update(bytes).digest("hex")]),
    samples: [...fixedSamples].map(([id, sample]) => [id, createHash("sha256").update(JSON.stringify(sample)).digest("hex")]),
    n, repetitions, batch, today, segmentDefinitions, baselineMode: BASELINE_MODE, personaMode: PERSONA_MODE,
    model: process.env.OPENAI_MODEL ?? PINNED_MODEL, promptVariant: process.env.RADAR_PROMPT_VARIANT ?? "current",
  })).digest("hex");
  if (checkpointDir) await mkdir(checkpointDir, { recursive: true });
  const repeated: Array<{ caseId: string; spec: Record<string, unknown>; samples: Array<Record<string, unknown>>; segmentEstimates: Array<Record<string, unknown>>; stimulus: Record<string, string> }> = [];
  const baselineByGroup = new Map<string, string>();
  let firstBaselines: Record<string, Record<string, number>> | null = null;

  type CollectedSegment = { samples: Array<Record<string, unknown>>; baselineById: Record<string, Record<string, number>>; matchedCount: number };
  const collectSegment = async (event: Parameters<typeof evaluateRepeatedRankMovement>[0], segment: SegmentPreview, group: string, level: string): Promise<CollectedSegment> => {
    const checkpointKey = `${group}/${level}`;
    const checkpointFile = checkpointDir ? path.join(checkpointDir, createHash("sha256").update(checkpointKey).digest("hex") + ".json") : null;
    if (checkpointFile) {
      let saved: { fingerprint: string; key: string; models: string[]; result: CollectedSegment } | null = null;
      try { saved = JSON.parse(await readFile(checkpointFile, "utf8")); }
      catch (error) { if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error; }
      if (saved) {
        if (saved.fingerprint !== checkpointFingerprint || saved.key !== checkpointKey) throw new Error(`Checkpoint does not match this run: ${checkpointFile}`);
        for (const model of saved.models) resolvedModels.add(model);
        const signature = JSON.stringify(Object.entries(saved.result.baselineById).sort(([a], [b]) => a.localeCompare(b))
          .map(([id, vector]) => [id, Object.entries(vector).sort(([a], [b]) => a.localeCompare(b))]));
        const previous = baselineByGroup.get(group);
        if (previous && previous !== signature) throw new Error(`Checkpoint baseline differs within ${group}`);
        baselineByGroup.set(group, signature);
        return saved.result;
      }
    }
    const result = await evaluateRepeatedRankMovement(event, segment, {
      n, repetitions, sampleSeedEvent, firstRun: 0, batch, matchedPaired: true,
      fixedSample: fixedSamples.get(segment.id),
    });
    if (!result.rawAnswers.length || !result.baselines || result.sampledCount < 3) {
      throw new Error(`Estimator returned no paired response sample for ${group}`);
    }
    const baselineById = result.baselines as Record<string, Record<string, number>>;
    const signature = JSON.stringify(Object.entries(baselineById).sort(([a], [b]) => a.localeCompare(b))
      .map(([id, vector]) => [id, Object.entries(vector).sort(([a], [b]) => a.localeCompare(b))]));
    const previous = baselineByGroup.get(group);
    if (previous && previous !== signature) throw new Error(`Persona sample or baseline changed within ${group}`);
    baselineByGroup.set(group, signature);
    const answersByPersona = new Map<string, Array<{ ifNoEvent: Record<string, number>; ifEvent: Record<string, number> }>>();
    for (const run of result.rawAnswers) {
      for (const answer of run) {
        const rows = answersByPersona.get(answer.personaId) ?? [];
        rows.push(answer);
        answersByPersona.set(answer.personaId, rows);
      }
    }
    const samples = [...answersByPersona].sort(([a], [b]) => a.localeCompare(b)).map(([personaId, rows]) => {
      if (rows.length !== repetitions) throw new Error(`Missing repeated answer for ${group}/${personaId}`);
      const repetitionSamples = rows.map((row, seed) => ({
        seed,
        controlVector: fullVector(row.ifNoEvent, `${group}/${personaId}/${seed}/control`),
        eventVector: fullVector(row.ifEvent, `${group}/${personaId}/${seed}/event`),
      }));
      const mean = (arm: "controlVector" | "eventVector") => Object.fromEntries(choices.map((choice) =>
        [choice, repetitionSamples.reduce((sum, row) => sum + row[arm][choice], 0) / repetitions]));
      return { sampleUnitId: personaId, seed: 0, weight: 1, inputBaseline: fullVector(baselineById[personaId], `input baseline/${personaId}`), repetitionSamples,
        controlVector: mean("controlVector"), eventVector: mean("eventVector") };
    });
    const collected = { samples, baselineById, matchedCount: result.matchedCount };
    if (checkpointFile) {
      const temporary = `${checkpointFile}.${process.pid}.tmp`;
      await writeFile(temporary, JSON.stringify({ fingerprint: checkpointFingerprint, key: checkpointKey, models: [...resolvedModels], result: collected }), { flag: "wx" });
      await rename(temporary, checkpointFile);
    }
    return collected;
  };

  const collectCell = async (spec: Record<string, unknown>) => {
    const caseId = String(spec.caseId);
    const intensity = String(spec.intensity);
    const stimulusInput = stimuli[caseId];
    const stimulus = `${stimulusInput.description} Intensity dimension: ${stimulusInput.intensityDimension}. Level: ${intensity} (${stimulusInput.levelDescription}).`;
    const event = {
      title: `${String(spec.eventType)} — hypothetical event`, description: stimulus,
      occurredAt: stimulusInput.effectiveDate,
      sourceUrl: stimulusInput.kind === "source_event" ? stimulusInput.reference : "https://example.invalid/analyst-scenario",
    };
    const global = await collectSegment(event, segment as unknown as SegmentPreview, `${spec.eventType}/global`, intensity);
    firstBaselines ??= global.baselineById;
    const segmentEstimates: Array<Record<string, unknown>> = [];
    for (const definition of segmentDefinitions) {
      const scoped = { ...segment, id: definition.id, name: definition.name,
        ...definition.filter } as unknown as SegmentPreview;
      const result = await collectSegment(event, scoped, `${spec.eventType}/${definition.id}`, intensity);
      segmentEstimates.push({ segmentId: definition.id, name: definition.name, filter: definition.filter,
        matchedCount: result.matchedCount, samples: result.samples });
    }
    repeated.push({ caseId, spec, samples: global.samples, segmentEstimates, stimulus: stimulusInput });
    const completed = ++completedCells;
    console.log(`Collected ${caseId} (${completed}/${work.length} modeled cells)`);
  };
  const work = modelSpecs;
  let nextCell = 0;
  let completedCells = 0;
  await Promise.all(Array.from({ length: Math.min(concurrency, work.length) }, async () => {
    while (true) {
      const index = nextCell++;
      const spec = work[index];
      if (!spec) return;
      await collectCell(spec);
    }
  }));
  if (!firstBaselines) throw new Error("No non-zero cells found in the impact inventory");

  const controlSamples = Object.entries(firstBaselines).sort(([a], [b]) => a.localeCompare(b)).map(([personaId, base]) => {
    const vector = fullVector(base as Record<string, number>, `baseline/${personaId}`);
    return { sampleUnitId: personaId, seed: 0, weight: 1, controlVector: vector, eventVector: vector };
  });
  const cells = specs.map((spec) => {
    const caseId = String(spec.caseId);
    if (structuralEventTypes.has(String(spec.eventType))) return {
      caseId, responseStatus: "not_applicable",
      reason: "Structural roster change is handled by the separate withdrawal/disqualification transfer matrix; no persuasive response is estimated.",
      samples: [],
    };
    const found = repeated.find((row) => row.caseId === caseId);
    return found ? {
      caseId, samples: found.samples, segmentEstimates: found.segmentEstimates,
      comparisonGroup: found.stimulus.comparisonGroup,
      intensityDimension: found.stimulus.intensityDimension,
      matchedStimulusCore: found.stimulus.description,
      stimulus: found.stimulus.description + ` Intensity dimension: ${found.stimulus.intensityDimension}. Level: ${String(spec.intensity)} (${found.stimulus.levelDescription}).`,
      stimulusSourceKind: found.stimulus.kind,
      stimulusSourceReference: found.stimulus.reference,
      stimulusRationale: found.stimulus.rationale,
      stimulusEffectiveDate: found.stimulus.effectiveDate,
    } : { caseId, samples: controlSamples };
  });
  const aaChecks = controlSamples.slice(0, Math.min(5, controlSamples.length)).map((row, index) => ({
    caseId: `zero-control-aa-${index + 1}`, sampleUnitId: row.sampleUnitId,
    armA: row.controlVector, armB: row.eventVector,
  }));
  const rosterVersion = String(roster.choiceUniverseVersion);
  const models = [...resolvedModels];
  if (!models.length) throw new Error("No model version was captured by the internal estimator");
  const implementationSourceHashes = Object.fromEntries([
    "scripts/trajectories/generate-opinion-impact-batch.ts",
    "pipeline/radar/probabilisticResponse.ts",
    "pipeline/radar/relativeResponse.ts",
    "pipeline/radar/personaIndex.ts",
    "pipeline/radar/baseline.ts",
    "src/lib/radar/ontology.ts",
    "pipeline/radar/openaiStructured.ts",
    "src/data/chartData.ts",
  ].map((file) => [file, sourceHash(file)]));
  const inputCodeVersion = createHash("sha256")
    .update(JSON.stringify(implementationSourceHashes)).digest("hex");
  const batchRecord = {
    schemaVersion: 1,
    metadata: {
      modelVersion: models.join(","), promptVersion: `radar-probabilistic-matched-v2:${sourceHash("pipeline/radar/probabilisticResponse.ts")}`,
      inputCodeVersion,
      implementationSourceHashes,
      choiceUniverseVersion: rosterVersion, choiceIds: choices, shareBasis: "registered_voters",
      samplingUnitDefinition: `One synthetic persona averaged over ${repetitions} paired estimator repetition(s); convenience discovery sample, not probability weighted.`,
      seeds: Array.from({ length: repetitions }, (_, index) => index),
      weightingRule: "equal synthetic-persona weights; not nationally representative",
      dataCutoff: today,
      rosterStatus: "working poll roster; not the official 2027 ballot",
      otherChoiceTreatment: "unmodeled_other_fixed_zero; runtime scales candidate/abstention deltas by 1 - current other share and assumes other voters are unaffected",
      baselineTreatment: "internal synthetic-persona propensity model anchored to available poll inputs; not a measured registered-voter baseline",
      stimulusConstructionPolicy: "fixed event core and date within each group; the declared intensity dimension varies by level",
      stimuliVersion,
      stimuliSha256: sourceHash("impact-stimuli-input.json"),
      estimatorConfiguration: {
        baselineMode: BASELINE_MODE,
        personaMode: PERSONA_MODE,
        promptVariant: process.env.RADAR_PROMPT_VARIANT ?? "current",
        sampleSize: n,
        repetitions,
        batchSize: batch,
        concurrency,
        matchedPairedResponse: true,
        repetitionStorage: "per_persona_per_run",
        segmentDefinitions: segmentDefinitions,
        segmentConfigSha256: segmentBytes ? createHash("sha256").update(segmentBytes).digest("hex") : null,
      },
      choiceUniverseSourceSha256: sourceHash(rosterRelativePath),
      pinnedModel: PINNED_MODEL,
      sampleSeed: sampleSeedEvent,
    },
    aaChecks, cases: cells,
  };
  await writeFile(output, `${JSON.stringify(batchRecord, null, 2)}\n`, { encoding: "utf8", flag: "wx" });
  console.log(`Wrote paired synthetic impact batch: ${output}`);
}

main().catch((error: unknown) => { console.error(error); process.exitCode = 1; });
