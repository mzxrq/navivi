import { describe, expect, it } from "vitest";
import { emptyTimeline, layout, mergeDraft, narrationStart, replaceFootage, splitAt, timelineFromEditorState, timelineFromPipeline, toManifest, type TimelineData, userEdit } from "../../../src/features/editor/model";

type Part = Record<string, unknown>;
const cue = (start: number, end: number, text: string) => ({ start, end, text });
const words = [cue(0, 4, "Walk to the falls."), cue(4, 8, "It is close.")];
const intro = (over: Part = {}): Part => ({ scene: "intro", clip_name: "00_intro", file_path: "00_intro.mp4", video_duration: 6, state: "estimated", texts: [{ kind: "intro", start: 0, end: 6, title: { text: "Falls" }, subtitle: { text: "" } }], ...over });
const walk = (over: Part = {}): Part => ({ scene: "legs", clip_name: "02_waypoint_01_Falls", file_path: "02_waypoint_01_Falls.mp4", video_duration: 8.5, state: "estimated", voice: "estimated", subtitles: words, ...over });
const outro = (over: Part = {}): Part => ({ scene: "outro", clip_name: "99_outro", file_path: "99_outro.mp4", video_duration: 8, state: "estimated", ...over });
const real = { state: "ready", voice: undefined, audio_path: "falls.wav", subtitles: [cue(0, 5, "Walk to the falls."), cue(5, 10, "It is close.")] };

// A file that is there is measured; asking for one that is not is a mistake.
const files: Record<string, number> = { "falls.wav": 10, "02_waypoint_01_Falls.mp4": 10.5, "00_intro.mp4": 6, "99_outro.mp4": 8 };
const read = (parts: Part[]) => {
  const missing = new Set(parts.filter((p) => p.state !== "ready").map((p) => p.file_path));
  return timelineFromPipeline({ video_tracks: parts }, async (path) => {
    if (missing.has(path)) throw new Error(`measured ${path}, which does not exist`);
    return files[path];
  });
};
const first = async () => mergeDraft(emptyTimeline(), await read([intro(), walk(), outro()]));
const arrived = () => read([intro(), walk(real), outro()]);
const texts = (t: TimelineData) => t.subtitles.map((c) => [c.text, c.start, c.end]);
const at = (t: TimelineData, label: string) => layout(t).placed.find((p) => p.seg.label === label)!;
const change = (t: TimelineData, id: string, over: object) => userEdit(t, { ...t, segments: t.segments.map((s) => (s.id === id ? { ...s, ...over } : s)) });

describe("a draft's clips become real", () => {
  it("shows every part before it exists, by its estimated length", async () => {
    const t = await first();
    expect(t.segments.map((s) => [s.label, s.state, s.voice, s.videoDuration])).toEqual([
      ["00_intro", "estimated", undefined, 6], ["02_waypoint_01_Falls", "estimated", "estimated", 8.5], ["99_outro", "estimated", undefined, 8]]);
    expect(t.customized).toBeFalsy();
  });

  it("takes the real length, and later clips move along", async () => {
    const t = await first();
    const out = mergeDraft(t, await arrived());
    expect(out.segments.map((s) => s.id)).toEqual(t.segments.map((s) => s.id));
    expect(out.segments[1]).toMatchObject({ audio: "falls.wav", videoDuration: 10.5, trimOut: 10.5 });
    expect([out.segments[1].state, out.segments[1].voice]).toEqual([undefined, undefined]);
    expect(at(out, "99_outro").start).toBe(16.5);
    expect(texts(out)).toEqual([["Walk to the falls.", 0, 5], ["It is close.", 5, 10]]);
  });

  it("plays a walk from its plan before there is a video", async () => {
    const out = mergeDraft(await first(), await read([intro(), walk({ ...real, state: "live", video_duration: 10.2 }), outro()]));
    expect(out.segments[1]).toMatchObject({ state: "live", videoDuration: 10.2 });
  });

  it("changes nothing when nothing is new", async () => {
    const t = mergeDraft(await first(), await arrived());
    expect(mergeDraft(t, await arrived())).toBe(t);
    expect(mergeDraft(t, emptyTimeline())).toBe(t);
  });

  it("follows the video's order until the user changes something", async () => {
    const t = await first();
    const swapped = await read([walk(), intro(), outro()]);
    expect(mergeDraft(t, swapped).segments[0].label).toBe("02_waypoint_01_Falls");
    expect(mergeDraft(change(t, t.segments[0].id, { volume: 0.5 }), swapped).segments[0].label).toBe("00_intro");
  });
});

