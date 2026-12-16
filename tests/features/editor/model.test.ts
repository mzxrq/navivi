import { describe, expect, it } from "vitest";
import {
  Segment,
  TimelineData,
  anchorCue,
  autoArrange,
  autoTimeBlocks,
  carryOverLooks,
  cuesFromTimed,
  cuesToSrt,
  emptyTimeline,
  fadeIns,
  isUnlinked,
  linkAudio,
  unlinkAudio,
  formatSrtTime,
  kindFromName,
  layout,
  parsePlainBlocks,
  parseTimedSrt,
  timelineFromEditorState,
  timelineFromPipeline,
  toManifest,
  exportOptionsFrom,
  trimmedLength,
  snapDelta,
  splitAt,
  placedCues,
  narrationStart,
  anchorSubtitle,
  followVoice,
  moveVoice,
  setCuesLinked,
} from "../../../src/features/editor/model";

describe("dragging a narration", () => {
  const base = timeline([seg("a"), seg("b", { audio: "b.wav", audioDuration: 9.5 }), seg("c")]);

  it("unlinks it to start before its clip, leaving the clips as they were", () => {
    const out = moveVoice(base, "b", 6);
    expect(out.segments[1].audioStart).toBe(6);
    expect(layout(out).placed.map((p) => p.length)).toEqual([10, 10, 10]);
  });

  it("unlinks it rather than stretching its clip", () => {
    const out = moveVoice(base, "b", 15);
    expect(out.segments[1].audioStart).toBe(15);
    expect(layout(out).total).toBe(30);
  });

  it("stays linked while there is room inside the clip", () => {
    const roomy = timeline([seg("a", { audio: "a.wav", audioDuration: 3 })]);
    expect(moveVoice(roomy, "a", 4).segments[0]).toMatchObject({ audioOffset: 4 });
    expect(isUnlinked(moveVoice(roomy, "a", 4).segments[0])).toBe(false);
  });

  it("just moves one that is already unlinked", () => {
    expect(moveVoice(unlinkAudio(base, "b"), "b", 2).segments[1].audioStart).toBe(2);
  });
});

describe("unlinking a subtitle from its voice", () => {
  const before: TimelineData = {
    ...timeline([seg("a", { audio: "a.wav", audioDuration: 4, audioOffset: 1 }), seg("b")]),
    subtitles: [{ id: "c", segmentId: "a", start: 2, end: 4, text: "x" }],
  };
  const drag = (t: TimelineData) =>
    followVoice(t, { ...t, segments: t.segments.map((s) => (s.id === "a" ? { ...s, audioOffset: 4 } : s)) });
  const at = (t: TimelineData) => placedCues(t, layout(t).placed).map((c) => [c.globalStart, c.globalEnd]);

  it("stays put when the voice is dragged", () => {
    const free = setCuesLinked(before, ["c"], false);
    expect(at(free)).toEqual([[2, 4]]);
    expect(at(drag(free))).toEqual([[2, 4]]);
  });

  it("follows again once linked back", () => {
    const back = setCuesLinked(setCuesLinked(before, ["c"], false), ["c"], true);
    expect(back.subtitles[0].unlinked).toBeUndefined();
    expect(at(drag(back))).toEqual([[5, 7]]);
  });

  it("links to the voice playing under it, even from another clip", () => {
    const elsewhere = { ...before, subtitles: [{ id: "c", segmentId: "b", start: 0, end: 2, text: "x", unlinked: true }] };
    const free = { ...elsewhere, segments: elsewhere.segments.map((s) => (s.id === "a" ? { ...s, audioStart: 9, heldLength: 10 } : s)) };
    expect(setCuesLinked(free, ["c"], true).subtitles[0]).toMatchObject({ segmentId: "a", start: 10, end: 12 });
  });

  it("is split with the clip like any clip subtitle", () => {
    const late = { ...before, subtitles: [{ id: "c", segmentId: "a", start: 7, end: 9, text: "x", unlinked: true }] };
    const { timeline: out, id } = splitAt(late, 5)!;
    expect(out.subtitles[0].segmentId).toBe(id);
  });
});

