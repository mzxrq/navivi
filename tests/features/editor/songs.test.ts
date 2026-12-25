import { describe, expect, it } from "vitest";
import { addSong, duplicateSound, moveSound, playFrom, removeSound, splitSound, trimSound } from "../../../src/features/editor/audio";
import {
  emptyTimeline, freeTrack, layout, mergeDraft, mergeRender, placedSounds, removeTrack, songsFromBed, timelineFromEditorState, toggleLane, toManifest, trackItemCount, userEdit,
  type Segment, type Sound, type TimelineData,
} from "../../../src/features/editor/model";

const seg = (id: string, length = 10, over: Partial<Segment> = {}): Segment => ({ id, label: id, kind: "route", video: `${id}.mp4`, videoDuration: length, trimIn: 0, trimOut: length, fadeIntoNext: 0, ...over });
const song = (id: string, start: number, length: number, over: Partial<Sound> = {}): Sound => ({ id, path: `${id}.mp3`, label: id, track: -2, role: "music", start, trimIn: 0, length, duration: 6, volume: 0.25, duck: true, ...over });
const video = (sounds: Sound[] = [], length = 30): TimelineData => ({ ...emptyTimeline(), segments: [seg("a", length)], ...(sounds.length ? { sounds } : {}) });
const file = (name: string, duration = 6) => ({ rel: `${name}.mp3`, name, duration });
const songs = (t: TimelineData) =>
  placedSounds(t, layout(t).placed).filter((s) => s.role === "music").sort((a, b) => a.globalStart - b.globalStart).map((s) => [s.label, s.globalStart, s.globalStart + s.length]);
const find = (t: TimelineData, id: string) => t.sounds!.find((s) => s.id === id)!;

describe("a project with music from before", () => {
  const bed = { path: "m.mp3", label: "m", duration: 6, volume: 0.25, duck: true, credit: "by M" };

  it("has one song to the end of the video", () => {
    expect(songsFromBed(bed)).toEqual([{ id: expect.any(String), path: "m.mp3", label: "m", track: -2, role: "music", start: 0, trimIn: 0, length: 6, duration: 6, volume: 0.25, duck: true, credit: "by M", toEnd: true }]);
  });

  it("plays on at a cut also when the length of its file is not known", () => {
    const parts = [{ start: 0, end: 10, volume: 0.5 }, { start: 10, end: 20, volume: 0.1 }];
    expect(songsFromBed({ ...bed, duration: undefined, parts }).map((s) => s.trimIn)).toEqual([0, 10]);
  });

  it("has a song for each part, playing on where the one before stopped; a silent one is muted", () => {
    const parts = [{ id: "1", start: 0, end: 8, volume: 0.5 }, { id: "2", start: 8, end: 14, volume: 0 }, { id: "3", start: 14, end: 20, volume: 0.1 }];
    const made = songsFromBed({ ...bed, parts });
    expect(made.map((s) => [s.start, s.trimIn, s.length, s.volume, s.muted, s.toEnd])).toEqual([[0, 0, 8, 0.5, undefined, undefined], [8, 2, 6, 0.25, true, undefined], [14, 2, 6, 0.1, undefined, true]]);
    expect(songs(video(made))).toEqual([["m", 0, 8], ["m", 8, 14], ["m", 14, 30]]);
  });

  it.each([1, 2])("opens as songs from a file of version %i, and stays the same when saved and opened again", (version) => {
    const raw = { editor: { version, segments: [seg("a")], subtitles: [], texts: [], music: bed, off: ["music"] } };
    const t = timelineFromEditorState(raw)!;
    expect(t).not.toHaveProperty("music");
    expect(t.sounds).toMatchObject([{ role: "music", path: "m.mp3" }]);
    expect(timelineFromEditorState(toManifest("p", t))).toEqual(t);
  });
});

describe("adding a song", () => {
  const add = (t: TimelineData, name: string, time: number) => addSong(t, file(name), time).timeline;

  it("the first covers the whole video wherever the playhead is, and goes on doing so when the video gets longer", () => {
    const t = add(video(), "a", 12);
    expect(songs(t)).toEqual([["a", 0, 30]]);
    expect(songs({ ...t, segments: [seg("a", 40)] })).toEqual([["a", 0, 40]]);
    expect(t.sounds![0]).toMatchObject({ volume: 0.25, duck: true });
  });

  it("another starts at the playhead, ends the one playing there and goes on to the next one or the end", () => {
    const two = add(add(video(), "a", 0), "b", 20);
    expect(songs(two)).toEqual([["a", 0, 20], ["b", 20, 30]]);
    const three = add(two, "c", 10);
    expect(songs(three)).toEqual([["a", 0, 10], ["c", 10, 20], ["b", 20, 30]]);
    expect(songs({ ...three, segments: [seg("a", 40)] })).toEqual([["a", 0, 10], ["c", 10, 20], ["b", 20, 40]]);
  });

  it("replaces the song that starts there, with its volume and its dip", () => {
    const t = add(video([song("a", 0, 10, { volume: 0.6, duck: false }), song("b", 12, 8)]), "c", 0.1);
    expect(songs(t)).toEqual([["c", 0, 12], ["b", 12, 20]]);
    expect(t.sounds!.find((s) => s.label === "c")).toMatchObject({ volume: 0.6, duck: false });
    expect(songs(add(t, "d", 11.9))).toEqual([["c", 0, 12], ["d", 12, 30]]);
  });

  it("goes into a gap, and at the end of the video replaces the first one", () => {
    const t = video([song("a", 0, 5), song("b", 20, 10)]);
    expect(songs(add(t, "c", 8))).toEqual([["a", 0, 5], ["c", 8, 20], ["b", 20, 30]]);
    expect(songs(add(t, "c", 30))).toEqual([["c", 0, 20], ["b", 20, 30]]);
  });

  it("brings a deleted Music lane back without the songs it had", () => {
    const t = add(removeTrack(video([song("a", 0, 10)]), "music"), "b", 15);
    expect([songs(t), t.hidden]).toEqual([[["b", 0, 30]], []]);
  });

  it("does not inherit being silent", () => {
    expect(add(video([song("a", 0, 10, { muted: true })]), "c", 0).sounds![0].muted).toBeUndefined();
  });
});

