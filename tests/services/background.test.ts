import { expect, it } from "vitest";
import { doingOf, nextInLane, partsOf, type Job, skippedJobs, stageOf, unmadeLength, workLeft } from "../../src/services/background";
import { emptyTimeline, type Segment, type TimelineData } from "../../src/features/editor/model";

const job = (id: string, state: Job["state"] = "missing", key = "k"): Job => ({ id, kind: id.split(":")[0], state, key, seconds: 1 });
const none = { old: {}, failed: {}, skip: new Set<string>(), again: [] as string[] };
const ids = (jobs: Job[]) => jobs.map((j) => j.id);

it("goes in Python's order, over what is ready", () => {
  expect(ids(workLeft([job("walk:1", "ready"), job("voice:leg:1"), job("clip:0", "stale"), job("intro")], none))).toEqual(["voice:leg:1", "clip:0", "intro"]);
});

it("leaves an old project's out-of-date part alone until it is edited", () => {
  const old = { "clip:0": "k" };
  expect(workLeft([job("clip:0", "stale")], { ...none, old })).toEqual([]);
  expect(ids(workLeft([job("clip:0", "stale", "edited")], { ...none, old }))).toEqual(["clip:0"]);
  expect(ids(workLeft([job("clip:0", "missing")], { ...none, old }))).toEqual(["clip:0"]);
});

it("passes over a failed part until it is edited", () => {
  const failed = { "clip:0": "k" };
  expect(ids(workLeft([job("clip:0"), job("clip:1")], { ...none, failed }))).toEqual(["clip:1"]);
  expect(ids(workLeft([job("clip:0", "missing", "edited")], { ...none, failed }))).toEqual(["clip:0"]);
});

it("a ready part comes back when it is asked for again, until it failed", () => {
  const jobs = [job("clip:0", "ready"), job("clip:1", "ready"), job("clip:2", "stale")];
  expect(ids(workLeft(jobs, { ...none, old: { "clip:2": "k" }, again: ["clip:1", "clip:2"] }))).toEqual(["clip:1", "clip:2"]);
  expect(ids(workLeft(jobs, { ...none, again: ["clip:1"], failed: { "clip:1": "k" } }))).toEqual(["clip:2"]);
  expect(ids(workLeft(jobs, { ...none, again: ["clip:1"], skip: new Set(["clip:1", "clip:2"]) }))).toEqual([]);
});

it("the parts of a group, without the locked voices", () => {
  const jobs = ["voice:overview", "voice:stop:1", "voice:leg:2", "walk:1", "record:3", "clip:0", "intro", "overview", "ending", "outro", "photos"].map((id) => job(id, "ready"));
  const of = (...groups: Parameters<typeof partsOf>[1]) => ids(partsOf(jobs, groups, (stop) => stop === 1));
  expect(of("voice")).toEqual(["voice:overview", "voice:leg:2"]);
  expect(of("walk")).toEqual(["walk:1", "record:3", "overview"]);
  expect(of("clip", "cards")).toEqual(["clip:0", "intro", "ending", "outro"]);
});

const part = (file: string, jobs: string[]) => ({ file_path: `C:/p/assets/video/${file}.mp4`, jobs });
const seg = (file: string, over: Partial<Segment> = {}) => ({ id: file, video: `assets/video/${file}.mp4`, ...over }) as Segment;
const timeline = (segments: Segment[], over: Partial<TimelineData> = {}): TimelineData => ({ ...emptyTimeline(), segments, ...over });
const clip = "04_attraction_01_Falls";

it("a clip with the user's own picture gets its voice, not its video", () => {
  const parts = [part(clip, ["voice:stop:1", "clip:1"])];
  expect([...skippedJobs(parts, timeline([seg("mine", { video: "mine.mp4", replacedFrom: `assets/video/${clip}.mp4` })]))]).toEqual(["clip:1"]);
  expect([...skippedJobs(parts, timeline([seg(clip)]))]).toEqual([]);
});

it("nothing is made for a clip the user deleted, unless another one needs it", () => {
  const parts = [part(clip, ["voice:stop:1", "clip:1"]), part("00_intro", ["voice:overview", "intro"]), part("01_overview", ["voice:overview", "overview"])];
  const mine = timeline([seg("01_overview")], { removed: ["04_attraction_Falls", "00_intro"] });
  expect([...skippedJobs(parts, mine)].sort()).toEqual(["clip:1", "intro", "voice:stop:1"]);
});

it("a clip that is not in the timeline yet is not a deleted one", () => {
  expect(skippedJobs([part(clip, ["clip:1"])], timeline([])).size).toBe(0);
});