const seg = (id: string, over: Partial<Segment> = {}): Segment => ({
  id,
  label: id,
  kind: "custom",
  video: `assets/video/${id}.mp4`,
  videoDuration: 10,
  trimIn: 0,
  trimOut: 10,
  audioOffset: 0,
  volume: 1,
  muted: false,
  fadeIntoNext: 0,
  ...over,
});

const timeline = (segments: Segment[]): TimelineData => ({ ...emptyTimeline(), segments });

describe("layout", () => {
  it("places clips one after another; narration that runs past its video makes the clip longer", () => {
    const { placed, total } = layout(timeline([seg("a"), seg("b", { trimOut: 5, audio: "b.wav", audioOffset: 2, audioDuration: 9 })]));
    expect(placed.map((p) => [p.start, p.length])).toEqual([
      [0, 10],
      [10, 11.5],
    ]);
    expect(total).toBe(21.5);
  });

  it("leaves a pause after a voice that ends with its clip, before the next one speaks", () => {
    const { placed } = layout(timeline([seg("a", { audio: "a.wav", audioOffset: 2, audioDuration: 8 }), seg("b")]));
    expect(placed[1].start).toBe(10.5);
  });

  it("never lets a trimmed clip get shorter than the minimum", () => {
    expect(trimmedLength(seg("a", { trimIn: 4, trimOut: 4.1 }))).toBe(0.5);
  });
});

describe("fadeIns", () => {
  const fadesOf = (segments: Segment[]) => fadeIns(layout(timeline(segments)).placed);

  it("dissolves into the next clip, at most half its length", () => {
    expect(fadesOf([seg("a", { fadeIntoNext: 0.8 }), seg("b")])).toEqual([0, 0.8]);
    expect(fadesOf([seg("a", { fadeIntoNext: 0.8 }), seg("b", { trimOut: 1 })])).toEqual([0, 0.5]);
  });

  it("skips what the export skips: a last clip, tiny fades, a clip already joined by a fade", () => {
    expect(fadesOf([seg("a"), seg("b", { fadeIntoNext: 0.8 })])).toEqual([0, 0]);
    expect(fadesOf([seg("a", { fadeIntoNext: 0.05 }), seg("b")])).toEqual([0, 0]);
    expect(fadesOf([seg("a", { fadeIntoNext: 0.8 }), seg("b", { fadeIntoNext: 0.8 }), seg("c")])).toEqual([0, 0.8, 0]);
  });
});

describe("unlinking narration", () => {
  // a: 4s of video with a 6s narration starting 1s in, so the clip lasts 7s; b follows.
  const base = timeline([seg("a", { trimOut: 4, audio: "a.wav", audioDuration: 6, audioOffset: 1 }), seg("b", { audio: "b.wav", audioDuration: 2 })]);

  it("keeps the narration where it plays and the clip as long as it was", () => {
    const free = unlinkAudio(base, "a");
    expect(isUnlinked(free.segments[0])).toBe(true);
    expect(free.segments[0].audioStart).toBe(1);
    expect(layout(free).total).toBe(layout(base).total);
  });

  it("stays at its time when the clips move, and the export mixes it there", () => {
    const free = unlinkAudio(base, "a");
    const swapped = { ...free, segments: [free.segments[1], free.segments[0]] };
    const manifest = toManifest("Trip", swapped);
    expect(manifest.unlinked_audio).toEqual([{ path: "a.wav", start: 1, volume: 1 }]);
    expect(manifest.video_tracks[1].audio_path).toBeNull();
    expect(manifest.video_tracks[0].audio_path).toBe("b.wav");
  });

  it("links back at the same place in its clip", () => {
    const free = unlinkAudio(base, "a");
    const moved = { ...free, segments: free.segments.map((s) => (s.id === "a" ? { ...s, audioStart: 2.5 } : s)) };
    const linked = linkAudio(moved, "a").segments[0];
    expect(isUnlinked(linked)).toBe(false);
    expect(linked.audioOffset).toBe(2.5);
    expect(linked.heldLength).toBeUndefined();
  });
});

describe("kindFromName", () => {
  it.each([
    ["00_intro.mp4", "intro"],
    ["99_OUTRO.mp4", "outro"],
    ["01_overview.mp4", "overview"],
    ["04_attraction_01_x.mp4", "attraction"],
    ["02_waypoint_01_x.mp4", "route"],
    ["my clip.mp4", "custom"],
  ])("%s is %s", (name, kind) => expect(kindFromName(name)).toBe(kind));
});

