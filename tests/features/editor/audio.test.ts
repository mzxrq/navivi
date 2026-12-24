import { describe, expect, it } from "vitest";
import {
  duplicateClip, editClip, linkedSounds, linkSound, moveSound, overlappingVoices, patchSound, removeClips, removeSound, resizeClip, setCuesLinked, splitSound, trimSound, unlinkSound, duplicateSound, withVoiceLines,
} from "../../../src/features/editor/audio";
import { emptyTimeline, insertFootage, layout, placedCues, placedSounds, removeTrack, replaceFootage, splitAt, voiceOf, type Segment, type Sound, type TimelineData } from "../../../src/features/editor/model";

const seg = (id: string, over: Partial<Segment> = {}): Segment => ({ id, label: id, kind: "route", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0, ...over });
const voice = (clip: string, at: number, length: number, over: Partial<Sound> = {}): Sound => ({
  id: `v${clip}`, path: `${clip}.wav`, label: clip, track: -1, role: "voice", link: { clip, at }, trimIn: 0, length, duration: length, volume: 1, ...over,
});
const own = (clip: string, over: Partial<Sound> = {}): Sound => ({
  id: `o${clip}`, path: `${clip}.mp4`, label: clip, track: 0, role: "clip", follows: true, link: { clip, at: 0 }, trimIn: 0, length: 10, duration: 10, volume: 0.5, ...over,
});
const free = (start: number, length: number, over: Partial<Sound> = {}): Sound => ({ ...voice("x", 0, length), id: "free", link: undefined, start, ...over });
// a 0-10, b 10-22.5 (its voice makes it longer), c 22.5-32.5
const start = (sounds: Sound[] = []): TimelineData => ({
  ...emptyTimeline(),
  segments: [seg("a"), seg("b"), seg("c")],
  sounds: [voice("b", 2, 10), ...sounds],
  subtitles: [{ id: "one", voice: "vb", start: 0, end: 4, text: "one" }, { id: "two", voice: "vb", start: 5, end: 9, text: "two" }, { id: "still", segmentId: "c", start: 1, end: 2, text: "still" }],
});
const clips = (t: TimelineData) => layout(t).placed.map((p) => [p.seg.label, p.start, p.length]);
const sound = (t: TimelineData, id: string) => placedSounds(t, layout(t).placed).find((s) => s.id === id)!;
const heard = (t: TimelineData, id: string) => (({ globalStart, trimIn, length }) => [globalStart, trimIn, length])(sound(t, id));
const words = (t: TimelineData) => placedCues(t, layout(t).placed).map((c) => [c.text, c.globalStart, c.globalEnd]);
const said = [["one", 12, 16], ["two", 17, 21], ["still", 23.5, 24.5]];

describe("the overview's voice that the render starts on the intro", () => {
  const t: TimelineData = { ...start(), segments: [seg("a", { kind: "intro" }), seg("b", { kind: "overview" }), seg("c")], sounds: [free(0.5, 15, { path: "assets/audio/00_overview_narration.wav", voiceStart: 0.5 })], subtitles: [{ id: "s", voice: "free", start: 0, end: 4, text: "one" }] };
  const ids = (x: TimelineData, on = ["b"]) => linkedSounds(x, on).map((s) => s.id);

  it("counts as the overview's, also in a project that does not say where the render put it", () => {
    expect(ids(t)).toEqual(["free"]);
    expect(ids({ ...t, sounds: [{ ...t.sounds![0], voiceStart: undefined }] })).toEqual(["free"]);
    expect(ids(t, ["a", "c"])).toEqual([]);
  });

  it("goes with it or stays where it is", () => {
    expect(removeClips(t, ["b"], "delete")).toMatchObject({ sounds: [], subtitles: [] });
    const kept = removeClips(t, ["b"], "keep");
    expect(heard(kept, "free")).toEqual([0.5, 0, 15]);
    expect(kept.subtitles).toHaveLength(1);
    expect(kept.sounds![0].voiceStart).toBeUndefined(); // so a new render leaves it where it is
  });

  it("is the user's own once they moved it", () => {
    expect(ids(moveSound(t, "free", 4))).toEqual([]);
  });
});

