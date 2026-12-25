import { expect, it } from "vitest";
import { moveSentence, splitSound } from "../../../src/features/editor/audio";
import { filesToHear, leavesOverview, longPauses, magicCut, savedBy } from "../../../src/features/editor/magicCut";
import type { Selection } from "../../../src/features/editor/TimelinePane";
import { emptyTimeline, layout, mergeDraft, placedCues, placedSounds, timelineFromPipeline, type Segment, type Sentence, type Sound, type TimelineData } from "../../../src/features/editor/model";

const clip = (id: string, over: Partial<Segment> = {}): Segment => ({ id, label: id, kind: "custom", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0, ...over });
const sentences: Sentence[] = [["A.", 0, 2], ["B.", 2.3, 4], ["C.", 4.8, 6], ["D.", 7.2, 9]].map(([text, start, end]) => ({ text, start, end }) as Sentence);
const voice = (id: string, on: string, over: Partial<Sound> = {}): Sound => ({ id, path: `${id}.wav`, label: id, track: -1, role: "voice", link: { clip: on, at: 0.5 }, trimIn: 0, length: 9, duration: 9, volume: 1, sentences, ...over });
const own = (id: string, over: Partial<Sound> = {}): Sound => ({ id, path: `${id}.mp4`, label: id, track: 0, role: "clip", follows: true, link: { clip: id, at: 0 }, trimIn: 0, length: 10, duration: 10, volume: 1, ...over });
const cues = (v: string) => sentences.map((s, i) => ({ id: `${v}${i}`, voice: v, start: s.start, end: s.end, text: s.text }));
const film = (segments: Segment[], sounds: Sound[], more: Partial<TimelineData> = {}): TimelineData => ({ ...emptyTimeline(), segments, sounds, subtitles: sounds.filter((s) => s.sentences).flatMap((s) => cues(s.id)), ...more });
const none = new Map();
const cut = (t: TimelineData, scope: Selection = null, silences: Map<string, { start: number; end: number }[]> = none, longer = 0.6, keep = 0.3) => {
  const pauses = longPauses(t, scope, longer, silences);
  return { timeline: magicCut(t, pauses, keep), ...savedBy(pauses, keep) };
};
const words = (t: TimelineData) => placedCues(t, layout(t).placed).map((c) => [c.text, +c.globalStart.toFixed(2), +c.globalEnd.toFixed(2)]);
const lengths = (t: TimelineData) => layout(t).placed.map((p) => +p.length.toFixed(2));
const heard = (t: TimelineData, path: string) => placedSounds(t, layout(t).placed).filter((s) => s.path === path).map((s) => [+s.globalStart.toFixed(2), +s.trimIn.toFixed(2), +s.length.toFixed(2)]);

it("shortens the long pauses between sentences, with their subtitles, and the photo clip by as much", () => {
  const { timeline, saved, cuts } = cut(film([clip("p", { kind: "attraction" }), clip("z")], [voice("v", "p")]));
  expect(words(timeline)).toEqual([["A.", 0.5, 2.5], ["B.", 2.8, 4.5], ["C.", 4.8, 6], ["D.", 6.3, 8.1]]);
  expect([+saved.toFixed(2), cuts]).toEqual([1.4, 2]);
  expect(lengths(timeline)).toEqual([8.6, 10]);
});

it("a walk keeps its length, and the overview its pauses", () => {
  const t = film([clip("o", { kind: "overview" }), clip("w", { kind: "route" })], [voice("v", "o"), voice("w1", "w")]);
  const { timeline, cuts } = cut(t);
  expect(cuts).toBe(2);
  expect(lengths(timeline)).toEqual([10, 10]);
  expect(words(timeline).slice(0, 4)).toEqual(words(t).slice(0, 4));
  expect([leavesOverview(t, null), leavesOverview(t, { type: "sound", id: "w1" }), leavesOverview(t, { type: "segment", id: "o" })]).toEqual([true, false, true]);
});

it("cuts in what is selected: a clip, a voice, or all", () => {
  const t = film([clip("p"), clip("q")], [voice("v", "p"), voice("w", "q")]);
  const at = (scope: Selection) => longPauses(t, scope, 0.6, none).length;
  expect([at(null), at({ type: "segment", id: "p" }), at({ type: "sound", id: "w" }), at({ type: "sound", id: "w", sentence: 1 })]).toEqual([4, 2, 2, 2]);
  expect(longPauses(t, null, 1, none)).toHaveLength(2);
  expect(longPauses(t, null, 2, none)).toEqual([]);
});

