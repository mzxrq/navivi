import { keyer, sourceOf, type Segment, type TimelineData } from "../features/editor/model";

/** One thing Python can make for the timeline (`make <id>`); `key` changes with what it is made from; `seconds`: how long that takes on this PC. */
export type Job = { id: string; kind: string; state: "missing" | "stale" | "ready"; key: string; seconds: number };
export type DraftPart = { file_path: string; jobs?: string[]; video_duration?: number };
export type Stage = { kind: string; done: number; total: number };

/** The jobs to do now, in Python's order. `old`: out of date when the project was first opened here; `failed`: could not be made; `again`: asked for by the user. */
export const workLeft = (jobs: Job[], { old, failed, skip, again }: { old: Record<string, string>; failed: Record<string, string>; skip: Set<string>; again: string[] }) =>
  jobs.filter((j) => !skip.has(j.id) && failed[j.id] !== j.key && (again.includes(j.id) || (j.state !== "ready" && !(j.state === "stale" && old[j.id] === j.key))));

export const PART_GROUPS = { voice: ["voice"], walk: ["walk", "record", "overview"], clip: ["clip"], cards: ["intro", "ending", "outro"] };
export type PartGroup = keyof typeof PART_GROUPS;

/** The jobs of these groups; `locked` tells which stops keep the voices they have. */
export const partsOf = (jobs: Job[], groups: PartGroup[], locked: (stop: number) => boolean) =>
  jobs.filter((j) => groups.some((g) => PART_GROUPS[g].includes(j.kind)) && !(/^voice:(leg|stop):/.test(j.id) && locked(Number(j.id.split(":")[2]))));

/** What this timeline does not play: the video of a clip with the user's own picture, everything of a clip they deleted. */
export function skippedJobs(parts: DraftPart[], timeline: TimelineData): Set<string> {
  const key = keyer(parts.map((p) => ({ video: p.file_path })));
  const removed = new Set(timeline.removed ?? []);
  const skip = new Set<string>();
  const needed = new Set<string>();
  for (const part of parts) {
    const k = key(part.file_path);
    const clips = timeline.segments.filter((s) => !s.own && key(sourceOf(s)) === k);
    const deleted = !clips.length && removed.has(k);
    const replaced = clips.length > 0 && clips.every((s) => s.replacedFrom);
    for (const job of part.jobs ?? []) (deleted || (replaced && !job.startsWith("voice:")) ? skip : needed).add(job);
  }
  return new Set([...skip].filter((job) => !needed.has(job)));
}

const stageKind = (job: { kind: string }) => (job.kind === "record" ? "walk" : job.kind);

/** How far the parts of the same kind as `current` are. */
export function stageOf(jobs: Job[], left: Job[], current: string): Stage | null {
  const now = jobs.find((j) => j.id === current);
  if (!now) return null;
  const kind = stageKind(now);
  const same = (j: Job) => stageKind(j) === kind;
  const done = jobs.filter((j) => j.state === "ready" && same(j) && !left.includes(j)).length;
  return { kind, done, total: done + left.filter(same).length };
}

/** How long a clip will be that is not made yet; undefined once it is. */
export function unmadeLength(parts: DraftPart[], seg: Pick<Segment, "video" | "replacedFrom">): number | undefined {
  const key = keyer(parts.map((p) => ({ video: p.file_path })));
  return parts.find((p) => key(p.file_path) === key(sourceOf(seg)))?.video_duration;
}

export type Doing = "making" | "waiting" | "failed" | null;

/** What is being done to a clip's voice and to its picture, and which of its jobs could not be made. */
export function doingOf(work: { parts: DraftPart[]; left: Job[]; current: string | null; failed: Record<string, string> }, seg: Pick<Segment, "video" | "replacedFrom" | "own">) {
  const key = keyer(work.parts.map((p) => ({ video: p.file_path })));
  const jobs = seg.own ? [] : work.parts.find((p) => key(p.file_path) === key(sourceOf(seg)))?.jobs ?? [];
  const doing = (ids: string[]): Doing =>
    ids.some((id) => id === work.current) ? "making" : ids.some((id) => id in work.failed) ? "failed" : ids.some((id) => work.left.some((j) => j.id === id)) ? "waiting" : null;
  const voices = jobs.filter((id) => id.startsWith("voice:"));
  return { voice: doing(voices), video: doing(jobs.filter((id) => !voices.includes(id))), failed: jobs.filter((id) => id in work.failed && id !== work.current) };
}