describe("autoArrange", () => {
  const clips = [
    seg("outro", { kind: "outro", video: "99_outro.mp4" }),
    seg("leg2", { kind: "route", video: "02_waypoint_02_b.mp4" }),
    seg("stop1", { kind: "attraction", video: "04_attraction_01_a.mp4" }),
    seg("overview", { kind: "overview", video: "01_overview.mp4" }),
    seg("mine", { kind: "custom", video: "mine.mp4" }),
    seg("intro", { kind: "intro", video: "00_intro.mp4" }),
    seg("leg1", { kind: "route", video: "02_waypoint_01_a.mp4" }),
  ];

  it("orders intro, overview, each leg then the stop it reaches, your own clips, then the outro", () => {
    const out = autoArrange(timeline(clips));
    expect(out.segments.map((s) => s.id)).toEqual(["intro", "overview", "leg1", "stop1", "leg2", "mine", "outro"]);
  });

  it("adds no dissolve: a leg ends on the very frame its stop's clip starts on", () => {
    const out = autoArrange(timeline(clips.map((c) => ({ ...c, fadeIntoNext: 0.8 }))));
    expect(out.segments.every((s) => s.fadeIntoNext === 0)).toBe(true);
  });

  it("keeps the order of clips it cannot place", () => {
    const out = autoArrange(timeline([seg("x"), seg("y"), seg("z")]));
    expect(out.segments.map((s) => s.id)).toEqual(["x", "y", "z"]);
  });
});

describe("SRT", () => {
  const srt = "1\n00:00:01,000 --> 00:00:03,500\nHello\nthere\n\n2\n00:00:04,000 --> 00:00:05,000\nBye\n";

  it("reads timed cues, including multi-line text", () => {
    expect(parseTimedSrt(srt)).toEqual([
      { start: 1, end: 3.5, text: "Hello\nthere" },
      { start: 4, end: 5, text: "Bye" },
    ]);
  });

  it("copes with a BOM, Windows line endings and dots as the decimal mark", () => {
    const raw = "﻿1\r\n00:00:01.5 --> 00:00:02.25\r\nHi\r\n";
    expect(parseTimedSrt(raw)).toEqual([{ start: 1.5, end: 2.25, text: "Hi" }]);
  });

  it("skips blocks without a time range or without text", () => {
    expect(parseTimedSrt("1\njust text\n\n2\n00:00:01,000 --> 00:00:02,000\n")).toEqual([]);
  });

  it("formats times", () => {
    expect(formatSrtTime(3661.5)).toBe("01:01:01,500");
    expect(formatSrtTime(-4)).toBe("00:00:00,000");
    expect(formatSrtTime(0.0004)).toBe("00:00:00,000");
  });

  it("writes cues back in time order so they read again unchanged", () => {
    const cues = [
      { start: 5, end: 6, text: "second" },
      { start: 1, end: 2, text: "first" },
    ];
    expect(parseTimedSrt(cuesToSrt(cues))).toEqual([cues[1], cues[0]]);
  });

  it("reads an SRT without timestamps as one block per entry", () => {
    expect(parsePlainBlocks("1\nFirst line\n\n2\nSecond line\n")).toEqual(["First line", "Second line"]);
  });

  it("reads plain text as one block per line when there are no paragraphs", () => {
    expect(parsePlainBlocks("one\ntwo\n3\nthree")).toEqual(["one", "two", "three"]);
    expect(parsePlainBlocks("   ")).toEqual([]);
  });
});

