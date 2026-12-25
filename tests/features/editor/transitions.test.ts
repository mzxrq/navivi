import { describe, expect, it } from "vitest";
import { duplicateClip } from "../../../src/features/editor/audio";
import { autoArrange, fadeIns, layout, mergeDraft, mergeRender, splitAt, toManifest, type Segment, type TimelineData } from "../../../src/features/editor/model";
import { blackness, leavingStyle, setAllTransitions, setTransition } from "../../../src/features/editor/transitions";

const seg = (id: string, over: Partial<Segment> = {}): Segment => ({ id, label: id, kind: "route", video: `02_waypoint_0${id}_X.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0, gen: "[]", ...over });
const line = (...segments: Segment[]): TimelineData => ({ segments, subtitles: [], texts: [] }) as unknown as TimelineData;
const three = () => line(seg("1"), seg("2"), seg("3"));
const kinds = (t: TimelineData) => t.segments.map((s) => [s.transition, s.fadeIntoNext]);

describe("the leaving picture", () => {
  it("fades", () => {
    expect([0, 0.25, 1].map((p) => leavingStyle(undefined, p).opacity)).toEqual([1, 0.75, 0]);
  });
  it("leaves to the left", () => {
    expect(leavingStyle("slide", 0.5)).toEqual({ opacity: 1, transform: "translateX(-50%)" });
  });
  it("is wiped away from the left", () => {
    expect(leavingStyle("wipe", 0.5)).toEqual({ opacity: 1, clipPath: "inset(0 0 0 50%)" });
  });
  it("goes black halfway, and the next one comes out of it", () => {
    expect([0, 0.25, 0.5, 0.75, 1].map((p) => blackness("black", p))).toEqual([0, 0.5, 1, 0.5, 0]);
    expect([0.49, 0.5].map((p) => leavingStyle("black", p).opacity)).toEqual([1, 0]);
    expect([undefined, "slide", "wipe"].map((k) => blackness(k as never, 0.5))).toEqual([0, 0, 0]);
  });
});

it("every clip can have one, also in a row", () => {
  const t = line(seg("1", { fadeIntoNext: 0.8 }), seg("2", { fadeIntoNext: 0.8 }), seg("3", { trimOut: 1 }));
  expect(fadeIns(layout(t).placed)).toEqual([0, 0.8, 0.5]);
});

describe("choosing one", () => {
  it("sets the kind and the length, and None takes both away", () => {
    const t = setTransition(three(), "2", { kind: "wipe", seconds: 0.5 });
    expect(kinds(t)).toEqual([[undefined, 0], ["wipe", 0.5], [undefined, 0]]);
    const none = setTransition(t, "2", { seconds: 0 });
    expect(none.segments[1]).toEqual(three().segments[1]);
    expect("transition" in setTransition(t, "2", { seconds: 1 }).segments[1]).toBe(false); // a plain fade
  });
  it("uses it between all clips, so not after the last", () => {
    expect(kinds(setAllTransitions(three(), { kind: "black", seconds: 1 }))).toEqual([["black", 1], ["black", 1], [undefined, 0]]);
  });
});

it("is in the file for the export only when there is one", () => {
  const { video_tracks } = toManifest("p", line(seg("1", { fadeIntoNext: 1, transition: "slide" }), seg("2", { fadeIntoNext: 1 }), seg("3"))) as any;
  expect(video_tracks.map((v: any) => v.transition)).toEqual(["slide", undefined, undefined]);
  expect("transition" in video_tracks[1]).toBe(false);
});

it("stays through a new render and a new draft", () => {
  const mine = { ...setTransition(three(), "1", { kind: "black", seconds: 0.7 }), customized: true };
  const fresh = line(seg("a", { video: "02_waypoint_01_X.mp4", fadeIntoNext: 0.3 }), seg("b", { video: "02_waypoint_02_X.mp4" }), seg("c", { video: "02_waypoint_03_X.mp4" }));
  expect(kinds(mergeRender(mine, fresh))[0]).toEqual(["black", 0.7]);
  expect(kinds(mergeDraft(mine, fresh))[0]).toEqual(["black", 0.7]);
});

it("goes with the end of a cut clip, not with a copy", () => {
  const t = setTransition(three(), "1", { kind: "wipe", seconds: 0.5 });
  expect(kinds(splitAt(t, 5)!).slice(0, 2)).toEqual([[undefined, 0], ["wipe", 0.5]]);
  expect(kinds(duplicateClip(t, "1")!.timeline).slice(0, 2)).toEqual([["wipe", 0.5], [undefined, 0]]);
  expect(kinds(autoArrange(t))[0]).toEqual([undefined, 0]);
});
