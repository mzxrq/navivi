import type { Job } from "../../services/background";
import type { Step } from "../../services/progress";

export type ExportTimes = { recordSeconds: Record<string, number>; exportRates: Record<string, number> | null };

/** What an export still has to do: the parts to make, the walks to record (each new plan needs that too), and the file of `length` seconds. */
export function exportSteps(left: Job[], walks: { leg: number; recorded: boolean }[], times: ExportTimes, size: string, length: number): Step[] {
  const planned = left.flatMap((j) => (j.kind === "walk" ? Number(j.id.split(":")[1]) : []));
  const legs = new Set([...walks.filter((w) => !w.recorded).map((w) => w.leg), ...planned]);
  const listed = new Set(left.map((j) => j.id));
  return [
    ...left.map(({ id, seconds }) => ({ id, seconds })),
    ...[...legs].sort((a, b) => a - b).map((leg) => ({ id: `record:${leg}`, seconds: times.recordSeconds[leg] ?? 0 })).filter((s) => !listed.has(s.id)),
    { id: "export", seconds: (times.exportRates?.[size] ?? 0) * length },
  ];
}