describe("placing subtitles", () => {
  const two = timeline([seg("a"), seg("b")]);

  it("puts a timed cue in the clip under its middle, with times relative to that clip", () => {
    const [first, second] = cuesFromTimed(two, [
      { start: 8.5, end: 9.5, text: "in a" },
      { start: 12, end: 14, text: "in b" },
    ]);
    expect(first).toMatchObject({ segmentId: "a", start: 8.5, end: 9.5 });
    expect(second).toMatchObject({ segmentId: "b", start: 2, end: 4 });
  });

  it("moves a cue to another clip when it is dragged there, unless it is pinned", () => {
    const cue = { id: "c", segmentId: "a", start: 1, end: 2, text: "x" };
    expect(anchorCue(two, cue, 12, 13)).toMatchObject({ segmentId: "b", start: 2, end: 3 });
    expect(anchorCue(two, cue, 12, 13, true).segmentId).toBe("a");
  });

  it("spreads text blocks over the narrated time, by their length", () => {
    const narrated = timeline([seg("a", { trimOut: 12, videoDuration: 12, audio: "a.wav", audioOffset: 1, audioDuration: 10 })]);
    const cues = autoTimeBlocks(narrated, ["aaaa", "bbbb"]);
    expect(cues).toHaveLength(2);
    expect(cues[0].start).toBeCloseTo(1);
    expect(cues[0].end).toBeCloseTo(6);
    expect(cues[1].start).toBeCloseTo(6);
    expect(cues[1].end).toBeCloseTo(11);
    expect(cues.every((c) => c.segmentId === "a")).toBe(true);
  });

  it("returns nothing when there is nothing to place", () => {
    expect(autoTimeBlocks(emptyTimeline(), ["a"])).toEqual([]);
    expect(autoTimeBlocks(two, [])).toEqual([]);
  });
});