describe("editing a voice leaves the clips alone", () => {
  const t = start();
  it.each<[string, () => TimelineData]>([
    ["moving", () => moveSound(t, "vb", 25)],
    ["moving it before its clip", () => moveSound(t, "vb", 7)],
    ["trimming its start", () => trimSound(t, "vb", "start", 15)],
    ["trimming its end", () => trimSound(t, "vb", "end", 14)],
    ["splitting", () => splitSound(t, "vb", 16)!],
    ["unlinking", () => unlinkSound(t, "vb")],
    ["linking it to a clip it is longer than", () => linkSound(unlinkSound(moveSound(t, "vb", 25), "vb"), "vb")],
    ["duplicating", () => duplicateSound(t, "vb")!.timeline],
    ["removing", () => removeSound(t, "vb")],
  ])("%s", (_name, edit) => {
    const after = edit();
    expect(after).not.toBe(t);
    expect(clips(after)).toEqual(clips(t));
  });
});

describe("a linked voice", () => {
  const swap = (t: TimelineData): TimelineData => ({ ...t, segments: [t.segments[1], t.segments[0], t.segments[2]] });

  it("goes with its clip when clips are reordered or an earlier one gets shorter; an unlinked one stays", () => {
    const t = start([free(27, 3)]);
    expect([heard(swap(t), "vb")[0], heard(swap(t), "free")[0]]).toEqual([2, 27]);
    const shorter = editClip(t, "a", { trimOut: 4 });
    expect([heard(shorter, "vb")[0], heard(shorter, "free")[0]]).toEqual([6, 27]);
    expect(words(shorter)[0]).toEqual(["one", 6, 10]);
  });

  it("may start before its clip, but not before the video", () => {
    const t = moveSound(start(), "vb", 7);
    expect(voiceOf(t, "b")!.link).toEqual({ clip: "b", at: -3 });
    expect(heard(t, "vb")[0]).toBe(7);
    expect(heard(swap(t), "vb")).toEqual([0, 0, 10]);
    expect(heard(moveSound(t, "vb", -5), "vb")[0]).toBe(0);
  });

  it("may run past its clip and past the last one", () => {
    expect(heard(moveSound(start(), "vb", 30), "vb")).toEqual([30, 0, 10]);
  });

  it("takes its subtitles along; one on a clip stays", () => {
    expect(words(moveSound(start(), "vb", 14))).toEqual([["one", 14, 18], ["two", 19, 23], ["still", 23.5, 24.5]]);
  });

  it("is unlinked and linked where it is", () => {
    const loose = unlinkSound(start(), "vb");
    expect(loose.sounds![0]).toMatchObject({ start: 12 });
    expect(loose.sounds![0].link).toBeUndefined();
    const other = linkSound(moveSound(loose, "vb", 25), "vb");
    expect(other.sounds![0]).toMatchObject({ link: { clip: "c", at: 2.5 } });
    expect(other.sounds![0].start).toBeUndefined();
  });
});

describe("trimming and splitting", () => {
  it("cuts the file, not the words that are left", () => {
    expect(heard(trimSound(start(), "vb", "start", 15), "vb")).toEqual([15, 3, 7]);
    expect(heard(trimSound(start(), "vb", "end", 14), "vb")).toEqual([12, 0, 2]);
    expect(words(trimSound(start(), "vb", "start", 16.5))).toEqual([["two", 17, 21], ["still", 23.5, 24.5]]);
  });

  it("stays inside the file and leaves something to hear", () => {
    const cut = trimSound(trimSound(start(), "vb", "start", 15), "vb", "end", 18);
    expect(heard(trimSound(cut, "vb", "start", 0), "vb")).toEqual([12, 0, 6]);
    expect(heard(trimSound(cut, "vb", "end", 99), "vb")).toEqual([15, 3, 7]);
    expect(heard(trimSound(cut, "vb", "start", 99), "vb")[2]).toBeCloseTo(0.3);
  });

  it("a voice split in two plays on as one, each subtitle on the part that says it", () => {
    const t = splitSound(start(), "vb", 16.5)!;
    const tail = t.sounds![1].id;
    expect([heard(t, "vb"), heard(t, tail)]).toEqual([[12, 0, 4.5], [16.5, 4.5, 5.5]]);
    expect(t.subtitles.map((c) => c.voice)).toEqual(["vb", tail, undefined]);
    expect(words(t)).toEqual(said);
    expect(words(moveSound(t, tail, 18))).toEqual([["one", 12, 16], ["two", 18.5, 22.5], ["still", 23.5, 24.5]]);
    expect(splitSound(start(), "vb", 12.1)).toBeNull();
    expect(splitSound(start(), "nope", 15)).toBeNull();
  });

  it("a removed voice leaves its subtitles in the video", () => {
    const t = removeSound(start(), "vb");
    expect(t.sounds).toEqual([]);
    expect(words(t)).toEqual(said);
  });
});

