import { describe, expect, it, vi } from "vitest";
import { clipLength, emptyTimeline, timelineFromEditorState, timelineFromPipeline, toManifest, voiceOf, type TimelineData } from "../../../src/features/editor/model";
import { loadProjectVersion } from "../../../src/services/versionHistory";
import { fromOldTimeline, isOldTimeline, type OldSegment, type OldTimeline } from "../../../src/features/editor/oldTimeline";

let row: unknown;
vi.mock("../../../src/services/db", () => ({ db: { versions: { get: async () => row } } }));

const seg = (id: string, over: Partial<OldSegment> = {}): OldSegment => ({
  id, label: id, kind: "route", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0, ...over,
});
const voiced = (id: string, over: Partial<OldSegment> = {}) => seg(id, { audio: `${id}.wav`, audioDuration: 6, subtitleFile: `${id}.srt`, ...over });
const old = (segments: OldSegment[], over: Partial<OldTimeline> = {}): OldTimeline => ({ ...emptyTimeline(), segments, ...over }) as OldTimeline;

// What the editor sent to the export before audio became its own object.
function before(t: OldTimeline) {
  const segs = t.segments;
  const trimmed = (s: OldSegment) => Math.max(0.5, (s.trimOut - s.trimIn) / (s.speed || 1));
  const free = (s: OldSegment) => !!s.audio && s.audioStart !== undefined;
  const lengthOf = (s: OldSegment) => Math.max(trimmed(s), s.audio && !free(s) ? s.audioOffset + (s.audioDuration ?? 0) + 0.5 : 0, s.heldLength ?? 0);
  const runEnd = (i: number) => {
    let last = i;
    for (let j = i + 1; j < segs.length && !segs[j].audio; j++) if (segs[j].cont && (segs[j].replacedFrom ?? segs[j].video) === (segs[i].replacedFrom ?? segs[i].video)) last = j;
    return last;
  };
  const lengths = segs.map(lengthOf);
  segs.forEach((s, i) => {
    const last = runEnd(i);
    if (!s.audio || free(s) || last === i) return;
    lengths[i] = lengthOf({ ...s, audio: undefined });
    let run = 0;
    for (let k = i; k <= last; k++) run += lengths[k];
    lengths[last] += Math.max(0, s.audioOffset + (s.audioDuration ?? 0) + 0.5 - run);
  });
  const starts = segs.map((_, i) => lengths.slice(0, i).reduce((a, b) => a + b, 0));
  const total = lengths.reduce((a, b) => a + b, 0);
  const off = (key: string) => !!t.off?.includes(key) || !!t.hidden?.includes(key);
  const sounds = segs.flatMap((s, i) => [
    ...(s.audio && !s.muted && !off("voice") ? [{ path: s.audio, start: s.audioStart ?? starts[i] + s.audioOffset, trimIn: 0, length: s.audioDuration ?? 0, volume: s.volume, speed: 1 }] : []),
    ...(s.extraAudio && !off("clips:sound") ? [{ path: s.extraAudio, start: starts[i], trimIn: s.trimIn, length: trimmed(s), volume: s.extraVolume ?? 0.5, speed: s.speed ?? 1 }] : []),
  ]);
  const added = (t.sounds ?? []).filter((s) => s.start! < total).map((s) => ({ path: s.path, start: s.start!, trimIn: s.trimIn, length: s.length, volume: s.volume, speed: 1 }));
  const cues = t.subtitles.map((c) => {
    const i = segs.findIndex((s) => s.id === c.segmentId);
    return { text: c.text, start: starts[i] + c.start, end: starts[i] + Math.min(c.end, lengths[i]) };
  });
  return { lengths, sounds: [...sounds, ...added].filter((s) => s.start < total), cues }; // one from after the end was never heard
}

const byPath = <T extends { path?: string; text?: string; start: number }>(list: T[]) =>
  [...list].sort((a, b) => (a.path ?? a.text ?? "").localeCompare(b.path ?? b.text ?? "") || a.start - b.start);