describe("timeline.json", () => {
  const edited: TimelineData = {
    segments: [seg("a", { audio: "a.wav", audioDuration: 4, audioOffset: 1, trimIn: 1, trimOut: 6 })],
    subtitles: [{ id: "c1", segmentId: "a", start: 1, end: 3, text: "hello" }],
    texts: [],
    music: { path: "assets/audio/music/bed.mp3", label: "bed", volume: 0.3 },
  };

  it("keeps the whole editor state, so the next open gives the same timeline back", () => {
    expect(timelineFromEditorState(toManifest("Trip", edited))).toEqual(edited);
  });

  it("writes what the exporter reads: trim, narration and global subtitle times", () => {
    const manifest = toManifest("Trip", edited);
    expect(manifest.video_tracks[0]).toMatchObject({ file_path: "assets/video/a.mp4", audio_path: "a.wav", audio_offset: 1, trim_in: 1, trim_out: 6 });
    expect(manifest.subtitles).toEqual([{ start: 1, end: 3, text: "hello" }]);
    expect(manifest.burn_subtitles).toBe(true);
    expect(manifest.music).toEqual({ path: "assets/audio/music/bed.mp3", volume: 0.3 });
  });

  it("writes the export exactly as before when no option is set", () => {
    const manifest: any = toManifest("Trip", timeline([seg("a")]), undefined, exportOptionsFrom({}));
    expect(manifest.burn_subtitles).toBe(true);
    for (const key of ["resolution", "export_height", "fps", "save_srt"]) expect(key in manifest).toBe(false);
    expect(manifest.logo).toBeNull(); // said out loud, so an export never picks up a removed logo
    expect(Object.keys(toManifest("Trip", timeline([seg("a")])))).toEqual(Object.keys(manifest).filter((k) => k !== "logo"));
  });

  it("moves the outro's content by how far its title box was resized", () => {
    const line = (text: string) => ({ text });
    const outro = (box: { color: string; opacity: number; height: number; base?: number }): TimelineData => ({
      ...timeline([seg("a"), seg("o", { kind: "outro" })]),
      texts: [{ id: "t", segmentId: "o", start: 0, end: 5, kind: "outro", title: line("Trip"), subtitle: line(""), box }],
    });
    const tracks = (box: { color: string; opacity: number; height: number; base?: number }): any[] => toManifest("Trip", outro(box)).video_tracks;
    expect(tracks({ color: "#000000", opacity: 1, height: 300, base: 200 })[1].content_shift).toBe(100);
    expect(tracks({ color: "#000000", opacity: 1, height: 150, base: 200 })[1].content_shift).toBe(-50);
    expect("content_shift" in tracks({ color: "#000000", opacity: 1, height: 200, base: 200 })[1]).toBe(false);
    expect("content_shift" in tracks({ color: "#000000", opacity: 1, height: 300 })[1]).toBe(false); // no base: an ordinary box
    expect("content_shift" in tracks({ color: "#000000", opacity: 1, height: 300, base: 200 })[0]).toBe(false);
  });

  it("writes the Export dialog's choices", () => {
    const options = exportOptionsFrom({
      default_export_resolution: "4k", export_fps: 24, export_burn_subtitles: false, export_save_srt: true,
    });
    const manifest: any = toManifest("Trip", timeline([seg("a")]), undefined, options);
    expect(manifest).toMatchObject({ export_height: 2160, fps: 24, burn_subtitles: false, save_srt: true });
  });

  it("takes the project's fps unless the export has its own, and 1080p writes no height", () => {
    expect(exportOptionsFrom({ fps: 60 })).toMatchObject({ fps: 60, height: 1080 });
    expect(exportOptionsFrom({ fps: 60, export_fps: 24 }).fps).toBe(24);
    expect(exportOptionsFrom({ fps: 0 }).fps).toBeUndefined();
    const manifest: any = toManifest("Trip", timeline([seg("a")]), undefined, exportOptionsFrom({ default_export_resolution: "720p" }));
    expect(manifest.export_height).toBe(720);
  });

  it("leaves trim_out empty when the clip is not cut at the end", () => {
    const manifest = toManifest("Trip", timeline([seg("a")]));
    expect(manifest.video_tracks[0].trim_out).toBeNull();
  });

  it("does not take a timeline.json written by the pipeline for an editor state", () => {
    expect(timelineFromEditorState({ video_tracks: [] })).toBeNull();
    expect(timelineFromEditorState({ editor: { version: 99, segments: [] } })).toBeNull();
  });

  it("builds the timeline from the pipeline's own file", async () => {
    const raw = {
      video_tracks: [
        { file_path: "assets/video/route/02_waypoint_01_a.mp4", audio_path: "assets/audio/02_waypoint_01_a.wav", audio_offset: 0.5, fade_into_next_seconds: 0.8 },
        { file_path: "assets/video/attraction/04_attraction_01_a.mp4", type: "static_popup" },
      ],
      burn_subtitles: false,
    };
    const probe = async (_: string, kind: "video" | "audio") => (kind === "video" ? 12 : 7);
    const built = await timelineFromPipeline(raw, probe);
    expect(built.segments).toHaveLength(1);
    expect(built.segments[0]).toMatchObject({ kind: "route", videoDuration: 12, trimOut: 12, audioDuration: 7, audioOffset: 0.5, fadeIntoNext: 0.8 });
  });

  it("keeps the overview voice that starts on the intro at its own time", async () => {
    const raw = {
      video_tracks: [
        { file_path: "assets/video/route/00_intro.mp4" },
        { file_path: "assets/video/route/01_overview.mp4", audio_path: "assets/audio/overview.wav", audio_start: 0.5 },
      ],
    };
    const probe = async (_: string, kind: "video" | "audio") => (kind === "video" ? 10 : 18);
    const built = await timelineFromPipeline(raw, probe);
    const overview = built.segments[1];
    expect(overview.audioStart).toBe(0.5);
    // the overview keeps its video length; the voice is not muxed onto it
    expect(layout(built).total).toBe(20);
    const manifest = toManifest("Trip", built);
    expect(manifest.video_tracks[1].audio_path).toBeNull();
    expect(manifest.unlinked_audio).toEqual([{ path: "assets/audio/overview.wav", start: 0.5, volume: 1 }]);
  });
});

describe("moving a subtitle or title across a cut", () => {
  const two = timeline([seg("a"), seg("b")]);
  const cue = { id: "c", segmentId: "a", start: 5, end: 8, text: "x" };

  it("keeps its length", () => {
    const moved = anchorCue(two, cue, 9, 12);
    expect(moved).toMatchObject({ segmentId: "b", start: 0, end: 3 });
    expect(anchorSubtitle(two, cue, 7.6, 10.6)).toMatchObject({ segmentId: "a", start: 7, end: 10 });
  });

  it("stays with its own voice wherever it is dropped", () => {
    const voiced = timeline([seg("a", { audio: "a.wav", audioDuration: 8 }), seg("b")]);
    const moved = anchorSubtitle(voiced, cue, 14, 17);
    expect(moved).toMatchObject({ segmentId: "a", start: 14, end: 17 });
    expect(placedCues({ ...voiced, subtitles: [moved] }, layout(voiced).placed)[0]).toMatchObject({ globalStart: 14, globalEnd: 17 });
  });
});