describe("editing a song", () => {
  const t = video([song("a", 0, 10), song("b", 14, 16, { toEnd: true })]);

  it("one to the end of the video goes on to it from its new start, until its end is changed", () => {
    const moved = moveSound(t, "b", 16);
    expect(songs({ ...moved, segments: [seg("a", 40)] })[1]).toEqual(["b", 16, 40]);
    const ended = trimSound(moved, "b", "end", 25);
    expect(find(ended, "b").toEnd).toBeUndefined();
    expect(songs({ ...ended, segments: [seg("a", 40)] })[1]).toEqual(["b", 16, 25]);
  });

  it("repeats, so it can be longer than its file and start anywhere in it", () => {
    expect(songs(trimSound(t, "a", "end", 13))[0]).toEqual(["a", 0, 13]);
    expect(songs(trimSound(t, "a", "end", 20))[0]).toEqual(["a", 0, 14]); // the next song is there
    const early = trimSound(t, "b", "start", 12);
    expect([songs(early)[1], find(early, "b").trimIn, find(early, "b").toEnd]).toEqual([["b", 12, 30], 4, true]);
    expect(songs(trimSound(t, "b", "start", 5))[1]).toEqual(["b", 10, 30]); // the song before is there
    expect(find(trimSound(t, "a", "start", 7), "a")).toMatchObject({ start: 7, trimIn: 1, length: 3 });
    expect(find(playFrom(t, "a", 5), "a")).toMatchObject({ trimIn: 5, length: 10 });
    expect(find(playFrom(t, "b", 5), "b").toEnd).toBe(true);
  });

  it("is cut in two that play on as one; the second one runs to the end", () => {
    const cut = splitSound(t, "b", 22)!;
    expect(songs(cut)).toEqual([["a", 0, 10], ["b", 14, 22], ["b", 22, 30]]);
    const [first, second] = cut.sounds!.filter((s) => s.label === "b");
    expect([first.toEnd, second.toEnd, second.trimIn]).toEqual([undefined, true, 2]);
  });

  it("is copied only into the room after it", () => {
    expect(songs(duplicateSound(t, "a")!.timeline)).toEqual([["a", 0, 10], ["a", 10, 14], ["b", 14, 30]]);
    expect(duplicateSound(t, "b")).toBeNull();
  });

  it("is really gone when removed, and never counts as made by the render", () => {
    const less = userEdit(t, removeSound(t, "a"));
    expect(songs(less)).toEqual([["b", 14, 30]]);
    expect(less.removed).toEqual([]);
  });
});

describe("a song among the other sounds", () => {
  const voice: Sound = { id: "v", path: "a.wav", label: "a", track: -1, role: "voice", link: { clip: "a", at: 1 }, trimIn: 0, length: 5, duration: 5, volume: 1 };
  const t = video([voice, song("a", 0, 10, { trimIn: 2 }), song("b", 12, 18, { toEnd: true, duck: false })]);

  it("has a lane of its own", () => {
    expect([trackItemCount(t, "music"), trackItemCount(t, "voice")]).toEqual([2, 1]);
    expect(freeTrack(t, 20, 5, -1)).toBe(-1);
  });

  it("is exported as music, without the muted ones or a lane that is off", () => {
    const out = (x: TimelineData) => toManifest("p", x) as any;
    expect(out(t).music).toEqual([{ path: "a.mp3", start: 0, trimIn: 2, length: 10, volume: 0.25, duck: true }, { path: "b.mp3", start: 12, trimIn: 0, volume: 0.25 }]);
    expect(out(t).sounds.map((s: any) => s.path)).toEqual(["a.wav"]);
    expect(out({ ...t, sounds: t.sounds!.map((s) => (s.id === "a" ? { ...s, muted: true } : s)) }).music).toHaveLength(1);
    expect(out(toggleLane(t, "music")).music).toBeNull();
  });

  it.each([true, undefined])("stays, once, when a render or a draft arrives (edited: %s)", (customized) => {
    const prev = { ...t, segments: [seg("a", 10), seg("b", 20)], ...(customized ? { customized } : {}) };
    const next: TimelineData = { ...emptyTimeline(), segments: [seg("n", 14, { video: "a.mp4" }), seg("m", 20, { video: "b.mp4" })] };
    for (const out of [mergeRender(prev, next), mergeDraft(prev, next)]) expect(songs(out)).toEqual([["a", 0, 10], ["b", 12, 34]]);
  });
});