describe("the user's edits on a drafted clip", () => {
  it("keeps a trim, a mute, a new place and a color, and a deleted clip stays deleted", async () => {
    const t = await first();
    const [a, b] = t.segments;
    const mine = userEdit(t, { ...t, segments: [{ ...b, trimIn: 1, trimOut: 5, muted: true }, a] });
    const out = mergeDraft(mine, await arrived());
    expect(out.segments.map((s) => s.id)).toEqual([b.id, a.id]);
    expect(out.segments[0]).toMatchObject({ trimIn: 1, trimOut: 5, muted: true });
  });

  it("keeps a split: the last piece runs to the real end", async () => {
    const t = await first();
    const b = t.segments[1];
    const mine = userEdit(t, { ...t, segments: [t.segments[0], { ...b, trimOut: 4 }, { ...b, id: "rest", cont: true, trimIn: 4 }, t.segments[2]] });
    const out = mergeDraft(mine, await arrived());
    expect(out.segments.slice(1, 3).map((s) => [s.trimIn, s.trimOut, !!s.audio])).toEqual([[0, 4, true], [4, 10.5, false]]);
  });

  it("keeps titles, pictures and sounds on their clip, and the music", async () => {
    const t = await first();
    const id = t.segments[2].id;
    const mine = userEdit(t, {
      ...t,
      texts: [...t.texts, { id: "x", segmentId: id, start: 1, end: 3, title: { text: "Bye" }, subtitle: { text: "" } }],
      overlays: [{ id: "o", segmentId: id, path: "sticker.png", start: 1, end: 2, x: 0, y: 0, width: 9, height: 9 }],
      sounds: [{ id: "s", path: "bell.mp3", start: 15.5, trimIn: 0, length: 1, volume: 1, track: 1, label: "bell", duration: 1 }],
      music: { path: "bed.mp3", volume: 0.2 },
    } as TimelineData);
    const out = mergeDraft(mine, await arrived());
    expect(out.texts.find((x) => x.title.text === "Bye")).toMatchObject({ segmentId: id, start: 1, end: 3 });
    expect(out.overlays).toMatchObject([{ id: "o", segmentId: id, start: 1 }]);
    expect(out.sounds![0].start).toBe(17.5); // one second into the outro, as before
    expect(out.music).toEqual({ path: "bed.mp3", volume: 0.2 });
  });

  it("keeps a replaced picture, which takes the voice's real length", async () => {
    const t = await first();
    const mine = userEdit(t, replaceFootage(t, t.segments[1].id, { rel: "mine.mp4", duration: 60, name: "mine" }));
    const out = mergeDraft(mine, await arrived());
    expect(out.segments[1]).toMatchObject({ video: "mine.mp4", audio: "falls.wav", heldLength: 10.5, trimOut: 10.5 });
    expect(at(out, "99_outro").start).toBe(16.5);
  });

  it("keeps subtitles the user changed, at the real times", async () => {
    const t = await first();
    const mine = userEdit(t, { ...t, subtitles: t.subtitles.map((c, i) => (i ? c : { ...c, text: "Off to the falls!" })) });
    expect(texts(mergeDraft(mine, await arrived()))).toEqual([["Off to the falls!", 0, 5], ["It is close.", 5, 10]]);
  });

  it("a subtitle the user moved or deleted stays so", async () => {
    const t = await first();
    const mine = userEdit(t, { ...t, subtitles: [{ ...t.subtitles[1], start: 2, end: 4 }] });
    expect(texts(mergeDraft(mine, await arrived()))).toEqual([["It is close.", 2.5, 5]]);
  });

  const card = (path: string) => [{ kind: "place", start: 0, end: 10.5, title: { text: "Falls" }, subtitle: { text: "" }, picture: { path } }];
  it("a finished clip whose title picture has another name keeps its edits", async () => {
    const with_ = async (path: string) => read([intro(), walk({ ...real, texts: card(path) }), outro()]);
    const t = mergeDraft(emptyTimeline(), await with_("old.png"));
    const mine = userEdit(t, { ...t, subtitles: t.subtitles.map((c, i) => (i ? c : { ...c, text: "Off to the falls!" })) });
    const out = mergeDraft(mine, await with_("new.png"));
    expect(texts(out)).toEqual([["Off to the falls!", 0, 5], ["It is close.", 5, 10]]);
    expect(out.texts.find((x) => x.kind === "place")!.picture).toEqual({ path: "new.png" });
  });

  it("so does one that was cut in two", async () => {
    const with_ = async (path: string) => read([intro(), walk({ ...real, texts: card(path) }), outro()]);
    const t = mergeDraft(emptyTimeline(), await with_("old.png"));
    const cut = splitAt(t, 11)!;
    const mine = userEdit(t, { ...cut, subtitles: cut.subtitles.map((c) => ({ ...c, text: `${c.text}!` })) });
    expect(mergeDraft(mine, await with_("new.png")).subtitles).toEqual(mine.subtitles);
  });

  it("a title the user shortened stays short", async () => {
    const t = await first();
    const mine = userEdit(t, { ...t, texts: t.texts.map((x) => ({ ...x, end: 3 })) });
    const longer = await read([intro({ video_duration: 9, texts: [{ kind: "intro", start: 0, end: 9, title: { text: "Falls" }, subtitle: { text: "" } }] }), walk(), outro()]);
    expect(mergeDraft(mine, longer).texts[0].end).toBe(3);
  });

  it("a new script brings its own subtitles", async () => {
    const t = await first();
    const mine = userEdit(t, { ...t, subtitles: t.subtitles.map((c) => ({ ...c, text: "mine" })) });
    const out = mergeDraft(mine, await read([intro(), walk({ ...real, subtitles: [cue(0, 9, "Another way.")] }), outro()]));
    expect(texts(out)).toEqual([["Another way.", 0, 9]]);
  });

  it("keeps a title the user rewrote", async () => {
    const t = await first();
    const mine = userEdit(t, { ...t, texts: t.texts.map((x) => ({ ...x, title: { text: "My day" } })) });
    const longer = await read([intro({ video_duration: 9, texts: [{ kind: "intro", start: 0, end: 9, title: { text: "Falls" }, subtitle: { text: "" } }] }), walk(), outro()]);
    expect(mergeDraft(mine, longer).texts).toMatchObject([{ title: { text: "My day" }, end: 9 }]);
  });

  it("a voice that starts before its clip keeps doing so", async () => {
    const early = (over: Part = {}) => walk({ ...real, state: "estimated", audio_start: 5, ...over });
    const t = mergeDraft(emptyTimeline(), await read([intro(), early(), outro()]));
    const out = mergeDraft(t, await read([intro({ video_duration: 8 }), early({ audio_start: 7 }), outro()]));
    expect(narrationStart(at(out, "02_waypoint_01_Falls"))).toBe(7);
    const moved = change(t, t.segments[1].id, { audioStart: 6 });
    expect(narrationStart(at(mergeDraft(moved, await read([intro({ video_duration: 8 }), early({ audio_start: 7 }), outro()])), "02_waypoint_01_Falls"))).toBe(8);
  });
});