describe("subtitles follow the voice", () => {
  const before: TimelineData = {
    ...timeline([seg("a", { audio: "a.wav", audioDuration: 4, audioOffset: 1 }), seg("b")]),
    subtitles: [
      { id: "mine", segmentId: "a", start: 1, end: 3, text: "one" },
      { id: "other", segmentId: "b", start: 1, end: 3, text: "two" },
    ],
  };
  const patched = (patch: Partial<Segment>): TimelineData => ({
    ...before,
    segments: before.segments.map((s) => (s.id === "a" ? { ...s, ...patch } : s)),
  });
  const times = (t: TimelineData) => placedCues(t, layout(t).placed).map((c) => [c.id, c.globalStart, c.globalEnd]);

  it("moves them as far as a linked voice is dragged, and no other clip's", () => {
    const out = followVoice(before, patched({ audioOffset: 4 }));
    expect(out.subtitles).toEqual([{ ...before.subtitles[0], start: 4, end: 6 }, before.subtitles[1]]);
  });

  it("moves them with an unlinked voice dragged outside its clip", () => {
    const free = unlinkAudio(before, "a");
    const next = { ...free, segments: free.segments.map((s) => (s.id === "a" ? { ...s, audioStart: 14 } : s)) };
    expect(times(followVoice(free, next)).find((c) => c[0] === "mine")).toEqual(["mine", 14, 16]);
  });

  it("leaves them with an unlinked voice when the clips are reordered", () => {
    const free = unlinkAudio(before, "a");
    const next = { ...free, segments: [free.segments[1], free.segments[0]] };
    expect(times(followVoice(free, next)).find((c) => c[0] === "mine")).toEqual(["mine", 1, 3]);
  });

  it("does nothing on unlink, and does not shift twice", () => {
    expect(followVoice(before, unlinkAudio(before, "a")).subtitles).toEqual(before.subtitles);
    const once = followVoice(before, patched({ audioOffset: 4 }));
    expect(followVoice(before, once)).toEqual(once);
  });

  it("does not move a subtitle edited in the same change", () => {
    const next = patched({ audioOffset: 4 });
    next.subtitles = [{ ...before.subtitles[0], start: 9, end: 10 }, before.subtitles[1]];
    expect(followVoice(before, next).subtitles).toEqual(next.subtitles);
  });

  it("keeps them all on the voice when its clip is split", () => {
    const late = { ...before, subtitles: [{ id: "late", segmentId: "a", start: 7, end: 9, text: "late" }] };
    const { timeline: out } = splitAt(late, 5)!;
    expect(out.subtitles).toEqual(late.subtitles);
    expect(times(out)).toEqual([["late", 7, 9]]);
  });

  it("keeps them on the voice through a rebuild of a split, unlinked clip", () => {
    const split = splitAt(before, 5)!.timeline;
    const rebuilt: TimelineData = {
      ...timeline([seg("A", { label: "a", video: before.segments[0].video, audio: "a.wav", audioDuration: 4, audioOffset: 3 }), seg("B", { label: "b", video: before.segments[1].video })]),
      subtitles: [{ id: "new", segmentId: "A", start: 6, end: 7, text: "one" }],
    };
    const out = carryOverLooks(split, rebuilt);
    // The voice stays where the split left it (1s), so its line at 3s into the voice plays at 4s.
    expect(times(out)).toEqual([["new", 4, 5]]);
  });
});