it("counts a pause the user made, and leaves a voice whose sentences aren't known and a muted one", () => {
  const t = film([clip("p", { kind: "route", videoDuration: 20, trimOut: 20 })], [voice("v", "p")]);
  const moved = moveSentence(t, "v", 3, 14);
  expect(words(cut(moved).timeline)[3]).toEqual(["D.", 6.3, 8.1]);
  expect(cut(film([clip("p")], [voice("v", "p", { sentences: undefined })])).cuts).toBe(0);
  expect(cut(film([clip("p")], [voice("v", "p", { muted: true })])).cuts).toBe(0);
});

const quiet = new Map([["a.mp4", [{ start: 0, end: 1 }, { start: 2, end: 3 }, { start: 5, end: 7 }, { start: 9, end: 10 }]]]);

const note: Sound = { id: "n", path: "a.mp4", label: "n", track: 0, start: 3, trimIn: 0, length: 10, duration: 10, volume: 1, fadeIn: 1, fadeOut: 1 };

it("never cuts an own video, whose quiet may be scenery: all, selected, or with its sound unlinked", () => {
  for (const sound of [own("a"), own("a", { follows: undefined, link: undefined, start: 0 })]) {
    const t = film([clip("a"), clip("b")], [sound]);
    for (const scope of [null, { type: "segment", id: "a" }, { type: "sound", id: "a" }] as Selection[]) {
      expect(filesToHear(t, scope)).toEqual([]);
      expect(cut(t, scope, quiet)).toEqual({ timeline: t, saved: 0, cuts: 0 });
    }
  }
});

it("knows a sped up recording's pauses in seconds of its file, and leaves one with a narration over it", () => {
  const fast = { ...note, speed: 2, length: 5 };
  expect(heard(cut(film([clip("x"), clip("y")], [fast]), null, quiet).timeline, "a.mp4")).toEqual([[3, 0, 2.65], [5.65, 6.7, 1.65]]);
  const over = voice("v", "x", { link: { clip: "x", at: 5.8 }, length: 0.5, duration: 0.5, sentences: undefined });
  expect(cut(film([clip("x"), clip("y")], [fast, over]), null, quiet).cuts).toBe(0);
});

it("cuts an added recording and closes the gaps, its fades at its ends", () => {
  const { timeline, cuts } = cut(film([clip("x"), clip("y")], [note]), { type: "sound", id: "n" }, quiet);
  expect(cuts).toBe(2);
  expect(heard(timeline, "a.mp4")).toEqual([[3, 0, 2.15], [5.15, 2.85, 2.3], [7.45, 6.85, 3.15]]);
  expect(timeline.sounds!.map((s) => [s.fadeIn, s.fadeOut])).toEqual([[1, undefined], [undefined, undefined], [undefined, 1]]);
  expect(lengths(timeline)).toEqual([10, 10]);
});

it("does nothing where the pause would hardly change", () => {
  const t = film([clip("p", { kind: "attraction" })], [voice("v", "p")]);
  expect(cut(t, null, none, 0.6, 0.79)).toMatchObject({ cuts: 1 });
  expect(cut(t, null, none, 2)).toEqual({ timeline: t, saved: 0, cuts: 0 });
});

it("a new recording afterwards keeps the sentences in order, none over another", async () => {
  const read = (all: Sentence[], seconds: number) =>
    timelineFromPipeline({ video_tracks: [{ scene: "legs", clip_name: "02_waypoint_01_A", file_path: "1.mp4", audio_path: "v.wav", audio_offset: 0, sentences: all, subtitles: all.map((s) => ({ ...s })) }] }, async (p) => ({ "v.wav": seconds, "1.mp4": 14 })[p]!);
  const { timeline } = cut(mergeDraft(emptyTimeline(), await read(sentences, 9.3)));
  const tighter: Sentence[] = [["A.", 0, 2.4], ["B.", 2.5, 4.4], ["C.", 4.6, 6.1], ["D.", 6.3, 8.4]].map(([text, start, end]) => ({ text, start, end }) as Sentence);
  const said = words(mergeDraft(timeline, await read(tighter, 8.6)));
  expect(said.map((w) => w[0])).toEqual(["A.", "B.", "C.", "D."]);
  for (let i = 1; i < said.length; i++) expect(+said[i][1], String(said[i][0])).toBeGreaterThanOrEqual(+said[i - 1][2] - 0.01);
});

const photo = (length = 10) => clip("p", { kind: "attraction", videoDuration: length, trimOut: length });
const on = (id: string, start: number, end: number) => ({ id, segmentId: "p", start, end });

