import { stepsOf, type Job } from "../../services/background";
import type { Step } from "../../services/progress";

/** The pipeline's stages (pipeline.STAGES) and the row of the estimate each one's time is in. */
const STAGE_ROWS = { gps: "gps", narration: "tts", subtitles: "subtitles", photos: "upscale", attractions: "attraction", route: "route", finish: "intro", export: "export" };

/** The same for a project that is made in one go. */
export const fullSteps = (rows: Record<string, number>): Step[] => Object.entries(STAGE_ROWS).map(([id, row]) => ({ id, seconds: rows[row] ?? 0 }));

export type ExportTimes = { recordSeconds: Record<string, number>; exportRates: Record<string, number> | null; two?: boolean };

/** What an export still has to do: the parts to make, the walks to record (each new plan needs that too), and the file of `length` seconds. */
export function exportSteps(left: Job[], walks: { leg: number; recorded: boolean }[], times: ExportTimes, size: string, length: number): Step[] {
  const planned = left.flatMap((j) => (j.kind === "walk" ? Number(j.id.split(":")[1]) : []));
  const legs = new Set([...walks.filter((w) => !w.recorded).map((w) => w.leg), ...planned]);
  const listed = new Set(left.map((j) => j.id));
  return [
    ...stepsOf(left, !!times.two),
    ...[...legs].sort((a, b) => a - b).map((leg) => ({ id: `record:${leg}`, seconds: times.recordSeconds[leg] ?? 0 })).filter((s) => !listed.has(s.id)),
    { id: "export", seconds: (times.exportRates?.[size] ?? 0) * length },
  ];
}