it("a half-made timeline is the same after saving and opening", async () => {
  const t = await first();
  const back = timelineFromEditorState(JSON.parse(JSON.stringify(toManifest("p", t))))!;
  expect(back.segments.map((s) => [s.state, s.voice])).toEqual(t.segments.map((s) => [s.state, s.voice]));
  expect(mergeDraft(back, await read([intro(), walk(), outro()]))).toBe(back);
});

describe("what the final review found", () => {
  it("keeps a voice where the user put it, with its subtitles, when only a title's picture is new", async () => {
    const t = mergeDraft(emptyTimeline(), await arrived());
    const id = t.segments[1].id;
    const moved = userEdit(t, {
      ...t,
      segments: t.segments.map((s) => (s.id === id ? { ...s, audioOffset: 2 } : s)),
      subtitles: t.subtitles.map((c) => ({ ...c, start: c.start + 2, end: c.end + 2 })),
    });
    const named = { texts: [{ kind: "place", start: 0, end: 10, title: { text: "Falls" }, subtitle: { text: "" } }] };
    const out = mergeDraft(moved, await read([intro(), walk({ ...real, ...named }), outro()]));
    expect(out.segments[1].audioOffset).toBe(2);
    expect(texts(out)).toEqual([["Walk to the falls.", 2, 7], ["It is close.", 7, 12]]);
    // Other words are another voice: it starts where the render puts it.
    const other = mergeDraft(moved, await read([intro(), walk({ ...real, audio_offset: 0, subtitles: [cue(0, 5, "Something else.")] }), outro()]));
    expect(other.segments[1].audioOffset).toBe(0);
  });

  it("leaves a voice linked to its clip in a timeline saved before its start was kept", async () => {
    const t = mergeDraft(emptyTimeline(), await arrived());
    const free = await read([intro(), walk({ ...real, audio_start: 3 }), outro()]);
    expect(mergeDraft({ ...t, customized: true }, free).segments[1].audioStart).toBeUndefined();
    expect(mergeDraft(await first(), free).segments[1].audioStart).toBe(3); // no voice until now
  });

  it("does not bring a deleted walk back as the pieces its plan has", async () => {
    const t = await first();
    const mine = userEdit(t, { ...t, segments: t.segments.filter((s) => !/02_waypoint/.test(s.video)) });
    const second = walk({ ...real, clip_name: "02_waypoint_01_Falls_cont2", file_path: "02_waypoint_01_Falls_cont2.mp4", state: "live", video_duration: 4, audio_path: undefined, subtitles: [] });
    const out = mergeDraft(mine, await read([intro(), walk({ ...real, state: "live" }), second, outro()]));
    expect(out.segments.map((s) => s.label)).toEqual(["00_intro", "99_outro"]);
    // Two pieces of which one was deleted: the other stays.
    const both = mergeDraft(t, await read([intro(), walk({ ...real, state: "live" }), second, outro()]));
    const one = userEdit(both, { ...both, segments: both.segments.filter((s) => s.label !== "02_waypoint_01_Falls") });
    expect(mergeDraft(one, await read([intro(), walk({ ...real, state: "live" }), second, outro()])).segments.map((s) => s.label))
      .toEqual(["00_intro", "02_waypoint_01_Falls_cont2", "99_outro"]);
  });
});