const closeTo = (got: Record<string, unknown>[], want: Record<string, unknown>[]) => {
  expect(got).toHaveLength(want.length);
  want.forEach((w, i) => Object.entries(w).forEach(([k, v]) => (typeof v === "number" ? expect(got[i][k], `${i} ${k}`).toBeCloseTo(v, 3) : expect(got[i][k]).toBe(v))));
};

function sameSound(t: OldTimeline): TimelineData {
  const was = before(t);
  const now = fromOldTimeline(t);
  const made = toManifest("p", now) as any;
  closeTo(made.video_tracks.map((x: any) => ({ length: x.duration })), was.lengths.map((length) => ({ length })));
  closeTo(byPath((made.sounds ?? []).map((s: any) => ({ speed: 1, ...s }))), byPath(was.sounds));
  closeTo(byPath(made.subtitles), byPath(was.cues));
  return now;
}
const cue = (id: string, segmentId: string, start: number, end: number, over = {}) => ({ id, segmentId, start, end, text: id, ...over });
const leg = (id: string, trimIn: number, trimOut: number, over: Partial<OldSegment> = {}) => seg(id, { video: "leg.mp4", videoDuration: 20, trimIn, trimOut, ...(trimIn ? { cont: true } : {}), ...over });

describe("an old timeline sounds the same after it is converted", () => {
  it.each<[string, OldTimeline]>([
    ["a linked voice", old([seg("a"), voiced("b")], { subtitles: [cue("x", "b", 1, 3)] })],
    ["a voice that starts later", old([voiced("a", { audioOffset: 1.2 }), voiced("b")], { subtitles: [cue("x", "a", 1.2, 3), cue("y", "b", 0, 6)] })],
    ["an unlinked voice", old([voiced("a", { audioStart: 7, heldLength: 12 }), seg("b")], { subtitles: [cue("x", "a", 8, 10)] })],
    ["a muted voice", old([voiced("a", { muted: true }), voiced("b", { volume: 0.4 })], { subtitles: [cue("x", "a", 0, 2)] })],
    ["the voice lane off", old([voiced("a", { extraAudio: "a.mp4" }), voiced("b")], { off: ["voice"] })],
    ["the footage's sound off", old([voiced("a", { extraAudio: "a.mp4" })], { off: ["clips:sound"] })],
    ["a clip trimmed shorter than its voice", old([voiced("a", { trimIn: 2, trimOut: 5 }), seg("b")], { subtitles: [cue("x", "a", 4, 6)] })],
    ["a faster clip with its own sound", old([seg("a"), seg("b", { speed: 1.5, trimIn: 1, extraAudio: "b.mp4" }), seg("c", { extraAudio: "c.mp4", extraVolume: 1 })])],
    ["a clip split in three, with a silent clip between", old(
      [seg("a"), leg("l1", 0, 4, { audio: "leg.wav", audioDuration: 17, audioOffset: 1 }), leg("l2", 4, 9), seg("mine", { trimOut: 3, own: true }), leg("l3", 9, 20), voiced("z")],
      { subtitles: [cue("x", "l1", 1, 3), cue("y", "l2", 0, 5), cue("w", "l3", 1, 4), cue("own", "mine", 0, 1)] })],
    ["split parts too short for the voice", old([leg("l1", 0, 3, { audio: "leg.wav", audioDuration: 12, audioOffset: 1 }), leg("l2", 3, 6), seg("b")], { subtitles: [cue("x", "l2", 2, 8)] })],
    ["replaced footage", old([voiced("a", { replacedFrom: "a.mp4", video: "mine.mp4", videoDuration: 4, trimOut: 4, heldLength: 9 }), seg("b")])],
    ["the overview's voice from the intro on", old(
      [seg("intro", { kind: "intro" }), seg("overview", { kind: "overview", audio: "overview.wav", audioDuration: 16, audioStart: 0.5, voiceStart: 0.5 })],
      { subtitles: [cue("x", "intro", 0.5, 6), cue("y", "overview", 1, 6)] })],
    ["added sounds", old([voiced("a")], { sounds: [{ id: "s", path: "bell.mp3", label: "bell", track: 0, start: 2, trimIn: 1, length: 2, duration: 5, volume: 0.7 }] })],
  ])("%s", (_name, t) => {
    sameSound(t);
  });
});