describe("a clip's length", () => {
  it("typed trim or speed makes it as long as its picture, also under a longer voice", () => {
    for (const [speed, length] of [[2, 5], [0.5, 20]]) {
      const t = editClip(start(), "b", { speed });
      expect(clips(t)[1]).toEqual(["b", 10, length]);
      expect(heard(t, "vb")).toEqual([12, 0, 10]);
    }
    expect(clips(editClip(start(), "b", { trimIn: 1, trimOut: 4 }))[1]).toEqual(["b", 10, 3]);
  });

  it("dragging the end follows the pointer, first through the frozen picture", () => {
    const at = (dt: number) => {
      const t = resizeClip(start(), "b", "out", dt);
      return [layout(t).placed[1].length, t.segments[1].trimOut];
    };
    expect([at(-1), at(-2.5), at(-4), at(-99)]).toEqual([[11.5, 10], [10, 10], [8.5, 8.5], [0.5, 0.5]]);
    expect(at(3)).toEqual([12.5, 10]); // no more picture to show
  });

  it("dragging the end out shows more of the picture, at the clip's speed", () => {
    const t = { ...start(), segments: [seg("a", { trimOut: 4, speed: 2 }), seg("b"), seg("c")] };
    expect(resizeClip(t, "a", "out", 1).segments[0]).toMatchObject({ trimOut: 6 });
    expect(layout(resizeClip(t, "a", "out", 9)).placed[0].length).toBe(5);
  });

  it("dragging the start trims the picture there", () => {
    const t = resizeClip(start(), "b", "in", 2);
    expect(t.segments[1]).toMatchObject({ trimIn: 2, trimOut: 10 });
    expect(layout(t).placed[1].length).toBe(10.5);
    expect(resizeClip(t, "b", "in", -5).segments[1].trimIn).toBe(0);
    expect(layout(resizeClip(t, "b", "in", -5)).placed[1].length).toBe(12.5);
  });
});

describe("a clip's own sound", () => {
  const t = start([own("c")]);

  it("stays in step with its picture", () => {
    expect(heard(editClip(t, "c", { trimIn: 2, trimOut: 8, speed: 2 }), "oc")).toEqual([22.5, 2, 3]);
    expect(sound(editClip(t, "c", { speed: 2 }), "oc").speed).toBe(2);
    expect(heard(resizeClip(t, "c", "in", 3), "oc")).toEqual([22.5, 3, 7]);
  });

  it.each<[string, (x: TimelineData) => TimelineData, number[]]>([
    ["moved", (x) => moveSound(x, "oc", 24), [24, 0, 10]],
    ["trimmed", (x) => trimSound(x, "oc", "end", 30), [22.5, 0, 7.5]],
    ["unlinked", (x) => unlinkSound(x, "oc"), [22.5, 0, 10]],
  ])("no longer follows once it is %s", (_name, edit, want) => {
    const edited = edit(t);
    expect(heard(edited, "oc")).toEqual(want);
    expect(heard(editClip(edited, "c", { trimIn: 1, trimOut: 3 }), "oc")).toEqual(want);
  });

  it("is cut with its clip, each part with its own part", () => {
    const cut = splitAt(t, 26.5)!;
    const parts = placedSounds(cut, layout(cut).placed).filter((s) => s.role === "clip");
    expect(parts.map((s) => [s.globalStart, s.trimIn, s.length, s.volume])).toEqual([[22.5, 0, 4, 0.5], [26.5, 4, 6, 0.5]]);
    expect(new Set(parts.map((s) => s.id)).size).toBe(2);
  });

  it("comes with added footage that has sound, on a layer that is free then", () => {
    const clip = { rel: "mine.mp4", duration: 4, name: "mine" };
    const silent = insertFootage(start(), 1, clip);
    expect(silent.sounds).toEqual(start().sounds);
    const loud = insertFootage(start([{ ...free(11, 2), role: undefined, track: 0 }]), 1, { ...clip, sound: true });
    const added = loud.sounds!.slice(-1)[0];
    expect(added).toMatchObject({ path: "mine.mp4", role: "clip", follows: true, link: { clip: loud.segments[1].id, at: 0 }, track: 1, volume: 1 });
    expect(heard(loud, added.id)).toEqual([10, 0, 4]);
  });

  it("is replaced with the picture; the narration is not touched", () => {
    const both = start([own("b")]);
    const muted = replaceFootage(both, "b", { rel: "mine.mp4", duration: 4, name: "mine" });
    expect(muted.sounds!.map((s) => s.path)).toEqual(["b.wav"]);
    const loud = replaceFootage(both, "b", { rel: "mine.mp4", duration: 4, name: "mine", sound: true });
    expect(loud.sounds!.map((s) => [s.path, s.volume])).toEqual([["b.wav", 1], ["mine.mp4", 0.5]]);
    expect([clips(loud), words(loud)]).toEqual([clips(both), said]);
  });

  it("is copied with its clip; the voice is not", () => {
    const copy = duplicateClip(start([own("b")]), "b")!;
    expect(copy.timeline.segments.map((s) => s.label)).toEqual(["a", "b", "b", "c"]);
    expect(copy.timeline.sounds!.filter((s) => s.link?.clip === copy.id).map((s) => s.path)).toEqual(["b.mp4"]);
  });
});