it("counts the parts of the same kind", () => {
  const jobs = [job("voice:leg:1", "ready"), job("voice:leg:2"), job("voice:stop:2", "stale"), job("clip:0")];
  const left = workLeft(jobs, { ...none, old: { "voice:stop:2": "k" } });
  expect(stageOf(jobs, left, "voice:leg:2")).toEqual({ kind: "voice", done: 1, total: 2 });
  const all = [job("clip:0", "ready"), job("clip:1", "ready")];
  expect(stageOf(all, all, "clip:0")).toEqual({ kind: "clip", done: 0, total: 2 }); // asked for again
  expect(stageOf([job("walk:1", "ready"), job("record:3")], [job("record:3")], "record:3")).toEqual({ kind: "walk", done: 1, total: 2 });
});

const next = (lane: "voice" | "picture", ids: string[], ready: string[] = []) => {
  const left = ids.map((id) => job(id));
  return nextInLane(lane, [...left, ...ready.map((id) => job(id, "ready"))], left)?.id;
};

it("the voices the pictures wait for come first, then the clips'", () => {
  const all = ["voice:overview", "voice:stop:0", "voice:leg:1", "voice:script", "clip:0", "photos", "voice:ending"];
  const order = [];
  for (let left = all; left.length; ) {
    const id = next("voice", left)!;
    order.push(id);
    left = left.filter((l) => l !== id);
  }
  expect(order).toEqual(["photos", "voice:script", "voice:leg:1", "voice:overview", "voice:ending", "voice:stop:0", "clip:0"]);
});

it("a picture waits for the voices it is as long as, and for no others", () => {
  expect(next("picture", ["voice:leg:1", "walk:1"])).toBeUndefined();
  expect(next("picture", ["voice:leg:2", "walk:1"], ["walk:2"])).toBe("walk:1");
  expect(next("picture", ["voice:leg:2", "walk:1"], ["walk:3"])).toBeUndefined(); // the walk goes past stop 2
  expect(next("picture", ["voice:leg:3", "walk:2", "walk:3"])).toBe("walk:2");
  expect(next("picture", ["voice:leg:1", "voice:stop:1", "record:1"])).toBeUndefined();
  expect(next("picture", ["voice:overview", "overview"])).toBeUndefined();
  expect(next("picture", ["voice:script", "overview", "outro"])).toBe("outro");
  expect(next("picture", ["voice:stop:1", "clip:1", "overview"])).toBe("overview");
  expect(next("picture", ["voice:ending", "ending"])).toBeUndefined();
  expect(next("picture", ["voice:stop:1", "ending"])).toBe("ending");
});

it("nothing is drawn before the photos are ready, the intro not before the clips, the ending not before its walk", () => {
  expect(next("picture", ["photos", "outro"])).toBeUndefined();
  expect(next("picture", ["clip:2", "intro", "overview"])).toBe("overview");
  expect(next("picture", ["clip:2", "intro"])).toBeUndefined();
  expect(next("picture", ["voice:leg:3", "record:3", "ending"])).toBeUndefined();
});

it("the second course waits for everything", () => {
  expect(next("voice", ["sub_course", "outro"])).toBeUndefined();
  expect(next("voice", ["sub_course"])).toBe("sub_course");
  expect(next("picture", ["sub_course"])).toBeUndefined();
});

it("a clip that was never made comes back with its guessed length", () => {
  const parts = [{ ...part(clip, ["clip:1"]), video_duration: 7.5 }, part("04_attraction_02_Beach", ["clip:2"])];
  const mine = (file: string, state?: Segment["state"]) => seg("mine", { video: "mine.mp4", replacedFrom: `assets/video/${file}.mp4`, state });
  expect(unmadeLength(parts, mine(clip, "estimated"))).toBe(7.5);
  expect(unmadeLength(parts, mine("04_attraction_02_Beach"))).toBeUndefined();
});

it("says what is being done to a clip's voice and to its picture", () => {
  const parts = [part(clip, ["voice:stop:1", "clip:1"])];
  const work = { parts, left: [job("voice:stop:1"), job("clip:1")], current: ["voice:stop:1"], failed: {} };
  expect(doingOf(work, seg(clip))).toEqual({ voice: "making", video: "waiting", failed: [] });
  expect(doingOf({ ...work, current: [], left: [job("clip:1")], failed: { "voice:stop:1": "k" } }, seg(clip))).toEqual({ voice: "failed", video: "waiting", failed: ["voice:stop:1"] });
  expect(doingOf({ ...work, current: [], left: [] }, seg(clip))).toEqual({ voice: null, video: null, failed: [] });
  expect(doingOf(work, seg("other", { own: true, video: `assets/video/${clip}.mp4` })).voice).toBeNull();
});