describe("what conversion keeps", () => {
  const rendered = (offset?: number) => JSON.stringify([offset, [], [], 6]);

  it("a clip still follows its voice, unless the user had moved that voice or split the clip", () => {
    const own = (t: OldTimeline) => sameSound(t).segments.map((s) => !!s.ownLength);
    expect(own(old([voiced("a", { audioOffset: 1.2, gen: rendered(1.2) }), voiced("b", { gen: rendered() }), voiced("c")]))).toEqual([false, false, false]);
    expect(own(old([voiced("a", { audioOffset: 6, gen: rendered(1.2) })]))).toEqual([true]);
    expect(own(old([leg("l1", 0, 4, { audio: "leg.wav", audioDuration: 6 }), leg("l2", 4, 20), voiced("b")]))).toEqual([true, true, false]);
    expect(own(old([voiced("a", { audioStart: 3, heldLength: 10 })]))).toEqual([true]);
    expect(own(old([voiced("a", { audioStart: 3, voiceStart: 3 })]))).toEqual([false]);
  });

  it("each voice is linked to its clip, or free where it was", () => {
    const t = sameSound(old([voiced("a", { audioOffset: 1.2, volume: 0.6 }), voiced("b", { audioStart: 30, voiceStart: 20, heldLength: 10 })]));
    expect(voiceOf(t, "a")).toMatchObject({ path: "a.wav", role: "voice", link: { clip: "a", at: 1.2 }, trimIn: 0, length: 6, duration: 6, volume: 0.6, subtitleFile: "a.srt" });
    expect(voiceOf(t, "a")!.track).toBeLessThan(0);
    expect(voiceOf(t, "b")).toBeUndefined();
    expect(t.sounds![1]).toMatchObject({ path: "b.wav", start: 30, voiceStart: 20 });
    expect(t.sounds![1].link).toBeUndefined();
    expect(t.sounds!.every((s) => (s.link === undefined) !== (s.start === undefined))).toBe(true);
  });

  it("a clip's own sound follows its picture, on an audio layer that is free then", () => {
    const bell = { id: "s", path: "bell.mp3", label: "bell", track: 0, start: 2, trimIn: 0, length: 2, duration: 2, volume: 1 };
    const t = sameSound(old([seg("a", { extraAudio: "a.mp4" }), seg("b", { extraAudio: "b.mp4" })], { sounds: [bell] }));
    expect(t.sounds!.filter((s) => s.role === "clip")).toMatchObject([{ follows: true, link: { clip: "a", at: 0 }, track: 1 }, { follows: true, link: { clip: "b", at: 0 }, track: 0 }]);
    expect(t.sounds).toContainEqual(bell);
  });

  it("subtitles go with their voice, unlinked ones stay on the clip; id, look and lane stay", () => {
    const style = { font_size: 50 };
    const t = sameSound(old([voiced("a", { audioOffset: 1 }), seg("b")], {
      subtitles: [cue("said", "a", 2, 4, { style }), cue("second", "a", 1, 2, { track: 1 }), cue("free", "a", 3, 5, { unlinked: true }), cue("silent", "b", 1, 2)],
    }));
    const voice = voiceOf(t, "a")!.id;
    expect(t.subtitles).toEqual([
      { id: "said", text: "said", voice, start: 1, end: 3, style },
      { id: "second", text: "second", voice, start: 0, end: 1, track: 1 },
      { id: "free", text: "free", segmentId: "a", start: 3, end: 5 },
      { id: "silent", text: "silent", segmentId: "b", start: 1, end: 2 },
    ]);
  });

  it("a voice whose length could not be read is exported whole", () => {
    const made = toManifest("p", fromOldTimeline(old([voiced("a", { audioDuration: 0 })]))) as any;
    expect(made.sounds).toEqual([{ path: "a.wav", start: 0, volume: 1, role: "voice" }]);
  });
});