describe("cutting a clip", () => {
  it("keeps the voice on the first part, every length and every subtitle", () => {
    const t = splitAt(start(), 15)!;
    expect(clips(t)).toEqual([["a", 0, 10], ["b", 10, 5], ["b", 15, 7.5], ["c", 22.5, 10]]);
    expect(voiceOf(t, "b")).toMatchObject({ path: "b.wav", link: { clip: "b", at: 2 } });
    expect(voiceOf(t, t.segments[2].id)).toBeUndefined();
    expect(words(t)).toEqual(said);
  });

  it("audio that starts after the cut goes to the second part", () => {
    const t = splitAt(start([{ ...own("b"), follows: undefined, link: { clip: "b", at: 8 } }]), 15)!;
    expect(t.sounds![1].link).toEqual({ clip: t.segments[2].id, at: 3 });
  });
});

describe("deleting clips", () => {
  const t = start([own("b"), free(27, 3), voice("c", 1, 4)]);

  it("knows what is linked to them", () => {
    expect(linkedSounds(t, ["b"]).map((s) => s.id)).toEqual(["vb", "ob"]);
    expect(linkedSounds(t, ["a"])).toEqual([]);
    expect(linkedSounds(t, ["a", "b", "c"]).map((s) => s.id)).toEqual(["vb", "ob", "vc"]);
  });

  it.each([[["b"]], [["a", "b"]], [["a", "b", "c"]]])("%s: kept audio stays at its second, unlinked, with its subtitles", (ids) => {
    const kept = removeClips(t, ids, "keep");
    expect(kept.segments.map((s) => s.id)).toEqual(["a", "b", "c"].filter((x) => !ids.includes(x)));
    expect(heard(kept, "vb")).toEqual([12, 0, 10]);
    expect(heard(kept, "ob")).toEqual([10, 0, 10]);
    expect(kept.sounds!.filter((s) => s.link).map((s) => s.link!.clip)).toEqual(ids.includes("c") ? [] : ["c"]);
    expect(kept.subtitles.map((c) => c.id)).toEqual(ids.includes("c") ? ["one", "two"] : ["one", "two", "still"]);
    expect(kept.subtitles[0]).toEqual(t.subtitles[0]);
  });

  it("deleting both takes linked audio and its subtitles, never unlinked audio", () => {
    const gone = removeClips(t, ["b"], "delete");
    expect(gone.sounds!.map((s) => s.id)).toEqual(["free", "vc"]);
    expect(gone.subtitles.map((c) => c.id)).toEqual(["still"]);
    expect(heard(gone, "free")[0]).toBe(27);
    expect(heard(gone, "vc")[0]).toBe(11);
  });

  it("the first part of a cut clip can go without its voice, or with it", () => {
    const cut = splitAt(start(), 15)!;
    expect(linkedSounds(cut, [cut.segments[2].id])).toEqual([]);
    expect(clips(removeClips(cut, [cut.segments[2].id], "delete"))).toEqual([["a", 0, 10], ["b", 10, 5], ["c", 15, 10]]);
    const kept = removeClips(cut, ["b"], "keep");
    expect(heard(kept, "vb")).toEqual([12, 0, 10]);
    expect(kept.segments[1].cont).toBeUndefined();
    expect(removeClips(cut, ["b"], "delete").sounds).toEqual([]);
  });
});

