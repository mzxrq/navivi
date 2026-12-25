import { expect, it } from "vitest";
import { moveSentence } from "../../../src/features/editor/audio";
import { filesToHear, leavesOverview, longPauses, magicCut } from "../../../src/features/editor/magicCut";
import type { Selection } from "../../../src/features/editor/TimelinePane";
import { emptyTimeline, layout, mergeDraft, placedCues, placedSounds, timelineFromPipeline, type Segment, type Sentence, type Sound, type TimelineData } from "../../../src/features/editor/model";

const clip = (id: string, over: Partial<Segment> = {}): Segment => ({ id, label: id, kind: "custom", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0, ...over });
const sentences: Sentence[] = [["A.", 0, 2], ["B.", 2.3, 4], ["C.", 4.8, 6], ["D.", 7.2, 9]].map(([text, start, end]) => ({ text, start, end }) as Sentence);
const voice = (id: string, on: string, over: Partial<Sound> = {}): Sound => ({ id, path: `${id}.wav`, label: id, track: -1, role: "voice", link: { clip: on, at: 0.5 }, trimIn: 0, length: 9, duration: 9, volume: 1, sentences, ...over });
const own = (id: string, over: Partial<Sound> = {}): Sound => ({ id, path: `${id}.mp4`, label: id, track: 0, role: "clip", follows: true, link: { clip: id, at: 0 }, trimIn: 0, length: 10, duration: 10, volume: 1, ...over });
const cues = (v: string) => sentences.map((s, i) => ({ id: `${v}${i}`, voice: v, start: s.start, end: s.end, text: s.text }));
const film = (segments: Segment[], sounds: Sound[], more: Partial<TimelineData> = {}): TimelineData => ({ ...emptyTimeline(), segments, sounds, subtitles: sounds.filter((s) => s.sentences).flatMap((s) => cues(s.id)), ...more });
const none = new Map();
const cut = (t: TimelineData, scope: Selection = null, silences: Map<string, { start: number; end: number }[]> = none, longer = 0.6, keep = 0.3) => magicCut(t, longPauses(t, scope, longer, silences), keep);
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

it("cuts the picture of an own video with its sound, half of what stays on each side", () => {
  const t = film([clip("a"), clip("b")], [own("a")]);
  expect(filesToHear(t, null).map((s) => s.path)).toEqual(["a.mp4"]);
  const { timeline, saved, cuts } = cut(t, null, quiet);
  expect([+saved.toFixed(2), cuts]).toEqual([2.4, 2]); // not before its first sound, nor after its last
  expect(timeline.segments.map((s) => [+s.trimIn.toFixed(2), +s.trimOut.toFixed(2)])).toEqual([[0, 2.15], [2.85, 5.15], [6.85, 10], [0, 10]]);
  expect(heard(timeline, "a.mp4")).toEqual([[0, 0, 2.15], [2.15, 2.85, 2.3], [4.45, 6.85, 3.15]]);
});

it("knows a sped up and trimmed clip's pauses in seconds of the video", () => {
  const t = film([clip("a", { speed: 2, trimIn: 4, trimOut: 10 })], [own("a")]);
  const { timeline, saved } = cut(t, null, quiet);
  expect(+saved.toFixed(2)).toBe(0.7);
  expect(timeline.segments.map((s) => [+s.trimIn.toFixed(2), +s.trimOut.toFixed(2)])).toEqual([[4, 5.3], [6.7, 10]]);
});

it("leaves a silence with a narration, a title or a subtitle over it", () => {
  const over = (more: Partial<TimelineData>, ...sounds: Sound[]) => cut({ ...film([clip("a"), clip("b")], [own("a"), ...sounds]), ...more }, null, quiet).timeline.segments.map((s) => +s.trimOut.toFixed(2));
  const two = [2.15, 10, 10];
  expect(over({}, voice("v", "a", { link: { clip: "a", at: 5.5 }, length: 1, duration: 1, sentences: undefined }))).toEqual(two);
  expect(over({ texts: [{ id: "t", segmentId: "a", start: 4, end: 8, title: { text: "Hi" }, subtitle: { text: "" } }] as never })).toEqual(two);
  expect(over({ subtitles: [{ id: "s", segmentId: "a", start: 5, end: 7, text: "Hi" }] as never })).toEqual(two);
});

it("cuts an added recording and closes the gaps, its fades at its ends", () => {
  const note: Sound = { id: "n", path: "a.mp4", label: "n", track: 0, start: 3, trimIn: 0, length: 10, duration: 10, volume: 1, fadeIn: 1, fadeOut: 1 };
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
