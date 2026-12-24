/** Build a reproducible convenience-weighted synthetic panel calibrated to a frozen 2027 baseline. */
import { createReadStream } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import path from "node:path";
import { createPanelBaselineInputs } from "../../pipeline/radar/probabilisticResponse";

const arg = (name: string, fallback?: string) => {
  const index = process.argv.indexOf(name);
  return index < 0 ? fallback : process.argv[index + 1];
};
async function fileHash(file: string) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(file)) hash.update(chunk as Buffer);
  return hash.digest("hex");
}

function calibrate(rows: Record<string, number>[], target: Record<string, number>, weights: number[], tolerance = 1e-10) {
  const keys = Object.keys(target);
  const values = rows.map((row) => Object.fromEntries(keys.map((key) => [key, target[key] === 0 ? 0 : row[key]])));
  for (let iteration = 0; iteration < 10_000; iteration += 1) {
    for (const row of values) {
      const total = keys.reduce((sum, key) => sum + row[key], 0);
      if (!(total > 0)) throw new Error("a persona has no support on positive baseline choices");
      for (const key of keys) row[key] /= total;
    }
    const means = Object.fromEntries(keys.map((key) => [key,
      values.reduce((sum, row, index) => sum + weights[index] * row[key], 0)]));
    const error = Math.max(...keys.map((key) => Math.abs(means[key] - target[key])));
    if (error <= tolerance) return { rows: values, iterations: iteration + 1, maxAbsoluteResidual: error };
    for (const key of keys) {
      if (target[key] > 0 && means[key] === 0) throw new Error(`synthetic personas provide no baseline support for ${key}`);
      const factor = target[key] > 0 ? target[key] / means[key] : 0;
      for (const row of values) row[key] *= factor;
    }
  }
  throw new Error("synthetic panel calibration did not converge; inspect target and persona support");
}

async function main() {
  const root = process.cwd();
  const baselinePath = path.resolve(arg("--baseline", "data/trajectories/impact-library/registered-baseline-2027-v1.json")!);
  const personaIndex = path.resolve(arg("--persona-index", "data/radar/complete-communes-calibrated-v5.jsonl")!);
  const populationWeightArtifact = arg("--population-weights", "data/radar/2022-adult-population-weights.jsonl");
  const output = path.resolve(arg("--output") ?? "");
  const size = Number(arg("--size", "2000"));
  const seed = arg("--seed", "campaign-panel-v1")!;
  if (!output || output === root || !Number.isInteger(size) || size < 1) {
    throw new Error("provide --output and a positive integer --size");
  }
  const baselineBytes = await readFile(baselinePath);
  const baseline = JSON.parse(baselineBytes.toString("utf8"));
  if (baseline.schemaVersion !== 2 || baseline.shareBasis !== "registered_voters") throw new Error("baseline must be a version 2 registered-voter artifact");
  const choices = Object.keys(baseline.shares) as string[];
  const other = Number(baseline.shares.other ?? 0);
  const representedMass = 1 - other;
  if (!(representedMass > 0) || !choices.includes("other") || !choices.includes("abstention")) throw new Error("baseline must include other, abstention and positive represented-choice mass");
  const modelKeys = choices.filter((key) => key !== "other");
  const target = Object.fromEntries(modelKeys.map((key) => [key, Number(baseline.shares[key]) / representedMass]));
  const prepared = await createPanelBaselineInputs({ personaIndex, asOf: baseline.metadata.asOf, size, seed,
    ...(populationWeightArtifact ? { populationWeightArtifact: path.resolve(populationWeightArtifact) } : {}) });
  const rawRows = prepared.personaIds.map((id) => prepared.baselines[id]);
  if (rawRows.some((row) => Object.keys(row).sort().join("|") !== [...modelKeys].sort().join("|"))) {
    throw new Error("persona model roster differs from the frozen baseline choice universe");
  }
  const weights = prepared.personaIds.map((id) => prepared.weights[id]);
  const calibrated = calibrate(rawRows, target, weights);
  const weighting = { ...prepared.weighting };
  if (typeof weighting.sourceArtifact === "string") {
    weighting.sourceArtifact = path.relative(root, weighting.sourceArtifact);
  }
  const states = Object.fromEntries(prepared.personaIds.map((id, index) => [id, Object.fromEntries([
    ...modelKeys.map((key) => [key, calibrated.rows[index][key] * representedMass]),
    ["other", other],
  ])]));
  const artifact = {
    schemaVersion: 1,
    panelVersion: prepared.weighting.method === "equal_synthetic_convenience_weights"
      ? "synthetic-equal-weight-ipf-v1" : "synthetic-stratified-population-weight-ipf-v2",
    choiceUniverseVersion: baseline.choiceUniverseVersion,
    baselineSha256: createHash("sha256").update(baselineBytes).digest("hex"),
    baselineAsOf: prepared.asOf,
    personaBaselineMode: prepared.baselineMode,
    personaIndex: path.relative(root, personaIndex),
    personaIndexSha256: await fileHash(personaIndex),
    personaIndexSize: prepared.personaIndexSize,
    selection: prepared.selection,
    selectionSeed: seed,
    selectedPersonaCount: size,
    weighting,
    choices,
    states,
    weights: Object.fromEntries(prepared.personaIds.map((id) => [id, prepared.weights[id]])),
    weightBasis: String(weighting.weightBasis),
    baselineCalibration: {
      method: "iterative_proportional_fitting_on_candidates_plus_abstention",
      iterations: calibrated.iterations,
      maxAbsoluteResidual: calibrated.maxAbsoluteResidual,
      otherTreatment: "fixed at baseline share for each persona",
      claimBoundary: "calibration aligns a synthetic scenario panel with the supplied aggregate baseline; it does not validate voter representation or response behavior",
    },
  };
  await writeFile(output, `${JSON.stringify(artifact, null, 2)}\n`, { flag: "wx" });
  console.log(`Wrote synthetic panel (${size} personas): ${output}`);
  console.log(`Baseline calibration maximum residual: ${calibrated.maxAbsoluteResidual}`);
}

main().catch((error) => { console.error(error instanceof Error ? error.message : String(error)); process.exitCode = 1; });