describe("splitAt", () => {
  it("makes two clips on the same file with adjoining trims", () => {
    const out = splitAt(timeline([seg("x"), seg("a", { trimIn: 1, trimOut: 9, fadeIntoNext: 0.8 })]), 13)!;
    const [, first, second] = out.timeline.segments;
    expect([first.trimIn, first.trimOut, first.fadeIntoNext]).toEqual([1, 4, 0]);
    expect([second.trimIn, second.trimOut, second.fadeIntoNext]).toEqual([4, 9, 0.8]);
    expect(second.id).toBe(out.id);
    expect(second.video).toBe(first.video);
  });

  it("keeps the voice where it was and the video as long as it was", () => {
    const before = timeline([seg("a", { audio: "a.wav", audioOffset: 2, audioDuration: 11 })]);
    const out = splitAt(before, 4)!.timeline;
    expect(layout(out).total).toBe(layout(before).total);
    const { placed } = layout(out);
    expect(narrationStart(placed[0])).toBe(2);
    expect(placed[1].seg.audio).toBeUndefined();
  });

  it("moves what is after the cut to the new clip, at the same time in the video", () => {
    const before: TimelineData = {
      ...timeline([seg("a")]),
      subtitles: [
        { id: "early", segmentId: "a", start: 1, end: 3, text: "early" },
        { id: "late", segmentId: "a", start: 6, end: 8, text: "late" },
      ],
      texts: [{ id: "t", segmentId: "a", start: 7, end: 9, title: { text: "T" }, subtitle: { text: "" } }],
    };
    const { timeline: out, id } = splitAt(before, 5)!;
    expect(out.subtitles.map((c) => c.segmentId)).toEqual(["a", id]);
    expect(placedCues(out, layout(out).placed).map((c) => [c.globalStart, c.globalEnd])).toEqual([[1, 3], [6, 8]]);
    expect(out.texts[0]).toMatchObject({ segmentId: id, start: 2, end: 4 });
  });

  it("does nothing within half a second of an edge, in a held last frame, or with no clips", () => {
    expect(splitAt(timeline([seg("a")]), 0.3)).toBeNull();
    expect(splitAt(timeline([seg("a")]), 9.8)).toBeNull();
    expect(splitAt(timeline([seg("a", { audio: "a.wav", audioDuration: 15 })]), 12)).toBeNull();
    expect(splitAt(emptyTimeline(), 1)).toBeNull();
  });
});

describe("snapDelta", () => {
  it("pulls the nearest edge onto the nearest point within the tolerance", () => {
    expect(snapDelta([2], 2.9, [5], 0.2)).toBeCloseTo(3);
    expect(snapDelta([2, 4], 0.95, [5], 0.2)).toBeCloseTo(1);
  });

  it("leaves the drag alone when nothing is close", () => {
    expect(snapDelta([2], 1, [5], 0.2)).toBe(1);
    expect(snapDelta([2], 1, [], 0.2)).toBe(1);
  });
});

