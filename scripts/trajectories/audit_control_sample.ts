/** Reconstruct one control sample without exporting any persona data. */
import { createHash } from "node:crypto";
import { open, readFile } from "node:fs/promises";
import path from "node:path";
import { sampleSegmentPersonas } from "../../pipeline/radar/relativeResponse";
import type { SegmentPreview } from "../../pipeline/radar/pipeline";

const hash = (data: string | Buffer) => createHash("sha256").update(data).digest("hex");
async function main() {
  const args = process.argv.slice(2);
  if (args.length !== 2) throw new Error("usage: audit_control_sample.ts PRIVATE_RECORD OUTPUT.json");
  const [recordPath, outputPath] = args;
  const firstLine = (await readFile(recordPath, "utf8")).split("\n", 1)[0];
  const record = JSON.parse(firstLine);
  if (record.type !== "study" || !record.study || !record.sampleSha256 || !record.personaIndexSha256) throw new Error("Expected a response-control study record");
  const event = { title: "Synthetic national baseline sample for the 2027 election", description: "A fixed seed used only to select the same distributed synthetic persona sample for every paired scenario cell.", occurredAt: record.study.asOf, sourceUrl: "https://example.invalid/synthetic-impact-sample" };
  const segment = { id: "global_2027_opinion_impact_batch", name: "Distributed synthetic discovery sample", mechanism: "Paired whole-index discovery sample", reason: "Fixed across all impact cells", all: [], any: [], none: [], place: { commune: "", department: "" }, resolvedPlace: null, membershipGaps: [], measurementNeeds: [], counterfactual: { intervention: "", comparator: "", outcomeToMeasure: "" }, count: 0, countIncludingNarrativeRules: 0, distinctCommunes: 0, samplePersonaIds: [], status: "filterable_discovery_sample" } as unknown as SegmentPreview;
  const baselineIndex = path.resolve(process.env.RADAR_PERSONA_INDEX || "data/radar/personas.jsonl");
  const globalIndex = path.resolve(process.env.RADAR_GLOBAL_PERSONA_INDEX || "data/radar/personas.jsonl");
  const samplingSource = "pipeline/radar/relativeResponse.ts";
  const sourceHash = hash(await readFile(samplingSource));
  const sampled = await sampleSegmentPersonas(event, segment, record.study.sampleSize, "fixed-first-choice-sample");
  const report = { schemaVersion: 1, studyId: record.study.studyId, status: "posthoc_sample_provenance_audit", auditedAt: new Date().toISOString(),
    frozenStudySha256: record.studySha256, recordedSampleSha256: record.sampleSha256,
    reproducedSampleSha256: hash(JSON.stringify(sampled)), sampleMatchesRecorded: hash(JSON.stringify(sampled)) === record.sampleSha256,
    baselinePriorIndexSha256: hash(await readFile(baselineIndex)), baselinePriorIndexMatchesRecorded: hash(await readFile(baselineIndex)) === record.personaIndexSha256,
    globalSelectionIndexSha256AtAudit: hash(await readFile(globalIndex)), indicesAreSamePath: baselineIndex === globalIndex,
    samplingSourceMatchesRecorded: sourceHash === record.sourceHashes[samplingSource],
    interpretation: "The legacy personaIndexSha256 recorded the baseline prior index, not necessarily the global selection index. The sampled personas and count were retained only as a hash; a match reproduces that sample with the current global index. The global index hash is measured now, not proof of the full index's earlier state." };
  const file = await open(outputPath, "wx", 0o644);
  try { await file.writeFile(JSON.stringify(report, null, 2) + "\n"); } finally { await file.close(); }
  console.log(JSON.stringify({ studyId: report.studyId, sampleMatchesRecorded: report.sampleMatchesRecorded, baselinePriorIndexMatchesRecorded: report.baselinePriorIndexMatchesRecorded, samplingSourceMatchesRecorded: report.samplingSourceMatchesRecorded }));
}
main().catch(error => { console.error(error instanceof Error ? error.message : String(error)); process.exitCode = 1; });
