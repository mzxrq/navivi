import { describe, expect, it } from "vitest";
import { editClip, moveSound, patchSound, removeClips, removeSound, splitSound, trimSound, unlinkSound } from "../../../src/features/editor/audio";
import { clipLength, emptyTimeline, layout, mergeDraft, mergeRender, placedCues, placedSounds, replaceFootage, splitAt, timelineFromEditorState, timelineFromPipeline, toManifest, type TimelineData, userEdit } from "../../../src/features/editor/model";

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
// Each subtitle's time from the start of the walk, its first clip.
const texts = (t: TimelineData) => {
  const { placed } = layout(t);
  const start = placed.find((p) => /02_waypoint/.test(p.seg.replacedFrom ?? p.seg.video))!.start;
  return placedCues(t, placed).map((c) => [c.text, c.globalStart - start, c.globalEnd - start]);
};
const heard = (t: TimelineData, path = "falls.wav") => placedSounds(t, layout(t).placed).filter((s) => s.path === path).map((s) => [s.globalStart, s.trimIn, s.length]);
const voiceId = (t: TimelineData) => t.sounds!.find((s) => s.path === "falls.wav")!.id;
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
    expect(out.segments[1]).toMatchObject({ videoDuration: 10.5, trimOut: 10.5 });
    expect(out.sounds).toMatchObject([{ path: "falls.wav", role: "voice", link: { clip: t.segments[1].id, at: 0 }, length: 10 }]);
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
    expect(mergeDraft(change(t, t.segments[0].id, { fadeIntoNext: 0.5 }), swapped).segments[0].label).toBe("00_intro");
  });
});