describe("saving and opening", () => {
  const t = old([voiced("a", { extraAudio: "a.mp4" })], { subtitles: [cue("x", "a", 1, 2)], customized: true });

  it("tells an old timeline from a new one", () => {
    expect(isOldTimeline(t)).toBe(true);
    expect(isOldTimeline(fromOldTimeline(t))).toBe(false);
    expect(isOldTimeline(emptyTimeline())).toBe(false);
  });

  it("converts a file saved by an older version, and reads its own back unchanged", () => {
    const opened = timelineFromEditorState({ editor: { version: 1, ...t } })!;
    expect(opened.sounds!.map((s) => s.path)).toEqual(["a.wav", "a.mp4"]);
    expect(opened.customized).toBe(true);
    expect(timelineFromEditorState(JSON.parse(JSON.stringify(toManifest("p", opened))))).toEqual(opened);
  });

  it("converts a version saved before the change when it is restored", async () => {
    row = { snapshot: { id: "v", projectId: "p", waypoints: [], routeSegments: [], metadata: {}, settings: {}, timeline: t } };
    const restored = await loadProjectVersion("", "p", "v");
    expect(isOldTimeline(restored!.timeline)).toBe(false);
    expect(restored!.timeline.sounds!.map((s) => s.path)).toEqual(["a.wav", "a.mp4"]);
  });

  it("the export gets all audio in one list, nothing from after the end", () => {
    const now = fromOldTimeline(old([voiced("a", { extraAudio: "a.mp4" }), voiced("b", { audioStart: 99, heldLength: 10 })]));
    const made = JSON.parse(JSON.stringify(toManifest("p", now)));
    const { editor: _editor, ...sent } = made;
    expect(JSON.stringify(sent)).not.toMatch(/audio_path|unlinked_audio/);
    expect(sent.sounds.map((s: any) => [s.path, s.role])).toEqual([["a.wav", "voice"], ["a.mp4", "clip"]]);
  });
});

it("a render's file gives linked voices, the overview's free one and the footage's own sound", async () => {
  const t = await timelineFromPipeline({
    video_tracks: [
      { file_path: "00_intro.mp4", subtitles: [{ start: 1, end: 3, text: "Hello" }] },
      { file_path: "01_overview.mp4", audio_path: "overview.wav", audio_start: 0.5, subtitles: [{ start: 1, end: 4, text: "the route" }] },
      { file_path: "02_waypoint_01_Falls.mp4", audio_path: "falls.wav", audio_offset: 2, subtitle_path: "falls.srt", subtitles: [{ start: 2, end: 5, text: "Falls" }] },
      { file_path: "04_attraction_01_Falls.mp4", extra_audio_path: "mine.mp4" },
      { file_path: "04_attraction_02_Bay.mp4", extra_audio_path: "bay.mp4", extra_audio_volume: 0.8 },
    ],
  }, async (_path, kind) => (kind === "video" ? 10 : 15));
  const [, overview, walk, falls, bay] = t.segments;
  expect(t.sounds).toMatchObject([
    { path: "overview.wav", role: "voice", start: 0.5, voiceStart: 0.5, length: 15 },
    { path: "falls.wav", role: "voice", link: { clip: walk.id, at: 2 }, length: 15, duration: 15, subtitleFile: "falls.srt" },
    { path: "mine.mp4", role: "clip", link: { clip: falls.id, at: 0 }, follows: true, volume: 0.5 },
    { path: "bay.mp4", role: "clip", link: { clip: bay.id, at: 0 }, follows: true, volume: 0.8 },
  ]);
  expect([clipLength(t, overview), clipLength(t, walk)]).toEqual([10, 17.5]);
  const [spoken, linked] = t.sounds!;
  expect(t.subtitles.map((c) => [c.text, c.voice, c.start, c.end])).toEqual([["Hello", spoken.id, 0.5, 2.5], ["the route", spoken.id, 10.5, 13.5], ["Falls", linked.id, 0, 3]]);
  expect((toManifest("p", t) as any).subtitles.map((c: any) => [c.start, c.end])).toEqual([[1, 3], [11, 14], [22, 25]]);
});

it("knows which voice the render made for which clip", () => {
  const t = fromOldTimeline(old([voiced("a", { audio: "assets/audio/02_leg.wav" }), seg("b"), voiced("c", { own: true })]));
  expect(t.segments.map((s) => s.voiceFile)).toEqual(["02_leg", undefined, undefined]);
});
