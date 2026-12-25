import { expect, it } from "vitest";
import {
  addLayer, emptyTimeline, laneOff, listed, layout, mergeDraft, mergeRender, placedCues, placedOverlays, placedTexts, removeTrack, showTrack,
  timelineFromEditorState, toggleLane, toManifest, type TimelineData,
} from "../../../src/features/editor/model";

const seg = (id: string, over = {}) => ({
  id, label: id, kind: "route", video: `${id}.mp4`, videoDuration: 5, trimIn: 0, trimOut: 5, fadeIntoNext: 0, ...over,
});
const text = (id: string, over = {}) => ({ id, segmentId: "a", start: 0, end: 4, title: { text: id }, subtitle: { text: "" }, ...over });
const overlay = (id: string, track?: number) => ({ id, kind: "image", segmentId: "a", path: `${id}.png`, start: 0, end: 4, x: 0, y: 0, width: 10, height: 10, ...(track ? { track } : {}) });
const sound = (id: string, track: number) => ({ id, path: `${id}.mp3`, label: id, track, start: 0, trimIn: 0, length: 3, duration: 3, volume: 1 });
const voice = (clip: string) => ({ ...sound(`${clip}.voice`, -1), role: "voice", start: undefined, link: { clip, at: 0 } });
const original = (clip: string) => ({ ...sound(`${clip}.orig`, 1), role: "clip", follows: true, start: undefined, link: { clip, at: 0 }, volume: 0.4 });
const full = (over = {}) => ({
  ...emptyTimeline(),
  segments: [seg("a"), seg("b")],
  subtitles: [{ id: "s", segmentId: "a", start: 0, end: 2, text: "hello" }],
  texts: [text("title"), text("photo", { kind: "credit" })],
  overlays: [overlay("banner"), overlay("card", 1)],
  sounds: [voice("a"), voice("b"), original("a"), original("b"), sound("bell", 0), sound("spare voice", -2)],
  music: { path: "bgm.mp3", label: "bgm", volume: 0.3 },
  ...over,
}) as unknown as TimelineData;
const out = (t: TimelineData) => toManifest("p", t) as any;
const off = (key: string) => out(toggleLane(full(), key));

it("a lane that is off is left out of the export; the rest stays", () => {
  const all = out(full());
  const expected: Record<string, (m: any) => unknown> = {
    "subtitle:0": (m) => m.subtitles.length,
    "text:0": (m) => m.texts.filter((x: any) => x.kind !== "credit").length,
    credit: (m) => m.texts.filter((x: any) => x.kind === "credit").length,
    "video:0": (m) => m.overlays.filter((o: any) => o.path === "banner.png").length,
    "video:1": (m) => m.overlays.filter((o: any) => o.path === "card.png").length,
    "audio:0": (m) => (m.sounds ?? []).filter((s: any) => s.path === "bell.mp3").length,
    voice: (m) => (m.sounds ?? []).filter((s: any) => s.role === "voice" || s.path === "spare voice.mp3").length,
    music: (m) => (m.music ? 1 : 0),
    "clips:sound": (m) => (m.sounds ?? []).filter((s: any) => s.role === "clip").length,
    clips: (m) => m.video_tracks.filter((x: any) => !x.blank).length,
  };
  for (const key of Object.keys(expected)) {
    const made = off(key);
    for (const [other, count] of Object.entries(expected)) expect([key, other, count(made)]).toEqual([key, other, other === key ? 0 : count(all)]);
    expect(laneOff(toggleLane(full(), key), key)).toBe(true);
  }
});

it("black pictures are as long as the clips and keep their sound", () => {
  const strip = (m: any) => m.video_tracks.map(({ blank, ...rest }: any) => rest);
  expect(strip(off("clips"))).toEqual(strip(out(full())));
  expect(off("clips").total_duration_seconds).toBe(out(full()).total_duration_seconds);
});

it("off and on again is the same timeline, and one without the choice exports as before", () => {
  for (const key of ["clips", "clips:sound", "voice", "video:1"]) {
    const back = toggleLane(toggleLane(full(), key), key);
    expect(JSON.stringify(back)).toBe(JSON.stringify(full()));
  }
  expect(JSON.stringify(out(full()))).not.toMatch(/blank|"off"/);
});

it("the preview has nothing of it, the lanes still list it", () => {
  const t = ["subtitle:0", "text:0", "video:0"].reduce(toggleLane, full());
  const { placed } = layout(t);
  const count = (x: TimelineData) => [placedCues(x, placed).length, placedTexts(x, placed).length, placedOverlays(x, placed).length];
  expect(count(t)).toEqual([0, 1, 1]);
  expect(count(listed(t))).toEqual([1, 2, 2]);
});

it("a deleted lane is not listed, and comes back on", () => {
  const t = removeTrack(toggleLane(full(), "voice"), "voice");
  expect(t.off).toBeUndefined();
  expect(laneOff(t, "voice")).toBe(true);
  expect(laneOff(showTrack(t, "voice"), "voice")).toBe(false);
  expect(placedCues(listed(removeTrack(full(), "subtitle:0")), layout(full()).placed)).toHaveLength(0);
});

it("an added lane that is deleted takes its choice along, and the ones after it move up", () => {
  const three = addLayer(addLayer(full(), "audio"), "audio");
  const t = removeTrack(["audio:1", "audio:2", "voice"].reduce(toggleLane, three), "audio:1");
  expect(t.off).toEqual(["audio:1", "voice"]);
});

it("the choice is saved, and stays when new parts are merged in", () => {
  const t = toggleLane(full({ customized: true }), "music");
  expect(timelineFromEditorState(out(t))?.off).toEqual(["music"]);
  const next = full({ segments: [seg("a"), seg("b"), seg("c")] });
  expect(mergeRender(t, next).off).toEqual(["music"]);
  expect(mergeDraft(t, next).off).toEqual(["music"]);
});