it("what is on a photo clip comes earlier with the words it belongs to, and nothing is lost", () => {
  const t = film([photo(), clip("z")], [voice("v", "p")], {
    texts: [{ ...on("whole", 0, 10), title: { text: "a" }, subtitle: { text: "" } }, { ...on("end", 8.7, 9.8), title: { text: "b" }, subtitle: { text: "" } }] as never,
    overlays: [{ ...on("o", 1, 2), kind: "banner", items: [] }, { ...on("o2", 7.8, 9), kind: "banner", items: [] }] as never,
  });
  t.subtitles = [...t.subtitles, { ...on("typed", 8.9, 9.7), text: "typed" }] as never;
  const { timeline } = cut(t);
  const at = (all: any[]) => all.filter((x) => x.segmentId).map((x) => [x.id, +x.start.toFixed(2), +x.end.toFixed(2)]);
  expect(at(timeline.texts)).toEqual([["whole", 0, 8.6], ["end", 7.3, 8.4]]);
  expect(at(timeline.overlays!)).toEqual([["o", 1, 2], ["o2", 6.4, 7.6]]);
  expect(at(timeline.subtitles)).toEqual([["typed", 7.5, 8.3]]);
});

it("other audio on the photo clip comes earlier too, and audio of its own after it", () => {
  const plain = { sentences: undefined, length: 2, duration: 2 };
  const t = film([photo(14), clip("q")], [voice("v", "p"), voice("w", "p", { ...plain, link: { clip: "p", at: 10 } }), voice("free", "p", { ...plain, link: undefined, start: 14.5 }), { ...note, id: "early", path: "e.wav", start: 0.2, length: 2 }]);
  const songs: Sound[] = [{ ...note, id: "m1", path: "m1.mp3", role: "music", track: -2, start: 0, length: 14, duration: 60 }, { ...note, id: "m2", path: "m2.mp3", role: "music", track: -2, start: 14, length: 5, duration: 60 }];
  const { timeline } = cut({ ...t, sounds: [...t.sounds!, ...songs] });
  expect(lengths(timeline)).toEqual([12.6, 10]);
  expect(["w.wav", "free.wav", "e.wav", "m1.mp3", "m2.mp3"].map((p) => heard(timeline, p)[0])).toEqual([[8.6, 0, 2], [13.1, 0, 2], [0.2, 0, 2], [0, 0, 12.6], [12.6, 0, 5]]);
});

it("the second half of a split voice keeps its pause, also on a walk", () => {
  for (const kind of ["attraction", "route"] as const) {
    const t = splitSound(film([clip("p", { kind })], [voice("v", "p")]), "v", 7)!; // between C and D
    const { timeline } = cut(t);
    expect(words(timeline).slice(2), kind).toEqual([["C.", 4.8, 6], ["D.", 7.2, 9]]);
  }
});

it("counts every pause it finds in a recording, however short the piece beside it", () => {
  const t = film([clip("x")], [{ ...note, start: 0 }]);
  const of = (start: number, end: number, keep = 0.3) => cut(t, null, new Map([["a.mp4", [{ start, end }]]]), 0.6, keep);
  expect([of(2, 2.75, 0.5), of(0.1, 3), of(7, 9.9)].map((r) => [r.cuts, +r.saved.toFixed(2)])).toEqual([[1, 0.25], [1, 2.6], [1, 2.6]]);
});

it("subtitles under a recording follow its words", () => {
  const t = film([clip("x"), clip("y")], [{ ...note, start: 0 }]);
  t.subtitles = [{ id: "over", segmentId: "x", start: 1.5, end: 3.5, text: "over" }, { id: "later", segmentId: "x", start: 7.5, end: 8, text: "later" }] as never;
  expect(words(cut(t, null, quiet).timeline)).toEqual([["over", 1.5, 2.8], ["later", 5.1, 5.6]]);
});

it("is quick on a long video", () => {
  const many: Sentence[] = Array.from({ length: 8 }, (_, i) => ({ text: `${i}`, start: i * 3, end: i * 3 + 2 }));
  const clips = Array.from({ length: 40 }, (_, i) => clip(`c${i}`, { kind: i % 2 ? "attraction" : "route", videoDuration: 26, trimOut: 26 }));
  const t = film(clips, clips.map((c) => voice(`v${c.id}`, c.id, { sentences: many, length: 23.5, duration: 23.5 })));
  const start = performance.now();
  expect(cut(t).cuts).toBe(280);
  expect(performance.now() - start).toBeLessThan(500);
});