describe("carryOverLooks: hand edits survive a rebuild", () => {
  const gen = (name: string, over: Partial<Segment> = {}) => seg(`new-${name}`, { label: name, video: `${name}.mp4`, kind: "route", ...over });
  const old = (name: string, over: Partial<Segment> = {}) => seg(`old-${name}`, { label: name, video: `${name}.mp4`, kind: "route", ...over });
  const raw = seg("raw", { video: "assets/video/custom/phone.mp4", extraAudio: "assets/video/custom/phone.mp4", extraVolume: 1 });
  const videos = (t: TimelineData) => t.segments.map((s) => s.video);

  it("keeps added footage after the clip it followed, with its subtitles", () => {
    const prev = { ...timeline([old("a"), raw, old("b")]), subtitles: [{ id: "c", segmentId: "raw", start: 1, end: 2, text: "me" }] };
    const out = carryOverLooks(prev, timeline([gen("a"), gen("b")]));
    expect(videos(out)).toEqual(["a.mp4", raw.video, "b.mp4"]);
    expect(out.segments[1]).toEqual(raw);
    expect(out.subtitles).toEqual(prev.subtitles);
  });

  it("keeps footage that was put first", () => {
    const out = carryOverLooks(timeline([raw, old("a")]), timeline([gen("a")]));
    expect(videos(out)).toEqual([raw.video, "a.mp4"]);
  });

  it("keeps trims, and follows a regenerated clip that got longer", () => {
    const prev = timeline([old("a", { trimIn: 2, trimOut: 7 }), old("b", { trimIn: 3 })]);
    const out = carryOverLooks(prev, timeline([gen("a"), gen("b", { videoDuration: 14, trimOut: 14 })]));
    expect(out.segments.map((s) => [s.trimIn, s.trimOut])).toEqual([[2, 7], [3, 14]]);
  });

  it("keeps a split, its unlinked voice, and puts new subtitles on the right piece", () => {
    const split = splitAt(timeline([old("x"), old("a", { audio: "a.wav", audioOffset: 1, audioDuration: 8 })]), 16)!.timeline;
    const next: TimelineData = {
      ...timeline([gen("x", { videoDuration: 12, trimOut: 12 }), gen("a", { audio: "a2.wav", audioOffset: 1, audioDuration: 8 })]),
      subtitles: [
        { id: "n1", segmentId: "new-a", start: 1, end: 3, text: "one" },
        { id: "n2", segmentId: "new-a", start: 7, end: 9, text: "two" },
      ],
    };
    const out = carryOverLooks(split, next);
    const { placed } = layout(out);
    expect(placed.map((p) => [p.seg.video, p.seg.trimIn, p.seg.trimOut])).toEqual([["x.mp4", 0, 12], ["a.mp4", 0, 6], ["a.mp4", 6, 10]]);
    expect(placed[1].seg.audio).toBe("a2.wav");
    expect(narrationStart(placed[1])).toBe(13);
    expect(placed[2].seg.audio).toBeUndefined();
    expect(placedCues(out, placed).map((c) => [c.text, c.globalStart])).toEqual([["one", 13], ["two", 19]]);
  });

  it("uses the pipeline's order when clips were never reordered by hand", () => {
    const out = carryOverLooks(timeline([old("a"), old("b")]), timeline([gen("b"), gen("a")]));
    expect(videos(out)).toEqual(["b.mp4", "a.mp4"]);
  });

  it("keeps a hand-made order, with a newly generated clip after its neighbor", () => {
    const prev = { ...timeline([old("b"), old("a")]), manualOrder: true };
    const out = carryOverLooks(prev, timeline([gen("a"), gen("new"), gen("b")]));
    expect(videos(out)).toEqual(["b.mp4", "a.mp4", "new.mp4"]);
    expect(out.manualOrder).toBe(true);
  });

  it("reads the hand-order flag back from a saved timeline", () => {
    const saved = toManifest("Trip", { ...timeline([seg("a")]), manualOrder: true });
    expect(timelineFromEditorState(saved)?.manualOrder).toBe(true);
  });
});

describe("carryOverLooks", () => {
  const line =(text: string, font_size?: number) => ({ text, ...(font_size ? { style: { font_size } } : {}) });

  it("keeps the editor's looks when the pipeline rebuilds the timeline", () => {
    const prev: TimelineData = {
      segments: [seg("old-a", { label: "intro", video: "assets/video/intro.mp4", volume: 0.4 }), seg("old-b", { label: "leg" })],
      subtitles: [
        { id: "c1", segmentId: "old-b", start: 0, end: 1, text: "hello", style: { font_size: 90 } },
        { id: "c2", segmentId: "old-b", start: 1, end: 2, text: "bye", style: { font_size: 90 } },
      ],
      texts: [
        { id: "t1", segmentId: "old-a", start: 0, end: 3, kind: "intro", position: "top", title: line("Trip", 120), subtitle: { ...line(""), margin_top: 40 } },
        { id: "t2", segmentId: "old-b", start: 1, end: 2, title: line("Mine"), subtitle: line("") },
      ],
      music: { path: "m.mp3", label: "m", volume: 0.3 },
    };
    const next: TimelineData = {
      segments: [seg("a", { label: "intro", video: "assets/video/intro.mp4" }), seg("b", { label: "leg", video: "other.mp4" })],
      subtitles: [{ id: "n1", segmentId: "b", start: 0, end: 1, text: "new line" }],
      texts: [{ id: "n2", segmentId: "a", start: 0, end: 3, kind: "intro", title: line("New trip"), subtitle: line("") }],
      music: null,
    };
    const out = carryOverLooks(prev, next);
    expect(out.segments[0].volume).toBe(0.4);
    expect(out.subtitles[0].style).toEqual({ font_size: 90 });
    expect(out.texts[0]).toMatchObject({ position: "top", title: { text: "New trip", style: { font_size: 120 } }, subtitle: { margin_top: 40 } });
    expect(out.texts[1]).toMatchObject({ segmentId: out.segments[1].id, title: { text: "Mine" } });
    expect(out.music?.path).toBe("m.mp3");
  });
});
