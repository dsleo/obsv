/**
 * OBSV's targeting step, once per event of the cell library: which publics does it concern? Who an event
 * concerns does not depend on its strength, so only the ordinary sentence is sent. One model call per sentence (no repair rounds; rejected groups are relaxed without the model). The
 * persona reactions already exist, so none are asked again. event_cells.py applies the result.
 *
 *   OBSV_PROVIDER_ATTEMPT_LIMIT=220 OBSV_PROVIDER_AUDIT_PATH=data/trajectories/runs/fr-2027-event-targeting-v1/provider-attempts.jsonl \
 *   node --env-file-if-exists=.env.local --import tsx scripts/trajectories/generate-event-targeting.ts [--only 'proposal|attal,…'] [--dry-run]
 */
import { createHash } from "node:crypto";
import { access, mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { analyzeRadarEventUncached } from "../../pipeline/radar/pipeline";
import { loadPersonas } from "../../pipeline/radar/personaIndex";
import { resolvedModels } from "../../pipeline/radar/openaiStructured";
import { matchesFilter } from "../../src/lib/radar/ontology";
import { segmentLabel } from "../../src/lib/radar/segmentLabel";

const LIBRARY = "configs/trajectories/event-cells-2027-v1.json";
const OUTPUT = "configs/trajectories/event-targeting-2027-v1.json";
const PANEL = "data/trajectories/persona-panel/explorer-panel-200-v1.json";
const RUN = "data/trajectories/runs/fr-2027-event-targeting-v1";

const argument = (name: string) => {
  const index = process.argv.indexOf(name);
  return index < 0 ? undefined : process.argv[index + 1];
};
const sha = (value: string | Buffer) => createHash("sha256").update(value).digest("hex");
const exists = (file: string) => access(file).then(() => true, () => false);

type Segment = { name: string; mechanism: string; all: string[]; any: string[]; none: string[]; members: string[] };
type Cell = { id: string; stimulus: string; segments: Segment[] };

async function main() {
  const library = JSON.parse(await readFile(LIBRARY, "utf8")) as { asOf: string; cells: Record<string, { stimulus: string }> };
  const panel = JSON.parse(await readFile(PANEL, "utf8")) as { states: Record<string, unknown>; personaIndex: string };
  // Neutral controls have no public.
  const all = Object.keys(library.cells).filter((id) => !id.startsWith("placebo|") && !/\|(high|extreme)$/.test(id));
  const only = argument("--only")?.split(",");
  const work = only ? all.filter((id) => only.includes(id)) : all;
  const cellFile = (id: string) => path.join(RUN, "cells", `${sha(id).slice(0, 16)}.json`);
  await mkdir(path.join(RUN, "cells"), { recursive: true });
  const todo: string[] = [];
  for (const id of work) if (!(await exists(cellFile(id)))) todo.push(id);
  if (process.argv.includes("--dry-run")) {
    console.log(JSON.stringify({ sentences: all.length, selected: work.length, requests: todo.length }));
    return;
  }

  const index = process.env.RADAR_PERSONA_INDEX ?? panel.personaIndex;
  const { personas } = await loadPersonas(index);
  const members = personas.filter((persona) => persona.id in panel.states);
  if (members.length !== Object.keys(panel.states).length) throw new Error("The persona index does not hold the whole panel");

  let next = 0;
  let done = 0;
  const failed: string[] = [];
  await Promise.all(Array.from({ length: Number(argument("--concurrency") ?? 6) }, async () => {
    while (next < todo.length) {
      const id = todo[next++];
      const { stimulus } = library.cells[id];
      try {
        const result = await analyzeRadarEventUncached({
          title: stimulus.length <= 180 ? stimulus : `${stimulus.slice(0, 179)}…`, description: stimulus,
          occurredAt: library.asOf, sourceUrl: "https://example.org/scenario",
        }, { repairRounds: 0 });
        const segments = result.segments.filter((segment) => segment.status === "filterable_discovery_sample")
          .map(({ name, mechanism, all: required, any, none }) => ({ name, mechanism, all: required, any, none,
            members: members.filter((persona) => matchesFilter(persona, { all: required, any, none })).map((persona) => persona.id) }));
        const file = cellFile(id);
        await writeFile(`${file}.tmp`, JSON.stringify({ id, stimulus, segments } satisfies Cell));
        await rename(`${file}.tmp`, file);
        console.log(`${++done}/${todo.length} ${id}: ${segments.length} groups, ${new Set(segments.flatMap((s) => s.members)).size} panel profiles`);
      } catch (error) {
        failed.push(id);
        const message = error instanceof Error ? error.message : String(error);
        console.error(`${id} failed: ${message}`);
        if (message.includes("budget exhausted")) next = todo.length;
      }
    }
  }));
  if (failed.length) throw new Error(`${failed.length} sentences failed (rerun to resume): ${failed.slice(0, 5).join(", ")}`);

  const cells: Record<string, { segments: Segment[] }> = {};
  for (const id of all) {
    if (!(await exists(cellFile(id)))) continue;
    const cell = JSON.parse(await readFile(cellFile(id), "utf8")) as Cell;
    if (cell.stimulus !== library.cells[id].stimulus) throw new Error(`Checkpoint ${id} was made for another sentence`);
    // The label is derived from the filter here: the model's name can claim what no filter checks.
    cells[id] = { segments: cell.segments.map((segment) => ({ ...segment, label: segmentLabel(segment) })) };
  }
  // A rerun that only rebuilds the file from checkpoints calls no model: keep the recorded one.
  const models = resolvedModels.size ? [...resolvedModels] : (JSON.parse(await readFile(OUTPUT, "utf8")) as { models: string[] }).models;
  await writeFile(OUTPUT, `${JSON.stringify({
    schemaVersion: 1, evidenceGrade: "synthetic_scenario",
    description: "Publics each event sentence concerns, proposed by OBSV's targeting step and matched to the 200-persona panel.",
    models, librarySha256: sha(await readFile(LIBRARY)), cells,
  })}\n`);
  console.log(`Wrote ${OUTPUT}: ${Object.keys(cells).length}/${all.length} sentences`);
}

main().catch((error: unknown) => { console.error(error); process.exitCode = 1; });
