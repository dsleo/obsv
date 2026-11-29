import { readFileSync } from "node:fs";
import path from "node:path";
import type { PointSignal } from "./pointSignalTypes";
export * from "./pointSignalTypes";

type PointFile = { signals: PointSignal[] };
let file: PointFile | undefined;

function load(): PointFile {
  if (file) return file;
  try {
    file = JSON.parse(readFileSync(path.join(process.cwd(), "data/rank-signals/point-signals.json"), "utf8")) as PointFile;
  } catch {
    // The site stays renderable before the offline analysis has been exported.
    file = { signals: [] };
  }
  return file;
}

/** Retained effects for an event, largest first (docs/rank-signal-rules.md v3). */
export function pointSignalsForEvent(eventId: string) {
  return load().signals.filter((signal) => signal.eventId === eventId)
    .sort((a, b) => Math.abs(b.points) - Math.abs(a.points));
}