describe("the user's edits on a drafted clip", () => {
  it("keeps a trim and a new place, and a deleted clip stays deleted", async () => {
    const t = await first();
    const [a, b] = t.segments;
    const mine = userEdit(t, { ...t, segments: [{ ...b, trimIn: 1, trimOut: 5 }, a] });
    const out = mergeDraft(mine, await arrived());
    expect(out.segments.map((s) => s.id)).toEqual([b.id, a.id]);
    expect(out.segments[0]).toMatchObject({ trimIn: 1, trimOut: 5 });
  });

  it("keeps a split: the last piece runs to the real end", async () => {
    const t = await first();
    const b = t.segments[1];
    const mine = userEdit(t, { ...t, segments: [t.segments[0], { ...b, trimOut: 4 }, { ...b, id: "rest", cont: true, trimIn: 4 }, t.segments[2]] });
    const out = mergeDraft(mine, await arrived());
    expect(out.segments.slice(1, 3).map((s) => [s.trimIn, s.trimOut])).toEqual([[0, 4], [4, 10.5]]);
    expect(out.sounds).toMatchObject([{ link: { clip: b.id, at: 0 } }]);
  });

  it("keeps titles, pictures and sounds on their clip, and the music", async () => {
    const t = await first();
    const id = t.segments[2].id;
    const mine = userEdit(t, {
      ...t,
      texts: [...t.texts, { id: "x", segmentId: id, start: 1, end: 3, title: { text: "Bye" }, subtitle: { text: "" } }],
      overlays: [{ id: "o", segmentId: id, path: "sticker.png", start: 1, end: 2, x: 0, y: 0, width: 9, height: 9 }],
      sounds: [{ id: "s", path: "bell.mp3", start: 15.5, trimIn: 0, length: 1, volume: 1, track: 1, label: "bell", duration: 1 }, { id: "m", path: "bed.mp3", start: 15.5, trimIn: 0, length: 1, volume: 0.2, track: -2, role: "music", label: "bed", duration: 1 }],
    } as TimelineData);
    const out = mergeDraft(mine, await arrived());
    expect(out.texts.find((x) => x.title.text === "Bye")).toMatchObject({ segmentId: id, start: 1, end: 3 });
    expect(out.overlays).toMatchObject([{ id: "o", segmentId: id, start: 1 }]);
    expect(out.sounds!.find((s) => s.id === "s")!.start).toBe(17.5); // one second into the outro, as before
    expect(out.sounds!.find((s) => s.id === "m")).toMatchObject({ path: "bed.mp3", volume: 0.2, start: 15.5 });
  });

  it("keeps a replaced picture, which takes the voice's real length", async () => {
    const t = await first();
    const mine = userEdit(t, replaceFootage(t, t.segments[1].id, { rel: "mine.mp4", duration: 60, name: "mine" }));
    const out = mergeDraft(mine, await arrived());
    expect(out.segments[1]).toMatchObject({ video: "mine.mp4", heldLength: 10.5, trimOut: 10.5 });
    expect(heard(out)).toEqual([[6, 0, 10]]);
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
    expect(mine.subtitles).toHaveLength(2);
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
    expect(heard(out)).toEqual([[7, 0, 10]]);
    const moved = userEdit(t, moveSound(t, voiceId(t), 6.5));
    expect(heard(mergeDraft(moved, await read([intro({ video_duration: 8 }), early({ audio_start: 7 }), outro()])))).toEqual([[8.5, 0, 10]]);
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
    const moved = userEdit(t, moveSound(t, voiceId(t), 8));
    const named = { texts: [{ kind: "place", start: 0, end: 10, title: { text: "Falls" }, subtitle: { text: "" } }] };
    const out = mergeDraft(moved, await read([intro(), walk({ ...real, ...named }), outro()]));
    expect(heard(out)).toEqual([[8, 0, 10]]);
    expect(texts(out)).toEqual([["Walk to the falls.", 2, 7], ["It is close.", 7, 12]]);
    // Other words too: a voice made again keeps its place.
    const other = mergeDraft(moved, await read([intro(), walk({ ...real, audio_offset: 0, subtitles: [cue(0, 5, "Something else.")] }), outro()]));
    expect(heard(other)).toEqual([[8, 0, 10]]);
    expect(texts(other)).toEqual([["Something else.", 2, 7]]);
  });

  it("leaves a voice linked to its clip in a timeline saved before its start was kept", async () => {
    const t = mergeDraft(emptyTimeline(), await arrived());
    const free = await read([intro(), walk({ ...real, audio_start: 3 }), outro()]);
    expect(mergeDraft({ ...t, customized: true }, free).sounds).toMatchObject([{ link: { clip: t.segments[1].id, at: 0 } }]);
    expect(mergeDraft(await first(), free).sounds).toMatchObject([{ start: 3, voiceStart: 3 }]); // no voice until now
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

describe("a voice that is made again", () => {
  // The same walk, its voice now `seconds` long.
  const longer = async (seconds: number, over: Part = {}) => {
    files["falls.wav"] = seconds;
    try {
      return await read([intro(), walk({ ...real, subtitles: [cue(0, seconds / 2, "Walk to the falls."), cue(seconds / 2, seconds, "It is close.")], ...over }), outro()]);
    } finally {
      files["falls.wav"] = 10;
    }
  };
  const made = async () => mergeDraft(emptyTimeline(), await arrived());

  it("keeps its start, volume, mute and link, and takes the new length", async () => {
    const t = await made();
    const mine = userEdit(t, patchSound(moveSound(t, voiceId(t), 5), voiceId(t), { volume: 0.3, muted: true }));
    for (const merge of [mergeDraft, mergeRender]) {
      const out = merge(mine, await longer(12));
      expect(out.sounds).toMatchObject([{ id: voiceId(t), link: { clip: t.segments[1].id, at: -1 }, volume: 0.3, muted: true, length: 12, duration: 12 }]);
    }
  });

  it("keeps what the user did to it while its file is gone for a moment", async () => {
    const t = await made();
    const mine = userEdit(t, patchSound(moveSound({ ...t, subtitles: t.subtitles.map((c) => ({ ...c, text: `${c.text}!` })) }, voiceId(t), 7), voiceId(t), { volume: 0.3 }));
    const between = mergeDraft(mine, await read([intro(), walk(), outro()]));
    expect([between.segments[1].voice, between.sounds, between.subtitles]).toEqual(["estimated", mine.sounds, mine.subtitles]);
    expect(mergeDraft(between, await arrived())).toEqual(mine);
  });

  it("starts where the render puts it as long as nobody moved it", async () => {
    const t = await made();
    const mine = userEdit(t, trimSound(t, voiceId(t), "end", 12));
    expect(heard(mergeRender(mine, await longer(10, { audio_offset: 1 })))).toEqual([[7, 0, 6]]);
  });

  it("a trimmed one keeps its trim inside the new file; the last part of a split one grows with it", async () => {
    const t = await made();
    const trimmed = userEdit(t, trimSound(trimSound(t, voiceId(t), "start", 8), voiceId(t), "end", 13));
    expect(heard(mergeDraft(trimmed, await longer(12)))).toEqual([[8, 2, 5]]);
    expect(heard(mergeDraft(trimmed, await longer(4)))).toEqual([[8, 2, 2]]);
    const split = userEdit(t, splitSound(t, voiceId(t), 10)!);
    expect(heard(mergeDraft(split, await longer(12)))).toEqual([[6, 0, 4], [10, 4, 8]]);
    expect(heard(mergeDraft(split, await longer(3)))).toEqual([[6, 0, 3]]);
  });

  it("makes its clip longer unless the user set that clip's length, before the voice was there or after", async () => {
    const t = await made();
    const id = t.segments[1].id;
    const length = (x: TimelineData) => clipLength(x, x.segments[1]);
    expect(length(mergeDraft(t, await longer(14)))).toBe(14.5);
    expect(length(mergeDraft(userEdit(t, editClip(t, id, { speed: 2 })), await longer(14)))).toBe(5.25);
    const guess = await first();
    expect(length(mergeDraft(userEdit(guess, editClip(guess, guess.segments[1].id, { speed: 2 })), await arrived()))).toBe(5.25);
  });

  it("is found by its file, also when it is unlinked or its clip is gone", async () => {
    const t = await made();
    const loose = userEdit(t, unlinkSound(t, voiceId(t)));
    const kept = userEdit(t, removeClips(t, [t.segments[1].id], "keep"));
    for (const mine of [loose, kept]) {
      const out = mergeRender(mine, await longer(12));
      expect(out.sounds).toMatchObject([{ id: voiceId(t), start: 6, length: 12 }]);
      expect(out.segments.map((s) => s.id)).toEqual(mine.segments.map((s) => s.id));
      expect(out.subtitles.map((c) => [c.text, c.start, c.end])).toEqual([["Walk to the falls.", 0, 6], ["It is close.", 6, 12]]);
    }
  });
});

describe("audio the user deleted", () => {
  const footage = { extra_audio_path: "mine.wav" };
  const own = async (over: Part = {}) => read([intro(), walk({ ...real, ...footage, ...over }), outro()]);

  it("stays deleted after a draft and a render", async () => {
    const t = mergeDraft(emptyTimeline(), await own());
    expect(t.sounds!.map((s) => s.role)).toEqual(["voice", "clip"]);
    const paths = async (mine: TimelineData) => [mergeDraft(mine, await own({ texts: [] })), mergeRender(mine, await own())].map((x) => (x.sounds ?? []).map((s) => s.path));
    expect(await paths(userEdit(t, removeSound(t, voiceId(t))))).toEqual([["mine.wav"], ["mine.wav"]]);
    expect(await paths(userEdit(t, removeSound(t, t.sounds![1].id)))).toEqual([["falls.wav"], ["falls.wav"]]);
    expect(await paths(userEdit(t, removeClips(t, [t.segments[1].id], "delete")))).toEqual([[], []]);
    expect(await paths(userEdit(t, removeClips(t, [t.segments[1].id], "keep")))).toEqual([["falls.wav", "mine.wav"], ["falls.wav", "mine.wav"]]);
  });

  it("replacing the picture is not deleting its sound", async () => {
    const t = mergeDraft(emptyTimeline(), await own());
    const mine = userEdit(t, replaceFootage(t, t.segments[1].id, { rel: "phone.mp4", duration: 60, name: "phone", sound: true }));
    expect(mine.removed).toEqual([]);
    expect(mergeRender(mine, await own()).sounds!.map((s) => s.path)).toEqual(["falls.wav", "phone.mp4"]);
  });

  it("a voice deleted before its clip was made does not come with the clip", async () => {
    const t = mergeDraft(emptyTimeline(), await read([intro(), walk({ ...real, state: "estimated" }), outro()]));
    expect(mergeDraft(userEdit(t, removeSound(t, voiceId(t))), await arrived()).sounds ?? []).toEqual([]);
  });
});

it("a stop deleted on the map takes its clip and the audio linked to it, not what was unlinked", async () => {
  const t = mergeDraft(emptyTimeline(), await arrived());
  const without = await read([intro(), outro()]);
  expect(mergeRender(userEdit(t, t), without)).toMatchObject({ segments: [{ label: "00_intro" }, { label: "99_outro" }], subtitles: [] });
  expect(mergeRender(userEdit(t, t), without).sounds ?? []).toEqual([]);
  expect(heard(mergeRender(userEdit(t, unlinkSound(t, voiceId(t))), without))).toEqual([[6, 0, 10]]);
  const free = mergeDraft(emptyTimeline(), await read([intro(), walk({ ...real, audio_start: 3 }), outro()]));
  expect(mergeRender(userEdit(free, free), without).sounds ?? []).toEqual([]); // where the render put it: not the user's
});
