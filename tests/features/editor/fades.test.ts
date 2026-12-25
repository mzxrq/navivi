import { expect, it } from "vitest";
import { duplicateSound, moveSentence, patchSound, partsOf, removeSentence, splitSound } from "../../../src/features/editor/audio";
import { copied, pasted as pasteAt } from "../../../src/features/editor/clipboard";
import { emptyTimeline, fadeAt, heardSounds, layout, mergeDraft, mergeRender, splitAt, timelineFromPipeline, toManifest, type Segment, type Sentence, type Sound, type TimelineData } from "../../../src/features/editor/model";

const clip = (id: string, over: Partial<Segment> = {}): Segment => ({ id, label: id, kind: "custom", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0, ownLength: true, ...over });
const sound = (id: string, over: Partial<Sound> = {}): Sound => ({ id, path: `${id}.wav`, label: id, track: 0, start: 2, trimIn: 0, length: 6, duration: 6, volume: 1, ...over });
const film = (...sounds: Sound[]): TimelineData => ({ ...emptyTimeline(), segments: [clip("a"), clip("b")], sounds });
const heard = (t: TimelineData) => heardSounds(t, layout(t).placed);
/** How loud a file is at a second of the video; 0 when it does not play. */
const loud = (t: TimelineData, time: number, path = "s.wav") => +Math.max(0, ...heard(t).filter((s) => s.path === path && time >= s.globalStart && time < s.globalStart + s.length).map((s) => fadeAt(s, time))).toFixed(3);

it("gets louder over its first seconds and quieter over its last", () => {
  const t = film(sound("s", { fadeIn: 2, fadeOut: 1 }));
  expect([2, 3, 4, 5, 7, 7.5].map((x) => loud(t, x))).toEqual([0, 0.5, 1, 1, 1, 0.5]);
  expect(loud(film(sound("s")), 2)).toBe(1);
});

it("two fades longer than the sound meet inside it", () => {
  const t = film(sound("s", { fadeIn: 5, fadeOut: 5, length: 4 }));
  expect([2, 3, 4, 5].map((x) => loud(t, x))).toEqual([0, 0.5, 1, 0.5]);
});

it("a song to the end fades out at the end of the video, and so does one that is longer than it", () => {
  const song = (over: Partial<Sound>) => film(sound("s", { role: "music", track: -2, start: 0, duration: 30, fadeOut: 4, ...over }));
  for (const t of [song({ toEnd: true }), song({ length: 25 })]) expect([15, 16, 18].map((x) => loud(t, x))).toEqual([1, 1, 0.5]);
  const longer = { ...song({ toEnd: true }), segments: [clip("a"), clip("b"), clip("c")] };
  expect([18, 28].map((x) => loud(longer, x))).toEqual([1, 0.5]);
});

it("fades in seconds of the video, whatever the sound's speed", () => {
  expect(loud(film(sound("s", { fadeIn: 2, speed: 2, length: 3 })), 3)).toBe(0.5);
});

it("the export gets the same times, and nothing for a sound without fades", () => {
  const t = film(sound("s", { fadeIn: 2, fadeOut: 1 }), sound("x"), sound("m", { role: "music", track: -2, start: 0, toEnd: true, fadeOut: 4 }));
  const m = toManifest("p", t) as any;
  expect(m.sounds[0]).toMatchObject({ fadeIn: [2, 2], fadeOut: [7, 1] });
  expect(Object.keys(m.sounds[1])).not.toContain("fadeIn");
  expect(m.music[0]).toMatchObject({ fadeOut: [16, 4] });
  expect(m.music[0]).not.toHaveProperty("fadeIn");
});

it("Split leaves the fade in on the first piece and the fade out on the second", () => {
  const t = splitSound(film(sound("s", { fadeIn: 1, fadeOut: 1 })), "s", 5)!;
  expect(t.sounds!.map((s) => [s.fadeIn, s.fadeOut])).toEqual([[1, undefined], [undefined, 1]]);
  expect([2.5, 4.9, 5, 7.5].map((x) => loud(t, x))).toEqual([0.5, 1, 1, 0.5]);
  const own = splitAt(film(sound("s", { role: "clip", follows: true, start: undefined, link: { clip: "a", at: 0 }, fadeIn: 1, fadeOut: 1 })), 4)!;
  expect(own.sounds!.map((s) => [s.fadeIn, s.fadeOut])).toEqual([[1, undefined], [undefined, 1]]);
});

const abc: Sentence[] = [["A.", 0, 2], ["B.", 2.5, 4.5], ["C.", 5, 7]].map(([text, start, end]) => ({ text, start, end }) as Sentence);
const read = (sentences = abc, seconds = 7) =>
  timelineFromPipeline({
    video_tracks: [{ scene: "legs", clip_name: "02_waypoint_01_A", file_path: "1.mp4", audio_path: "s.wav", audio_offset: 0, sentences, subtitles: sentences.map((s) => ({ ...s })) }],
  }, async (path) => ({ "s.wav": seconds, "1.mp4": 12 })[path]!);
const spoken = async () => {
  const t = mergeDraft(emptyTimeline(), await read());
  return patchSound(t, t.sounds![0].id, { fadeIn: 1, fadeOut: 1 });
};

it("a voice in parts fades only at its very start and end", async () => {
  const t = await spoken();
  const id = t.sounds![0].id;
  const moved = moveSentence(t, id, 1, 2.8);
  expect(partsOf(moved, id)).toHaveLength(3);
  expect([0.5, 1.5, 2.9, 5.1, 6.5].map((x) => loud(moved, x))).toEqual([0.5, 1, 1, 1, 0.5]);
  expect([0.5, 4].map((x) => loud(removeSentence(moved, id, 2), x))).toEqual([0.5, expect.any(Number)]);
  expect(loud(removeSentence(moved, id, 2), 4.9)).toBeLessThan(0.5); // the new end
});

it("a fade can be longer than the voice's first part", async () => {
  const t = await spoken();
  const id = t.sounds![0].id;
  const moved = patchSound(moveSentence(t, id, 1, 2.8), id, { fadeIn: 4 });
  expect([1, 3].map((x) => loud(moved, x))).toEqual([0.25, 0.75]);
});

it("splitting a voice in parts leaves one fade on each half", async () => {
  const t = await spoken();
  const id = t.sounds![0].id;
  const halves = splitSound(moveSentence(t, id, 1, 2.8), id, 4)!;
  expect([0.5, 3.9, 4.1, 5.1, 6.5].map((x) => loud(halves, x))).toEqual([0.5, 1, 1, 1, 0.5]);
});

it("Duplicate, a new recording and a new render keep the fades; one pasted sentence has none", async () => {
  const t = await spoken();
  const id = t.sounds![0].id;
  expect(duplicateSound(t, id)!.sound).toMatchObject({ fadeIn: 1, fadeOut: 1 });
  const longer = abc.map((s) => ({ ...s, end: s.end + 0.2 }));
  for (const next of [mergeDraft(t, await read(longer, 7.4)), mergeRender(t, await read(longer, 7.4))]) expect(next.sounds![0]).toMatchObject({ fadeIn: 1, fadeOut: 1, duration: 7.4 });
  const one = copied(t, { type: "sound", id, sentence: 1 })!;
  const pasted = pasteAt(t, one, 9)!.timeline.sounds!.find((s) => s.only)!;
  expect([pasted.fadeIn, pasted.fadeOut]).toEqual([undefined, undefined]);
});