describe("overlapping voices", () => {
  const marked = (...sounds: Sound[]) => {
    const t = { ...start(), segments: start().segments.map((s) => ({ ...s, ownLength: true as const })), sounds };
    return [...overlappingVoices(placedSounds(t, layout(t).placed))];
  };
  it("marks the earlier one only; touching, muted and other sounds are fine", () => {
    expect(marked(voice("a", 0, 11), voice("b", 0, 5))).toEqual(["va"]);
    expect(marked(voice("a", 0, 10), voice("b", 0, 5))).toEqual([]);
    expect(marked(voice("a", 0, 11, { muted: true }), voice("b", 0, 5))).toEqual([]);
    expect(marked(voice("a", 0, 11), own("b"))).toEqual([]);
  });
});

describe("linking subtitles", () => {
  it("a subtitle changes between its voice and its clip without moving", () => {
    const loose = setCuesLinked(start(), ["one", "two"], false);
    expect(loose.subtitles.map((c) => [c.voice, c.segmentId])).toEqual([[undefined, "b"], [undefined, "b"], [undefined, "c"]]);
    expect(words(loose)).toEqual(said);
    expect(words(moveSound(loose, "vb", 20))).toEqual(said);
    const tied = setCuesLinked(loose, ["one", "still"], true);
    expect(tied.subtitles.map((c) => c.voice)).toEqual(["vb", undefined, undefined]); // nobody speaks over the last one
    expect(words(tied)).toEqual(said);
  });
});

describe("a voice that starts before the video does", () => {
  // Its clip's 2 s head start is lost with the clip before it: it plays from 0.
  const t = removeClips({ ...start(), segments: [seg("a"), seg("b")], sounds: [voice("b", -2, 10)] }, ["a"], "delete");

  it("goes where it is put", () => {
    expect(heard(t, "vb")).toEqual([0, 0, 10]);
    expect(heard(moveSound(t, "vb", 3), "vb")[0]).toBe(3);
    expect(placedSounds(splitSound(t, "vb", 3)!, layout(t).placed).map((s) => [s.globalStart, s.trimIn, s.length])).toEqual([[0, 0, 3], [3, 3, 7]]);
    const twice = duplicateSound(t, "vb")!;
    expect(heard(twice.timeline, twice.sound.id)[0]).toBe(10);
  });
});

describe("a clip's whole picture at its own speed", () => {
  const made = (over: Partial<Segment> = {}): TimelineData => ({ ...start(), segments: [seg("a"), seg("b", { gen: JSON.stringify([2, [], [], 10]), ...over }), seg("c")] });
  const back = (t: TimelineData) => clips(editClip(editClip(t, "b", { trimIn: 3, speed: 2 }), "b", { trimIn: 0, trimOut: 10, speed: undefined }));

  it("is as long as the render made it again, for its voice", () => {
    expect(back(made())).toEqual(clips(made()));
    expect(clips(editClip(made(), "b", { speed: 2 }))[1]).toEqual(["b", 10, 5]);
  });

  it("does not grow for a voice the user moved", () => {
    expect(back(moveSound(made(), "vb", 25))[1]).toEqual(["b", 10, 10]);
  });
});

it("a video's own sound on another lane is still cut with its video", () => {
  const t = start([own("a")]);
  const other = patchSound(moveSound(t, "oa", 0), "oa", { track: 1 });
  expect(heard(editClip(other, "a", { trimOut: 4 }), "oa")).toEqual([0, 0, 4]);
  expect(heard(editClip(moveSound(t, "oa", 1), "a", { trimOut: 4 }), "oa")).toEqual([1, 0, 10]);
});

it("new subtitles of a voice that is there twice go on the first one", () => {
  const { timeline } = duplicateSound(start(), "vb")!;
  const ids = timeline.sounds!.map((s) => s.id);
  const out = withVoiceLines(timeline, ids, [{ start: 0, end: 4, text: "new" }]);
  expect(out.subtitles.find((c) => c.text === "new")!.voice).toBe("vb");
});

it("a voice deleted with its lane leaves its subtitles in the video", () => {
  const t = { ...patchSound(start(), "vb", { track: 1 }), layers: { audio: 2 } };
  const out = removeTrack(t, "audio:1");
  expect(out.sounds).toEqual([]);
  expect(words(out)).toEqual(words(removeSound(t, "vb")));
  expect(words(out)).toHaveLength(3);
});
