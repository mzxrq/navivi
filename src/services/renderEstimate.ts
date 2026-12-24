import { callSidecar } from "./sidecar";
import { t } from "@lingui/core/macro";

export interface RenderEstimate {
  low_seconds: number;
  high_seconds: number;
  total_seconds: number;
  stages: Record<string, number>;
  full_seconds: number;
  full_low_seconds: number;
  full_high_seconds: number;
  full_stages: Record<string, number>;
  nothing_new: boolean;
  needs_speed_test: boolean;
}

export async function fetchRenderEstimate(projectDir: string): Promise<RenderEstimate | null> {
  const reply = await callSidecar<RenderEstimate>("estimate", `${projectDir}/job_config.json`);
  return reply.success ? reply : null;
}

/** The time when these rows (or everything) are made again whether or not they changed. */
export function estimateFor(e: RenderEstimate, again: "all" | string[]): RenderEstimate {
  if (again === "all")
    return { ...e, low_seconds: e.full_low_seconds, high_seconds: e.full_high_seconds, total_seconds: e.full_seconds, stages: e.full_stages, nothing_new: false };
  if (again.length === 0) return e;
  const stages = Object.fromEntries(Object.entries(e.stages).map(([row, s]) => [row, again.includes(row) ? (e.full_stages[row] ?? s) : s]));
  const total = Object.values(stages).reduce((a, b) => a + b, 0);
  const share = e.full_seconds ? total / e.full_seconds : 0;
  return { ...e, stages, total_seconds: total, low_seconds: e.full_low_seconds * share, high_seconds: e.full_high_seconds * share, nothing_new: false };
}

/** One number, not a range: this PC has made these pieces before. */
export const isMeasured = (e: RenderEstimate) => e.high_seconds <= e.low_seconds * 1.25;

export function formatDuration(seconds: number): string {
  const m = Math.max(1, Math.round(seconds / 60));
  if (m < 60) return t`${m} min`;
  const h = Math.floor(m / 60);
  const rest = m % 60;
  return rest ? t`${h} h ${rest} min` : t`${h} h`;
}
