import { keyer, sourceOf, type Segment, type TimelineData } from "../features/editor/model";
import type { Step } from "./progress";

/** One thing Python can make for the timeline (`make <id>`); `key` changes with what it is made from; `seconds`: how long that takes on this PC. */
export type Job = { id: string; kind: string; state: "missing" | "stale" | "ready"; key: string; seconds: number };
export type DraftPart = { file_path: string; jobs?: string[]; video_duration?: number };
export type Stage = { kind: string; done: number; total: number };

/** The jobs to do now, in Python's order. `old`: out of date when the project was first opened here; `failed`: could not be made; `again`: asked for by the user. */
export const workLeft = (jobs: Job[], { old, failed, skip, again }: { old: Record<string, string>; failed: Record<string, string>; skip: Set<string>; again: string[] }) =>
  jobs.filter((j) => !skip.has(j.id) && failed[j.id] !== j.key && (again.includes(j.id) || (j.state !== "ready" && !(j.state === "stale" && old[j.id] === j.key))));

// Two parts are made at once: a voice or photo clip (they share the graphics memory), and a map picture (drawn by the processor).
export const LANES = ["voice", "picture"] as const;
export type Lane = (typeof LANES)[number];
export const laneOf = (kind: string): Lane => (["photos", "voice", "clip", "sub_course"].includes(kind) ? "voice" : "picture");

/** Steps of the progress; `two`: the lanes are worked on side by side. */
export const stepsOf = (jobs: Job[], two: boolean): Step[] => jobs.map(({ id, kind, seconds }) => ({ id, seconds, lane: two ? laneOf(kind) : undefined }));

// The voices that pictures wait for come first; the clips' own are needed last. The script needs the memory the voices take next.
const VOICE_ORDER = ["photos", "voice:script", "voice:leg", "voice:overview", "voice:ending", "voice:stop", "clip", "sub_course"];
const voiceRank = (id: string) => VOICE_ORDER.findIndex((start) => id === start || id.startsWith(`${start}:`));

/** Whether something that is left changes what `job` shows or how long it is: made now, it would be made again. */
function waits(job: Job, jobs: Job[], left: Job[]): boolean {
  const others = left.filter((j) => j.id !== job.id);
  const has = (...ids: string[]) => others.some((j) => ids.includes(j.id) || ids.includes(j.kind));
  const number = (j: Job) => Number(j.id.split(":").pop());
  if (job.kind === "sub_course") return others.length > 0;
  if (laneOf(job.kind) === "voice") return false; // in its lane's order
  if (has("photos")) return true;
  switch (job.kind) {
    case "walk":
    case "record": {
      const nextWalk = Math.min(...jobs.filter((j) => (j.kind === "walk" || j.kind === "record") && number(j) > number(job)).map(number));
      return others.some((j) => j.id.startsWith("voice:leg:") && number(j) >= number(job) && number(j) < nextWalk);
    }
    case "overview":
      return has("voice:script", "voice:overview");
    case "intro":
      return has("voice:script", "voice:overview", "clip");
    case "ending":
      return has("voice:ending", "record");
    default:
      return false;
  }
}

/** What this lane can make now; undefined while everything in it waits for the other one. */
export function nextInLane(lane: Lane, jobs: Job[], left: Job[]): Job | undefined {
  const mine = left.filter((j) => laneOf(j.kind) === lane && !waits(j, jobs, left));
  return lane === "voice" ? mine.sort((a, b) => voiceRank(a.id) - voiceRank(b.id))[0] : mine[0];
}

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
export function doingOf(work: { parts: DraftPart[]; left: Job[]; current: string[]; failed: Record<string, string> }, seg: Pick<Segment, "video" | "replacedFrom" | "own">) {
  const key = keyer(work.parts.map((p) => ({ video: p.file_path })));
  const jobs = seg.own ? [] : work.parts.find((p) => key(p.file_path) === key(sourceOf(seg)))?.jobs ?? [];
  const doing = (ids: string[]): Doing =>
    ids.some((id) => work.current.includes(id)) ? "making" : ids.some((id) => id in work.failed) ? "failed" : ids.some((id) => work.left.some((j) => j.id === id)) ? "waiting" : null;
  const voices = jobs.filter((id) => id.startsWith("voice:"));
  return { voice: doing(voices), video: doing(jobs.filter((id) => !voices.includes(id))), failed: jobs.filter((id) => id in work.failed && !work.current.includes(id)) };
}
