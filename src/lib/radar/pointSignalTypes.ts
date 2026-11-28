/** One retained effect under docs/rank-signal-rules.md v3 (exported by scripts/analyze-point-shift.py). */
export type PointSignal = {
  eventId: string;
  segmentId: string;
  segmentName: string;
  candidate: string;
  label: string;
  /** Change in expressed-vote share, in points, and its 95 % interval across profiles. */
  points: number;
  low: number;
  high: number;
  runs: number;
};

const roundPoints = (points: number) => Math.round(Math.abs(points) * 10) / 10;
const frPoints = (points: number) => roundPoints(points).toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** « 1,5 point », « 2,0 points » (French plural from 2). */
export const formatPoints = (points: number) => `${frPoints(points)} point${roundPoints(points) >= 2 ? "s" : ""}`;
/** Signed short form for tables and tooltips: « +2,0 pts », « −0,8 pt ». */
export const formatSignedPoints = (points: number) => `${points > 0 ? "+" : "−"}${frPoints(points)} pt${roundPoints(points) >= 2 ? "s" : ""}`;
