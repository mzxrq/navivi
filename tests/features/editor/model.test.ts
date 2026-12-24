import { describe, expect, it } from "vitest";
import {
  Segment,
  Sound,
  TimelineData,
  anchorCue,
  autoArrange,
  afterRender,
  clipKey,
  mergeRender,
  userEdit,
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
  dropTarget,
  insertFootage,
  replaceFootage,
  restoreFootage,
  segmentLength,
  SubtitleCue,
  narrationStart,
  placedCues,
  removeClip,
  snapShift,
  edgeScrollStep,
  snapTime,
  splitAt,
  withVoiceCues,
  withVoiceInSync,
  moveVoice,
  setCuesLinked,
  Overlay,
  overlayFrame,
  overlayStartAt,
  placedOverlays,
  addSound,
  splitSound,
  duplicateSound,
  splitMusic,
  musicParts,
  musicVolumeAt,
  removeMusicPart,
  patchMusicPart,
  layerCount,
  addLayer,
  removeLayer,
  removeTrack,
  showTrack,
  moveRow,
  orderedRows,
  soundStartAt,
} from "../../../src/features/editor/model";
import { legOf, narrationOf, refreshStopMedia, routeClipOf, stopIndexOf } from "../../../src/services/stopRegen";
import { chapterList } from "../../../src/features/editor/chapters";

const seg = (id: string, over: Partial<Segment> = {}): Segment => ({
  id,
  label: id,
  kind: "custom",
  video: `assets/video/${id}.mp4`,
  videoDuration: 10,
  trimIn: 0,
  trimOut: 10,
  fadeIntoNext: 0,
  ...over,
});
const voice = (clip: string, at: number, length: number, over: Partial<Sound> = {}): Sound => ({
  id: `voice-${clip}`, path: `${clip}.wav`, label: clip, track: -1, role: "voice", link: { clip, at }, trimIn: 0, length, duration: length, volume: 1, ...over,
});

const timeline = (segments: Segment[], sounds?: Sound[]): TimelineData => ({ ...emptyTimeline(), segments, ...(sounds ? { sounds } : {}) });

describe("layout", () => {
  it("places clips one after another; narration that runs past its video makes the clip longer", () => {
    const { placed, total } = layout(timeline([seg("a"), seg("b", { trimOut: 5 })], [voice("b", 2, 9)]));
    expect(placed.map((p) => [p.start, p.length])).toEqual([
      [0, 10],
      [10, 11.5],
    ]);
    expect(total).toBe(21.5);
  });

  it("a clip whose length the user set does not follow its voice", () => {
    expect(layout(timeline([seg("a", { trimOut: 5, ownLength: true }), seg("b", { trimOut: 5, ownLength: true, heldLength: 7 })], [voice("a", 0, 9), voice("b", 0, 9)])).total).toBe(12);
  });

  it("leaves a pause after a voice that ends with its clip, before the next one speaks", () => {
    const { placed } = layout(timeline([seg("a"), seg("b")], [voice("a", 2, 8)]));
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
    const narrated = timeline([seg("a", { trimOut: 12, videoDuration: 12 })], [voice("a", 1, 10)]);
    const cues = autoTimeBlocks(narrated, ["aaaa", "bbbb"]);
    expect(cues).toHaveLength(2);
    expect(cues.map((c) => [c.voice, c.start, c.end])).toEqual([["voice-a", 0, 5], ["voice-a", 5, 10]]);
    expect(placedCues({ ...narrated, subtitles: cues }, layout(narrated).placed).map((c) => [c.globalStart, c.globalEnd])).toEqual([[1, 6], [6, 11]]);
  });

  it("returns nothing when there is nothing to place", () => {
    expect(autoTimeBlocks(emptyTimeline(), ["a"])).toEqual([]);
    expect(autoTimeBlocks(two, [])).toEqual([]);
  });
});

describe("timeline.json", () => {
  const edited: TimelineData = {
    segments: [seg("a", { trimIn: 1, trimOut: 6 })],
    sounds: [voice("a", 1, 4)],
    subtitles: [{ id: "c1", segmentId: "a", start: 1, end: 3, text: "hello" }],
    texts: [],
    music: { path: "assets/audio/music/bed.mp3", label: "bed", volume: 0.3 },
  };

  it("keeps the whole editor state, so the next open gives the same timeline back", () => {
    expect(timelineFromEditorState(toManifest("Trip", edited))).toEqual(edited);
  });

  it("writes what the exporter reads: trim, narration and global subtitle times", () => {
    const manifest = toManifest("Trip", edited);
    expect(manifest.video_tracks[0]).toMatchObject({ file_path: "assets/video/a.mp4", trim_in: 1, trim_out: 6 });
    expect(manifest.sounds).toEqual([{ path: "a.wav", start: 1, trimIn: 0, length: 4, volume: 1, role: "voice" }]);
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
    expect(built.segments[0]).toMatchObject({ kind: "route", videoDuration: 12, trimOut: 12, fadeIntoNext: 0.8 });
    expect(built.sounds).toMatchObject([{ length: 7, link: { clip: built.segments[0].id, at: 0.5 } }]);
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
    // the overview keeps its video length; the voice is not muxed onto it
    expect(layout(built).total).toBe(20);
    const manifest = toManifest("Trip", built);
    expect(manifest.sounds).toEqual([{ path: "assets/audio/overview.wav", start: 0.5, trimIn: 0, length: 18, volume: 1, role: "voice" }]);
  });
});

describe("carryOverLooks", () => {
  const line = (text: string, font_size?: number) => ({ text, ...(font_size ? { style: { font_size } } : {}) });

  it("keeps the editor's looks when the pipeline rebuilds the timeline", () => {
    const prev: TimelineData = {
      segments: [seg("old-a", { label: "intro", video: "assets/video/intro.mp4" }), seg("old-b", { label: "leg" })],
      sounds: [voice("old-a", 0, 5, { volume: 0.4, muted: true }), { id: "mine", path: "bell.mp3", label: "bell", track: 0, link: { clip: "old-b", at: 1 }, trimIn: 0, length: 2, duration: 2, volume: 1 }],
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
      sounds: [voice("a", 0, 6)],
      subtitles: [{ id: "n1", segmentId: "b", start: 0, end: 1, text: "new line" }],
      texts: [{ id: "n2", segmentId: "a", start: 0, end: 3, kind: "intro", title: line("New trip"), subtitle: line("") }],
      music: null,
    };
    const out = carryOverLooks(prev, next);
    expect(out.sounds).toEqual([
      voice("a", 0, 6, { volume: 0.4, muted: true }),
      expect.objectContaining({ id: "mine", link: { clip: "b", at: 1 } }),
    ]);
    expect(out.subtitles[0].style).toEqual({ font_size: 90 });
    expect(out.texts[0]).toMatchObject({ position: "top", title: { text: "New trip", style: { font_size: 120 } }, subtitle: { margin_top: 40 } });
    expect(out.texts[1]).toMatchObject({ segmentId: "b", title: { text: "Mine" } });
    expect(out.music?.path).toBe("m.mp3");
  });
});

describe("edits survive a re-render", () => {
  const clip = (id: string, file: string, over: Partial<Segment> = {}) => seg(id, { label: file, video: `assets/video/${file}.mp4`, ...over });
  const intro = "00_intro", gate = "04_attraction_01_Gate", walk = "02_waypoint_02_Falls", falls = "04_attraction_02_Falls";
  const mine = (over: Partial<TimelineData> = {}): TimelineData => ({
    ...timeline([clip("o3", falls, { trimIn: 2, trimOut: 7, volume: 0.3 }), clip("o1", intro), clip("o2", gate)]),
    customized: true,
    removed: [clipKey(`assets/video/${walk}.mp4`)],
    ...over,
  });
  const rendered = () => timeline([clip("n1", intro), clip("n2", gate), clip("n3", walk), clip("n4", falls)]);
  const files = (t: TimelineData) => t.segments.map((s) => s.label);

  it("identifies a clip by what it shows, not by its number", () => {
    expect(clipKey("assets/video/04_attraction_07_Gate.mp4")).toBe(clipKey("assets/video/04_attraction_01_Gate.mp4"));
    expect(clipKey("assets/video/02_waypoint_01_Falls.mp4")).not.toBe(clipKey("assets/video/04_attraction_01_Falls.mp4"));
    expect(clipKey("assets/video/02_waypoint_01_Falls_cont2.mp4")).not.toBe(clipKey("assets/video/02_waypoint_01_Falls.mp4"));
    expect(clipKey(".navivi/sub_course/assets/video/04_attraction_01_Gate.mp4")).not.toBe(clipKey("assets/video/04_attraction_01_Gate.mp4"));
  });

  it("keeps the user's order, trim, volume and deletions", () => {
    const out = mergeRender(mine(), rendered());
    expect(files(out)).toEqual([falls, intro, gate]);
    expect(out.segments[0]).toMatchObject({ trimIn: 2, trimOut: 7, volume: 0.3 });
    expect(out.customized).toBe(true);
  });

  it("takes the new file and length, keeping an untrimmed clip untrimmed", () => {
    const next = rendered();
    next.segments[1] = clip("n2", "04_attraction_05_Gate", { videoDuration: 14, trimOut: 14 });
    const out = mergeRender(mine(), next);
    expect(out.segments[2]).toMatchObject({ video: "assets/video/04_attraction_05_Gate.mp4", videoDuration: 14, trimOut: 14 });
  });

  it("clamps a trim to a clip that came back shorter", () => {
    const next = rendered();
    next.segments[3] = clip("n4", falls, { videoDuration: 5, trimOut: 5 });
    expect(mergeRender(mine(), next).segments[0]).toMatchObject({ trimIn: 2, trimOut: 5 });
  });

  it("puts a new stop's clip after the clip it follows in the render", () => {
    const next = rendered();
    next.segments.splice(2, 0, clip("n9", "04_attraction_02_Shrine"));
    expect(files(mergeRender(mine(), next))).toEqual([falls, intro, gate, "04_attraction_02_Shrine"]);
  });

  it("drops the clips of a stop deleted on the map, with their subtitles", () => {
    const next = rendered();
    next.segments = next.segments.filter((s) => s.label !== gate);
    const out = mergeRender(mine({ subtitles: [{ id: "c", segmentId: "o2", start: 0, end: 1, text: "gate" }] }), next);
    expect(files(out)).toEqual([falls, intro]);
    expect(out.subtitles).toEqual([]);
  });

  it("keeps clips the user added", () => {
    const prev = mine();
    prev.segments.splice(1, 0, seg("mine", { video: "assets/video/custom/IMG_1234.mp4" }));
    expect(files(mergeRender(prev, rendered()))).toEqual([falls, "mine", intro, gate]);
  });

  it("keeps both halves when two clips share one file", () => {
    const prev = mine();
    prev.segments.push(clip("o5", falls, { trimIn: 8, trimOut: 10 }));
    expect(files(mergeRender(prev, rendered()))).toEqual([falls, intro, gate, falls]);
  });

  it("keeps two stops with the same name apart", () => {
    const a = "04_attraction_03_View", b = "04_attraction_08_View";
    const prev = { ...timeline([clip("o2", b, { trimIn: 4 }), clip("o1", a, { trimIn: 1 })]), customized: true };
    const out = mergeRender(prev, timeline([clip("n1", a), clip("n2", b)]));
    expect(out.segments.map((s) => [s.video, s.trimIn])).toEqual([[`assets/video/${b}.mp4`, 4], [`assets/video/${a}.mp4`, 1]]);
  });

  it("deleting one of two same-named stops' clips keeps the other", () => {
    const a = "04_attraction_03_View", b = "04_attraction_08_View";
    const before = timeline([clip("n1", a), clip("n2", b)]);
    const mine = userEdit(before, { ...before, segments: [before.segments[0]] });
    expect(mergeRender(mine, before).segments.map((s) => s.video)).toEqual([`assets/video/${a}.mp4`]);
  });

  it("keeps edited subtitles while the render's own are the same, and takes the new ones when they changed", () => {
    const next = rendered();
    next.segments[1].gen = "same";
    next.subtitles = [{ id: "g", segmentId: "n2", start: 0, end: 1, text: "generated" }];
    const prev = mine({ subtitles: [{ id: "e", segmentId: "o2", start: 0, end: 1, text: "my wording" }] });
    prev.segments[2].gen = "same";
    expect(mergeRender(prev, next).subtitles.map((c) => c.text)).toEqual(["my wording"]);
    prev.segments[2].gen = "older";
    expect(mergeRender(prev, next).subtitles.map((c) => c.text)).toEqual(["generated"]);
  });

  it("does not bring back music the user removed", () => {
    expect(mergeRender(mine(), { ...rendered(), music: { path: "m.mp3", label: "m", volume: 1 } }).music).toBeNull();
  });

  it("follows the render's order until the user has customized the timeline", () => {
    const prev = { ...mine(), customized: false, removed: undefined };
    expect(files(afterRender(prev, rendered()))).toEqual([intro, gate, walk, falls]);
    expect(files(afterRender(mine(), rendered()))).toEqual([falls, intro, gate]);
  });

  it("marks an edit as the user's and remembers which generated clips they deleted", () => {
    const before = rendered();
    const after = { ...before, segments: before.segments.filter((s) => s.id !== "n3") };
    expect(userEdit(before, after)).toMatchObject({ customized: true, removed: [clipKey(`assets/video/${walk}.mp4`)] });
  });

  it("does not count one deleted half as a deleted clip", () => {
    const before = timeline([clip("a", falls), clip("b", falls)]);
    expect(userEdit(before, { ...before, segments: [before.segments[0]] }).removed).toEqual([]);
  });

  it("saves and reloads the flag and the deletions", () => {
    const back = timelineFromEditorState(JSON.parse(JSON.stringify(toManifest("p", mine()))));
    expect(back).toMatchObject({ customized: true, removed: mine().removed });
  });

  it("treats a timeline saved before this existed as customized when a clip was trimmed", () => {
    const old = (trimIn: number) => timelineFromEditorState({ editor: { version: 1, segments: [clip("a", gate, { trimIn })] } });
    expect(old(2)?.customized).toBe(true);
    expect(old(0)?.customized).toBeFalsy();
  });

  it("marks each clip read from the pipeline with what the render produced for it", async () => {
    const raw = (text: string) => ({ video_tracks: [{ file_path: "a.mp4", subtitles: [{ start: 0, end: 1, text }] }] });
    const read = async (text: string) => (await timelineFromPipeline(raw(text), async () => 10)).segments[0].gen;
    expect(await read("one")).toBe(await read("one"));
    expect(await read("one")).not.toBe(await read("two"));
  });
});

describe("footage from the media panel", () => {
  const gen = (id: string, file: string, over: Partial<Segment> = {}) =>
    seg(id, { label: file, kind: "attraction", video: `assets/video/${file}.mp4`, gen: "v1", audio: `assets/audio/${file}.wav`, audioDuration: 7.5, ...over });
  const falls = "04_attraction_02_Falls";
  const phone = { rel: "assets/video/custom/IMG_1234.mp4", duration: 4, name: "IMG_1234" };
  const start = (): TimelineData => ({
    ...timeline([gen("a", falls, { extraAudio: "assets/audio/old.wav" }), gen("b", "99_outro", { kind: "outro" })]),
    subtitles: [{ id: "c", segmentId: "a", start: 0, end: 1, text: "old words" }],
  });
  const replaced = () => userEdit(start(), replaceFootage(start(), "a", phone));

  it("replacing keeps the clip's length, narration and subtitles", () => {
    const out = replaceFootage(start(), "a", phone);
    const s = out.segments[0];
    expect(s).toMatchObject({ id: "a", label: falls, video: phone.rel, videoDuration: 4, trimIn: 0, trimOut: 4, replacedFrom: `assets/video/${falls}.mp4`, audio: `assets/audio/${falls}.wav` });
    expect(s.extraAudio).toBeUndefined();
    expect(segmentLength(s)).toBeCloseTo(segmentLength(start().segments[0]));
    expect(out.subtitles).toEqual(start().subtitles);
  });

  it("footage longer than the clip is trimmed to it", () => {
    const t = timeline([gen("a", falls, { audio: undefined, audioDuration: undefined, videoDuration: 6, trimOut: 6 })]);
    expect(replaceFootage(t, "a", { ...phone, duration: 30 }).segments[0]).toMatchObject({ trimOut: 6, videoDuration: 30 });
  });

  it("replacing twice still remembers the generated file", () => {
    const twice = replaceFootage(replaceFootage(start(), "a", phone), "a", { ...phone, rel: "assets/video/custom/other.mp4" });
    expect(twice.segments[0].replacedFrom).toBe(`assets/video/${falls}.mp4`);
  });

  it("replacing a clip the user added records no generated file", () => {
    const t = insertFootage(timeline([]), 0, phone);
    expect(replaceFootage(t, t.segments[0].id, { ...phone, rel: "assets/video/custom/other.mp4" }).segments[0].replacedFrom).toBeUndefined();
  });

  it("replacing is not a deletion of the generated clip", () => {
    expect(replaced().removed).toEqual([]);
  });

  it("a re-render keeps the footage and takes the new narration, even after the stop was renumbered", () => {
    const moved = "04_attraction_05_Falls";
    const next: TimelineData = {
      ...timeline([gen("n1", moved, { gen: "v2", audioDuration: 9, videoDuration: 12, trimOut: 12, extraAudio: "assets/audio/old.wav" }), gen("n2", "99_outro", { kind: "outro" })]),
      subtitles: [{ id: "n", segmentId: "n1", start: 0, end: 1, text: "new words" }],
    };
    const out = mergeRender(replaced(), next);
    expect(out.segments).toHaveLength(2);
    expect(out.segments[0]).toMatchObject({ video: phone.rel, videoDuration: 4, trimIn: 0, trimOut: 4, replacedFrom: `assets/video/${moved}.mp4`, audio: `assets/audio/${moved}.wav`, audioDuration: 9 });
    expect(out.segments[0].extraAudio).toBeUndefined();
    expect(out.subtitles.map((c) => c.text)).toEqual(["new words"]);
  });

  it("a re-render's burned-in title is drawn over the replaced picture", () => {
    const prev = userEdit(start(), replaceFootage(start(), "b", phone));
    const outro = gen("n2", "99_outro", { kind: "outro", gen: "v2" });
    const next: TimelineData = { ...timeline([gen("n1", falls), outro]), texts: [{ id: "t", segmentId: "n2", start: 0, end: 2, kind: "outro", burned_in: true, title: { text: "Bye" }, subtitle: { text: "" } }] };
    expect(mergeRender(prev, next).texts.map((x) => [x.title.text, !!x.burned_in])).toEqual([["Bye", false]]);
  });

  it("a generated clip dragged in a second time stays silent after a re-render", () => {
    const before = start();
    const prev = userEdit(before, insertFootage(before, 2, { rel: `assets/video/${falls}.mp4`, duration: 10, name: "Falls" }));
    const out = mergeRender(prev, start());
    expect(out.segments.map((s) => s.audio)).toEqual([`assets/audio/${falls}.wav`, "assets/audio/99_outro.wav", undefined]);
  });

  it("deleting the generated clip still counts while a dragged-in copy of its file remains", () => {
    const before = insertFootage(start(), 2, { rel: `assets/video/${falls}.mp4`, duration: 10, name: "Falls" });
    const after = userEdit(before, { ...before, segments: before.segments.filter((s) => s.id !== "a") });
    expect(mergeRender(after, start()).segments.map((s) => s.id)).not.toContain("a");
    expect(mergeRender(after, start()).segments.filter((s) => s.audio?.includes("Falls"))).toEqual([]);
  });

  it("auto edit keeps a replaced clip at its stop", () => {
    expect(autoArrange(replaced()).segments.map((s) => s.id)).toEqual(["a", "b"]);
  });

  it("inserting puts the footage at the asked place", () => {
    expect(insertFootage(start(), 1, phone).segments.map((s) => s.video)).toEqual([`assets/video/${falls}.mp4`, phone.rel, "assets/video/99_outro.mp4"]);
  });

  it("the generated clip can be put back", () => {
    const out = restoreFootage(replaced(), "a", 10).segments[0];
    expect(out).toMatchObject({ video: `assets/video/${falls}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10 });
    expect(out.replacedFrom).toBeUndefined();
    expect(out.heldLength).toBeUndefined();
  });
});

describe("a replaced clip is still its stop's clip", () => {
  const s = (file: string) => ({ video: "assets/video/custom/IMG_1.mp4", replacedFrom: `assets/video/${file}.mp4` });

  it("for the make-again menu", () => {
    expect(stopIndexOf(s("04_attraction_02_Falls"))).toBe(2);
    expect(legOf(s("02_waypoint_03_Falls"))).toBe(3);
    expect(routeClipOf(s("99_outro"))).toBe("outro");
    expect(narrationOf(s("04_attraction_02_Falls"))).toBe("attraction");
  });

  it("for the chapter list", () => {
    const t = timeline([
      seg("i", { kind: "intro", videoDuration: 20, trimOut: 20 }),
      seg("o", { kind: "overview", videoDuration: 20, trimOut: 20 }),
      seg("f", { kind: "attraction", videoDuration: 20, trimOut: 20, ...s("04_attraction_02_Falls") }),
    ]);
    expect(chapterList(t, ["Falls"], { intro: "Start", overview: "Route" })).toContain("0:40 Falls");
  });
});

describe("where dropped footage lands", () => {
  const placed = layout(timeline([seg("a"), seg("b")])).placed;

  it.each([
    [0.5, { insert: 0 }],
    [5, { replace: "a" }],
    [9, { insert: 1 }],
    [11, { insert: 1 }],
    [15, { replace: "b" }],
    [19.5, { insert: 2 }],
    [99, { insert: 2 }],
  ])("at %ss", (time, target) => {
    expect(dropTarget(placed, time)).toEqual(target);
  });

  it("on an empty track", () => {
    expect(dropTarget([], 3)).toEqual({ insert: 0 });
  });
});

describe("cutting", () => {
  const leg = "02_waypoint_02_Falls";
  const clip = (id: string, file: string, over: Partial<Segment> = {}) => seg(id, { label: file, kind: "route", video: `assets/video/${file}.mp4`, gen: "v1", ...over });
  const voiced = (over: Partial<Segment> = {}) =>
    clip("leg", leg, { videoDuration: 20, trimOut: 20, audio: "v.wav", audioDuration: 12, audioOffset: 2, subtitleFile: "v.srt", ...over });
  const cue = (id: string, start: number, end: number): SubtitleCue => ({ id, segmentId: "leg", start, end, text: id });
  const start = (over: Partial<Segment> = {}): TimelineData => ({
    ...timeline([clip("intro", "00_intro"), voiced(over), clip("outro", "99_outro")]),
    subtitles: [cue("early", 3, 6), cue("late", 11, 13)],
  });
  const cut = (t: TimelineData, at: number) => splitAt(t, at)!;
  const voiceStart = (t: TimelineData) => {
    const p = layout(t).placed.find((x) => x.seg.audio)!;
    return narrationStart(p);
  };
  const globalCues = (t: TimelineData) => placedCues(t, layout(t).placed).map((c) => [c.text, +c.globalStart.toFixed(2)]);

  it("splits the clip under the playhead into two pieces of the same file", () => {
    const out = cut(start(), 18);
    expect(out.segments.map((s) => [s.video, s.trimIn, s.trimOut, !!s.cont])).toEqual([
      ["assets/video/00_intro.mp4", 0, 10, false],
      [`assets/video/${leg}.mp4`, 0, 8, false],
      [`assets/video/${leg}.mp4`, 8, 20, true],
      ["assets/video/99_outro.mp4", 0, 10, false],
    ]);
  });

  it("changes nothing about the video's timing", () => {
    const out = cut(start(), 18);
    expect(layout(out).total).toBeCloseTo(layout(start()).total);
    expect(voiceStart(out)).toBeCloseTo(12);
    expect(globalCues(out)).toEqual(globalCues(start()));
  });

  it("gives the voice to the left piece only", () => {
    const [, a, b] = cut(start(), 18).segments;
    expect([a.audio, a.subtitleFile, b.audio, b.subtitleFile]).toEqual(["v.wav", "v.srt", undefined, undefined]);
  });

  it("puts each subtitle on the piece holding its midpoint", () => {
    const out = cut(start(), 18);
    const [, a, b] = out.segments;
    expect(out.subtitles.map((c) => [c.id, c.segmentId])).toEqual([["early", a.id], ["late", b.id]]);
  });

  it("puts a title on the piece holding its midpoint", () => {
    const t = { ...start(), texts: [{ id: "t", segmentId: "leg", start: 12, end: 15, title: { text: "x" }, subtitle: { text: "" } }] };
    const out = cut(t, 18);
    expect(out.texts[0]).toMatchObject({ segmentId: out.segments[2].id, start: 4, end: 7 });
  });

  it("keeps the dissolve on the right piece", () => {
    const [, a, b] = cut(start({ fadeIntoNext: 0.8 }), 18).segments;
    expect([a.fadeIntoNext, b.fadeIntoNext]).toEqual([0, 0.8]);
  });

  it("splits a held length between the pieces", () => {
    const t = timeline([clip("a", leg, { videoDuration: 8, trimOut: 8, heldLength: 11 })]);
    expect(layout(cut(t, 3)).placed.map((p) => p.length)).toEqual([3, 8]);
  });

  it.each([10.2, 29.9, 999])("refuses to cut too close to an edge or outside (%ss)", (at) => {
    expect(splitAt(start(), at)).toBeNull();
  });

  it("refuses to cut a held last frame", () => {
    expect(splitAt(timeline([clip("a", leg, { videoDuration: 5, trimOut: 5, heldLength: 12 })]), 8)).toBeNull();
  });

  it("removing 5 s from the middle shortens the leg and leaves the voice on its frame", () => {
    let t = cut(cut(start(), 18), 23);
    t = removeClip(t, t.segments[2].id);
    expect(layout(t).placed.slice(1, -1).reduce((n, p) => n + p.length, 0)).toBeCloseTo(15);
    expect(voiceStart(t)).toBeCloseTo(12);
    expect(t.segments.filter((s) => s.audio)).toHaveLength(1);
  });

  it("the last piece holds its frame when the voice is longer than what is left", () => {
    let t = cut(start(), 18);
    t = removeClip(t, t.segments[2].id);
    expect(layout(t).placed[1].length).toBeCloseTo(14.5);
    t = cut(cut(start(), 15), 25);
    t = removeClip(t, t.segments[2].id);
    expect(layout(t).placed.slice(1, -1).map((p) => +p.length.toFixed(2))).toEqual([5, 9.5]);
  });

  it("removing a clip before a split leg moves its voice with it", () => {
    const t = removeClip(cut(start(), 18), "intro");
    expect(voiceStart(t)).toBeCloseTo(2);
  });

  it("removing the piece that owns the voice hands it to the other piece, on the same frame", () => {
    let t = cut(start({ audioOffset: 6, audioDuration: 8 }), 14);
    t = removeClip(t, "leg");
    const b = t.segments[1];
    expect(b).toMatchObject({ audio: "v.wav", subtitleFile: "v.srt", audioOffset: 2, trimIn: 4 });
    expect(b.cont).toBeFalsy();
  });

  it("a voice that began over the removed piece starts with the other one, its subtitles with it", () => {
    let t = cut(start(), 18);
    t = removeClip(t, "leg");
    expect(t.segments[1]).toMatchObject({ audio: "v.wav", audioOffset: 0 });
    expect(globalCues(t)).toEqual([["early", 11], ["late", 19]]);
  });

  it("subtitles over a removed silent piece stay with the voice; its titles go", () => {
    const base = { ...start(), texts: [{ id: "t", segmentId: "leg", start: 12, end: 15, title: { text: "x" }, subtitle: { text: "" } }] };
    let t = cut(base, 18);
    t = removeClip(t, t.segments[2].id);
    expect(t.subtitles.map((c) => [c.id, c.segmentId])).toEqual([["early", "leg"], ["late", "leg"]]);
    expect(t.texts).toEqual([]);
  });

  it("removing a clip that was never split removes its voice and subtitles", () => {
    const t = removeClip(start(), "leg");
    expect(t.segments.map((s) => s.id)).toEqual(["intro", "outro"]);
    expect(t.subtitles).toEqual([]);
  });

  it("the export plays a voice that crosses a cut as one piece, at its time", () => {
    const m = toManifest("p", cut(start(), 18));
    expect(m.video_tracks.map((v) => v.audio_path)).toEqual([null, null, null, null]);
    expect(m.unlinked_audio).toEqual([{ path: "v.wav", start: 12, volume: 1 }]);
    expect(m.video_tracks.map((v) => v.duration)).toEqual([10, 8, 12, 10]);
  });

  const rendered = (gen: string, text: string): TimelineData => ({
    ...timeline([clip("n0", "00_intro"), { ...voiced(), id: "n1", gen }, clip("n2", "99_outro")]),
    subtitles: [{ ...cue("early", 3, 6), segmentId: "n1", text }, { ...cue("late", 11, 13), segmentId: "n1", text: `${text} 2` }],
  });

  it("a re-render does not give the voice to the second piece", () => {
    const out = mergeRender(userEdit(start(), cut(start(), 18)), rendered("v1", "early"));
    expect(out.segments.map((s) => s.audio)).toEqual([undefined, "v.wav", undefined, undefined]);
    expect(out.subtitles).toHaveLength(2);
  });

  it("new narration from a re-render goes on once, its subtitles over both pieces", () => {
    const out = mergeRender(userEdit(start(), cut(start(), 18)), rendered("v2", "new"));
    expect(out.segments.filter((s) => s.audio)).toHaveLength(1);
    expect(out.subtitles.map((c) => [c.text, c.segmentId])).toEqual([["new", out.segments[1].id], ["new 2", out.segments[2].id]]);
  });

  it("a re-render does not give a duplicated clip its voice back", () => {
    const before = start();
    const copy = { ...before.segments[1], id: "copy", audio: undefined, audioDuration: undefined, audioOffset: 0, subtitleFile: undefined };
    const prev = userEdit(before, { ...before, segments: [...before.segments, copy] });
    expect(mergeRender(prev, rendered("v2", "new")).segments.filter((s) => s.audio)).toHaveLength(1);
  });

  it("making the voice again replaces the subtitles on every piece", async () => {
    const t = cut(start({ audio: "04_attraction_02_Falls.wav" }), 18);
    const srt = "1\n00:00:01,000 --> 00:00:04,000\nnew a\n\n2\n00:00:09,000 --> 00:00:11,000\nnew b\n";
    const out = await refreshStopMedia(t, 2, "voice", { probe: async () => 12, readText: async () => srt });
    expect(out!.subtitles.map((c) => [c.text, c.segmentId])).toEqual([["new a", "leg"], ["new b", t.segments[2].id]]);
  });

  const lag = (t: TimelineData) => globalCues(t).map(([text, at]) => [text, +((at as number) - voiceStart(t)).toFixed(2)]);

  it.each([
    ["out-point", { trimOut: 3 }],
    ["in-point", { trimIn: 4 }],
  ])("trimming the left piece's %s keeps the subtitles on the words", (_edge, patch) => {
    const before = cut(start(), 18);
    const trimmed = { ...before, segments: before.segments.map((s) => (s.id === "leg" ? { ...s, ...patch } : s)) };
    expect(lag(withVoiceInSync(before, trimmed))).toEqual(lag(before));
  });

  it("subtitles the user moved themselves are left where they put them", () => {
    const before = cut(start(), 18);
    const moved = { ...before, subtitles: before.subtitles.map((c) => ({ ...c, start: c.start + 1 })) };
    expect(withVoiceInSync(before, moved)).toBe(moved);
  });

  it("footage inserted at the cut plays under the voice", () => {
    const before = cut(start(), 18);
    const t = withVoiceInSync(before, insertFootage(before, 2, { rel: "x.mp4", duration: 4, name: "x" }));
    expect(layout(t).placed.map((p) => +p.length.toFixed(2))).toEqual([10, 8, 4, 12, 10]);
    expect(lag(t)).toEqual(lag(before));
  });

  it("a duplicate of the left piece plays under the voice", () => {
    const before = cut(start(), 18);
    const copy = { ...before.segments[1], id: "copy", audio: undefined, audioDuration: undefined, audioOffset: 0, subtitleFile: undefined };
    const segments = [...before.segments];
    segments.splice(2, 0, copy);
    const t = withVoiceInSync(before, { ...before, segments });
    expect(layout(t).placed[1].length).toBeCloseTo(8);
    expect(lag(t)).toEqual(lag(before));
  });

  it("removing the piece that owns the voice hands it past inserted footage to the other piece", () => {
    const before = cut(start(), 18);
    const t = removeClip(insertFootage(before, 2, { rel: "x.mp4", duration: 4, name: "x" }), "leg");
    expect(t.segments.find((s) => s.audio)?.video).toBe(`assets/video/${leg}.mp4`);
  });

  it("unlinking and linking a split clip's voice changes nothing", () => {
    const t = cut(start({ audioDuration: 25 }), 18);
    expect(layout(linkAudio(unlinkAudio(t, "leg"), "leg")).placed.map((p) => p.length)).toEqual(layout(t).placed.map((p) => p.length));
  });

  it("replacing a piece's picture keeps that piece's length", () => {
    const t = replaceFootage(cut(start(), 18), "leg", { rel: "x.mp4", duration: 30, name: "x" });
    expect(layout(t).placed[1].length).toBeCloseTo(8);
    expect(layout(t).total).toBeCloseTo(40);
  });

  it("subtitles read again from the narration spread over the pieces", () => {
    const t = cut(start(), 18);
    const out = withVoiceCues(t, "leg", [{ start: 1, end: 4, text: "a" }, { start: 9, end: 11, text: "b" }]);
    expect(out.subtitles.map((c) => [c.text, c.segmentId])).toEqual([["a", "leg"], ["b", t.segments[2].id]]);
  });
});

describe("snapping", () => {
  it("takes the nearest target within reach", () => {
    expect(snapTime(9.9, [0, 10, 10.15], 0.2)).toBe(10);
  });
  it("leaves a time with nothing in reach alone", () => {
    expect(snapTime(9, [0, 10], 0.2)).toBe(9);
  });
  it("moves an item so whichever edge is closest lands on a target", () => {
    expect(snapShift(1.9, [3, 7], [9], 0.2)).toBeCloseTo(2);
    expect(snapShift(1, [3, 7], [9], 0.2)).toBe(1);
  });
  it("scrolls while dragging near an edge, faster closer to it", () => {
    expect(edgeScrollStep(500, 0, 1000)).toBe(0);
    expect(edgeScrollStep(990, 0, 1000)).toBeGreaterThan(edgeScrollStep(960, 0, 1000));
    expect(edgeScrollStep(960, 0, 1000)).toBeGreaterThan(0);
    expect(edgeScrollStep(10, 0, 1000)).toBeLessThan(0);
    expect(edgeScrollStep(2000, 0, 1000)).toBe(24);
  });
});

describe("overlays", () => {
  const over = (id: string, segmentId: string, start: number, end: number, more: Partial<Overlay> = {}): Overlay => ({
    id, segmentId, start, end, kind: "image", path: `assets/image/overlays/${id}.png`, x: 100, y: 40, width: 400, height: 120, ...more,
  });
  const withOverlays = (segments: Segment[], overlays: Overlay[]): TimelineData => ({ ...timeline(segments), overlays });

  it("exports each at its time on the whole video, cut where its clip ends", () => {
    const m = toManifest("p", withOverlays([seg("a"), seg("b", { trimOut: 6 })], [
      over("one", "b", 4, 9, { opacity: 0.5, animIn: "slide", animOut: "fade" }),
      over("gone", "b", 7, 9),
    ]));
    expect(m.overlays).toEqual([
      { path: "assets/image/overlays/one.png", start: 14, end: 16, x: 100, y: 40, width: 400, height: 120, opacity: 0.5, animIn: "slide", animOut: "fade" },
    ]);
  });

  it("keeps an overlay's own end past a trim, so un-trimming brings it back", () => {
    const t = withOverlays([seg("a", { trimOut: 3 })], [over("one", "a", 1, 5)]);
    expect(placedOverlays(t, layout(t).placed)[0].globalEnd).toBe(3);
    const back = { ...t, segments: [seg("a")] };
    expect(placedOverlays(back, layout(back).placed)[0].globalEnd).toBe(5);
  });

  it("survives saving and reopening the editor", () => {
    const t = withOverlays([seg("a")], [over("one", "a", 1, 5)]);
    expect(timelineFromEditorState(JSON.parse(JSON.stringify(toManifest("p", t))))?.overlays).toEqual(t.overlays);
  });

  it("splits with its clip: the part after the cut goes to the second piece", () => {
    const t = withOverlays([seg("a")], [over("over", "a", 2, 8, { animIn: "fade", animOut: "fade" }), over("late", "a", 7, 9)]);
    const cut = splitAt(t, 5)!;
    const right = cut.segments[1].id;
    expect(cut.overlays!.map((o) => [o.segmentId, o.start, o.end, o.animIn, o.animOut])).toEqual([
      ["a", 2, 5, "fade", undefined],
      [right, 0, 3, undefined, "fade"],
      [right, 2, 4, undefined, undefined],
    ]);
    expect(new Set(cut.overlays!.map((o) => o.id)).size).toBe(3);
  });

  it("goes with a deleted clip and stays on the others", () => {
    const t = withOverlays([seg("a"), seg("b")], [over("one", "a", 1, 5), over("two", "b", 1, 5)]);
    expect(removeClip(t, "a").overlays!.map((o) => o.id)).toEqual(["two"]);
  });

  it("stays on its clip through a re-render of a customized timeline", () => {
    const prev = { ...withOverlays([seg("a", { gen: "1" }), seg("b", { gen: "1" })], [over("one", "a", 1, 5), over("two", "b", 1, 5)]), customized: true };
    const next = timeline([seg("fresh", { video: "assets/video/a.mp4", gen: "2" })]);
    expect(mergeRender(prev, next).overlays).toEqual([over("one", "a", 1, 5)]);
  });

  it("moves to the new clip when a render replaces the timeline", () => {
    const prev = withOverlays([seg("a")], [over("one", "a", 1, 5)]);
    const next = timeline([seg("fresh", { video: "assets/video/a.mp4" })]);
    expect(carryOverLooks(prev, next).overlays).toEqual([over("one", "fresh", 1, 5)]);
  });
});

describe("overlay animation (the preview's copy of vdoexporter.banner_anim)", () => {
  const box = { y: 40, height: 120 };
  const at = (t: number, more: Partial<Overlay>, y = box.y) => overlayFrame({ ...box, y, ...more }, t, 4);

  it("is just there without one", () => {
    expect(at(0, {})).toEqual({ opacity: 1, y: 40 });
  });
  it("fades in and out over half a second", () => {
    expect(at(0.25, { animIn: "fade" }).opacity).toBeCloseTo(0.5);
    expect(at(3.75, { animOut: "fade" }).opacity).toBeCloseTo(0.5);
    expect(at(2, { animIn: "fade", animOut: "fade" }).opacity).toBe(1);
  });
  it("slides from above in the top half and from below in the bottom half", () => {
    expect(at(0.25, { animIn: "slide" }).y).toBeCloseTo(40 + (-120 - 40) * 0.5);
    expect(at(0.25, { animIn: "slide" }, 900).y).toBeCloseTo(900 + (1080 - 900) * 0.5);
    expect(at(3.75, { animOut: "slide" }).y).toBeCloseTo(40 + (-120 - 40) * 0.5);
  });
  it("shortens both when the overlay is up for under a second", () => {
    expect(overlayFrame({ ...box, animIn: "fade" }, 0.15, 0.6).opacity).toBeCloseTo(0.5);
  });
  it("multiplies in the overlay's own opacity", () => {
    expect(at(0.25, { animIn: "fade", opacity: 0.6 }).opacity).toBeCloseTo(0.3);
  });
});

describe("audio layers", () => {
  const clip = (over: Partial<Segment> = {}): Segment => ({
    id: "a",
    label: "a",
    kind: "custom",
    video: "a.mp4",
    videoDuration: 10,
    trimIn: 0,
    trimOut: 10,
    audioOffset: 0,
    volume: 1,
    muted: false,
    fadeIntoNext: 0,
    ...over,
  });
  const base = { ...emptyTimeline(), segments: [clip()] };
  const bell = { rel: "assets/audio/music/bell.mp3", name: "bell", duration: 3 };

  it("puts a sound where it is dropped, on the layer it is dropped on", () => {
    const { timeline, sound } = addSound(base, bell, 4, 2);
    expect(sound).toMatchObject({ path: bell.rel, label: "bell", track: 2, start: 4, trimIn: 0, length: 3, duration: 3, volume: 1 });
    expect(layerCount(timeline, "audio")).toBe(3);
  });

  it("without a layer, takes the first one that is free at that time", () => {
    let t = addSound(base, bell, 4).timeline;
    expect(addSound(t, bell, 5).sound.track).toBe(1);
    expect(addSound(t, bell, 7).sound.track).toBe(0);
  });

  it("keeps an added layer that has nothing on it yet", () => {
    expect(layerCount(base, "audio")).toBe(0);
    expect(layerCount({ ...base, layers: { audio: 2 } }, "audio")).toBe(2);
  });

  it("trims the file with the left edge, not past either end of it", () => {
    const s = { ...addSound(base, bell, 4).sound, trimIn: 1, length: 2 };
    expect(soundStartAt(s, 5)).toEqual({ start: 5, trimIn: 2, length: 1 });
    expect(soundStartAt(s, 0)).toEqual({ start: 3, trimIn: 0, length: 3 });
    expect(soundStartAt(s, 99).length).toBeCloseTo(0.3);
  });

  it("exports the sounds that start before the video ends", () => {
    let t = addSound(base, bell, 4).timeline;
    t = addSound(t, bell, 20).timeline;
    expect(toManifest("p", t).sounds).toEqual([{ path: bell.rel, start: 4, trimIn: 0, length: 3, volume: 1 }]);
    expect("sounds" in toManifest("p", base)).toBe(false);
  });

  it("survives saving and a new render", () => {
    const t = { ...addSound(base, bell, 4).timeline, layers: { audio: 2 } };
    const back = timelineFromEditorState(toManifest("p", t))!;
    expect(back.sounds).toEqual(t.sounds);
    expect(back.layers).toEqual({ audio: 2 });
    expect(mergeRender(t, base).sounds).toEqual(t.sounds);
    expect(carryOverLooks(t, base).sounds).toEqual(t.sounds);
  });
});

describe("video overlays (B-roll, picture-in-picture)", () => {
  const broll = (more: Partial<Overlay> = {}): Overlay => ({
    id: "b", segmentId: "a", start: 2, end: 8, kind: "video", path: "assets/video/user/timeline/b.mp4",
    x: 0, y: 0, width: 1920, height: 1080, trimIn: 1, videoDuration: 20, ...more,
  });
  const t = (o: Overlay): TimelineData => ({ ...timeline([seg("a")]), overlays: [o] });

  it("tells the export it is a video and where in the source it starts", () => {
    expect(toManifest("p", t(broll())).overlays).toEqual([
      { kind: "video", trimIn: 1, path: "assets/video/user/timeline/b.mp4", start: 2, end: 8, x: 0, y: 0, width: 1920, height: 1080 },
    ]);
  });

  it("stops showing where its source runs out", () => {
    const short = t(broll({ videoDuration: 4 }));
    expect(placedOverlays(short, layout(short).placed)[0].globalEnd).toBe(5);
  });

  it("goes on in the source after a split, instead of starting over", () => {
    const cut = splitAt(t(broll()), 5)!;
    expect(cut.overlays!.map((o) => [o.start, o.end, o.trimIn])).toEqual([
      [2, 5, 1],
      [0, 3, 4],
    ]);
  });

  it("keeps its place in the source when the whole of it is after a split", () => {
    const cut = splitAt(t(broll({ start: 7, end: 9 })), 5)!;
    expect(cut.overlays!.map((o) => [o.start, o.end, o.trimIn])).toEqual([[2, 4, 1]]);
  });

  it("trims the source with its left edge", () => {
    expect(overlayStartAt(broll(), 3.5)).toEqual({ start: 3.5, trimIn: 2.5 });
    expect(overlayStartAt(broll(), 0.5)).toEqual({ start: 1, trimIn: 0 }); // there is only 1 s before the trim
  });

  it("leaves a picture's left edge free", () => {
    expect(overlayStartAt({ kind: "image", start: 2 }, 0.5)).toEqual({ start: 0.5 });
  });
});

describe("tracks the user adds", () => {
  const clip: Segment = { id: "a", label: "a", kind: "custom", video: "a.mp4", videoDuration: 10, trimIn: 0, trimOut: 10, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0 };
  const base = { ...emptyTimeline(), segments: [clip] };
  const cue = (id: string, track?: number) => ({ id, segmentId: "a", start: 1, end: 3, text: id, ...(track ? { track } : {}) });
  const overlay = (id: string, track?: number) => ({ id, segmentId: "a", start: 0, end: 4, kind: "image" as const, path: `${id}.png`, x: 0, y: 0, width: 100, height: 100, ...(track ? { track } : {}) });
  const bell = { rel: "bell.mp3", name: "bell", duration: 3 };

  it("starts with one of each built-in kind and no audio layers, and adds to any of them", () => {
    for (const kind of ["video", "text", "subtitle"] as const) {
      expect(layerCount(base, kind)).toBe(1);
      expect(layerCount(addLayer(base, kind), kind)).toBe(2);
    }
    expect(layerCount(addLayer(base, "audio"), "audio")).toBe(1);
  });

  it("a track with something on it exists without being added", () => {
    expect(layerCount({ ...base, subtitles: [cue("x", 2)] }, "subtitle")).toBe(3);
  });

  it("photo credits do not count as a title track's content", () => {
    const credit = { id: "c", segmentId: "a", start: 0, end: 2, kind: "credit" as const, title: { text: "c" }, subtitle: { text: "" }, track: 4 };
    expect(layerCount({ ...base, texts: [credit] }, "text")).toBe(1);
  });

  it("deletes an empty added track and moves the ones after it up", () => {
    const t = { ...base, subtitles: [cue("one"), cue("three", 2)] };
    const out = removeLayer(t, "subtitle", 1)!;
    expect(out.subtitles.map((c) => c.track ?? 0)).toEqual([0, 1]);
    expect(layerCount(out, "subtitle")).toBe(2);
  });

  it("does not delete a track with something on it, a built-in one, or one that is not there", () => {
    const t = { ...base, subtitles: [cue("two", 1)] };
    expect(removeLayer(t, "subtitle", 1)).toBeNull();
    expect(removeLayer(base, "subtitle", 0)).toBeNull();
    expect(removeLayer(base, "video", 0)).toBeNull();
    expect(removeLayer(base, "text", 0)).toBeNull();
    expect(removeLayer(base, "audio", 0)).toBeNull();
  });

  it("deletes a track with everything on it when asked to, and nothing on the other tracks", () => {
    const t = { ...base, subtitles: [cue("one"), cue("two", 1), cue("two-b", 1), cue("three", 2)] };
    const out = removeLayer(t, "subtitle", 1, true)!;
    expect(out.subtitles.map((c) => [c.text, c.track ?? 0])).toEqual([["one", 0], ["three", 1]]);
    expect(layerCount(out, "subtitle")).toBe(2);
    expect(removeLayer(t, "subtitle", 0, true)).toBeNull();
  });

  it("deletes the first audio layer, and leaves a sound on A1 where it is", () => {
    let t = addSound(addLayer(base, "audio"), bell, 1, -2).timeline;
    t = addSound(t, bell, 5, 1).timeline;
    const out = removeLayer(t, "audio", 0)!;
    expect(out.sounds!.map((s) => s.track)).toEqual([-2, 0]);
  });

  it("a sound on A1 is exported and does not make an audio layer", () => {
    const t = addSound(base, bell, 1, -2).timeline;
    expect(layerCount(t, "audio")).toBe(0);
    expect(toManifest("p", t).sounds).toHaveLength(1);
  });

  it("draws a higher video track over a lower one, whatever order they were added in", () => {
    const t = { ...base, overlays: [overlay("top", 1), overlay("under"), overlay("under2")] };
    expect(placedOverlays(t, layout(t).placed).map((o) => o.id)).toEqual(["under", "under2", "top"]);
  });

  it("reading the narration's subtitles again keeps the lines on S2", () => {
    const t = { ...base, subtitles: [cue("old"), cue("mine", 1)] };
    const out = withVoiceCues(t, "a", [{ start: 0, end: 2, text: "new" }]);
    expect(out.subtitles.map((c) => c.text).sort()).toEqual(["mine", "new"]);
  });

  it("a re-render with new narration keeps the lines on S2", () => {
    const prev = { ...base, customized: true, segments: [{ ...clip, audio: "v.wav", audioDuration: 5, gen: "1" }], subtitles: [cue("old"), cue("mine", 1)] };
    const next = { ...base, segments: [{ ...clip, id: "n", audio: "v.wav", audioDuration: 5, gen: "2" }], subtitles: [{ ...cue("new"), segmentId: "n" }] };
    expect(mergeRender(prev, next).subtitles.map((c) => c.text).sort()).toEqual(["mine", "new"]);
  });

  it("a re-render with the same narration does not double the lines on S2", () => {
    const prev = { ...base, customized: true, segments: [{ ...clip, gen: "1" }], subtitles: [cue("mine", 1)] };
    const next = { ...base, segments: [{ ...clip, id: "n", gen: "1" }] };
    expect(mergeRender(prev, next).subtitles.map((c) => c.text)).toEqual(["mine"]);
  });
});

describe("track order", () => {
  const clip: Segment = { id: "a", label: "a", kind: "custom", video: "a.mp4", videoDuration: 10, trimIn: 0, trimOut: 10, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0 };
  const base = { ...emptyTimeline(), segments: [clip] };
  const overlay = (id: string, track?: number) => ({ id, segmentId: "a", start: 0, end: 4, kind: "image" as const, path: `${id}.png`, x: 0, y: 0, width: 100, height: 100, ...(track ? { track } : {}) });

  it("is S, T, V, A until the user drags one", () => {
    expect(orderedRows(addLayer(base, "video"))).toEqual(["subtitle:0", "text:0", "credit", "video:1", "video:0", "clips", "voice", "music"]);
  });

  it("moves a track above or below another", () => {
    expect(orderedRows(moveRow(base, "clips", "subtitle:0", false))[0]).toBe("clips");
    expect(orderedRows(moveRow(base, "subtitle:0", "music", true)).slice(-1)).toEqual(["subtitle:0"]);
  });

  it("a track added later appears without disturbing the user's order", () => {
    const moved = moveRow(base, "clips", "subtitle:0", false);
    expect(orderedRows(addLayer(moved, "audio"))).toEqual(["clips", "subtitle:0", "text:0", "credit", "video:0", "voice", "music", "audio:0"]);
  });

  it("deleting a track keeps the others where the user put them", () => {
    const t = moveRow({ ...base, layers: { audio: 2 } }, "audio:1", "subtitle:0", false);
    expect(orderedRows(removeLayer(t, "audio", 0)!)[0]).toBe("audio:0");
  });

  it("an overlay track dragged below another is drawn under it", () => {
    const t = { ...base, overlays: [overlay("v2"), overlay("v3", 1)] };
    expect(placedOverlays(t, layout(t).placed).map((o) => o.id)).toEqual(["v2", "v3"]);
    const swapped = moveRow(t, "video:0", "video:1", false);
    expect(placedOverlays(swapped, layout(swapped).placed).map((o) => o.id)).toEqual(["v3", "v2"]);
  });

  it("is saved, and survives a new render", () => {
    const t = moveRow(base, "clips", "subtitle:0", false);
    expect(timelineFromEditorState(toManifest("p", t))!.rows).toEqual(t.rows);
    expect(mergeRender(t, base).rows).toEqual(t.rows);
  });
});

describe("deleting a built-in track", () => {
  const clip: Segment = { id: "a", label: "a", kind: "custom", video: "a.mp4", videoDuration: 10, trimIn: 0, trimOut: 10, audio: "v.wav", audioDuration: 5, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0 };
  const text = (id: string, kind?: "credit") => ({ id, segmentId: "a", start: 0, end: 4, title: { text: id }, subtitle: { text: "" }, ...(kind ? { kind } : {}) });
  const full = {
    ...emptyTimeline(),
    segments: [clip],
    subtitles: [{ id: "s", segmentId: "a", start: 1, end: 3, text: "s" }, { id: "s2", segmentId: "a", start: 1, end: 3, text: "s2", track: 1 }],
    texts: [text("title"), text("by", "credit")],
    music: { path: "m.mp3", label: "m", volume: 0.3 },
    overlays: [{ id: "o", segmentId: "a", start: 0, end: 4, kind: "image" as const, path: "o.png", x: 0, y: 0, width: 10, height: 10 }],
  };
  const out = (key: string) => toManifest("p", removeTrack(full, key)) as any;

  it("S1 leaves the added subtitle tracks", () => {
    expect(out("subtitle:0").subtitles.map((c: any) => c.text)).toEqual(["s2"]);
  });
  it("T1 and T2 are separate", () => {
    expect(out("text:0").texts.map((x: any) => x.title.text)).toEqual(["by"]);
    expect(out("credit").texts.map((x: any) => x.title.text)).toEqual(["title"]);
  });
  it("V2 takes its overlays off the video", () => {
    expect(out("video:0").overlays).toEqual([]);
  });
  it("A2 takes the music off", () => {
    expect(out("music").music).toBeNull();
  });
  it("A1 silences the narration without changing the video's length", () => {
    expect(out("voice").video_tracks[0].muted).toBe(true);
    expect(out("voice").total_duration_seconds).toBe((toManifest("p", full) as any).total_duration_seconds);
  });
  it("V1 removes the clips", () => {
    expect(removeTrack(full, "clips").segments).toEqual([]);
  });
  it("can be restored, with everything it had", () => {
    expect(showTrack(removeTrack(full, "music"), "music")).toEqual({ ...full, hidden: [] });
  });
  it("stays deleted after saving and after a new render", () => {
    const t = removeTrack(full, "subtitle:0");
    expect(timelineFromEditorState(toManifest("p", t))!.hidden).toEqual(["subtitle:0"]);
    expect(mergeRender(t, full).hidden).toEqual(["subtitle:0"]);
  });
});

describe("subtitles and their voice", () => {
  const start = (): TimelineData => ({
    ...insertFootage({ segments: [], subtitles: [], texts: [], music: null } as unknown as TimelineData, 0, { rel: "a.mp4", duration: 20, name: "a" }),
  });
  const voiced = (): TimelineData => {
    const t = start();
    const id = t.segments[0].id;
    return {
      ...t,
      segments: [{ ...t.segments[0], audio: "a.wav", audioDuration: 6 }],
      subtitles: [{ id: "c", segmentId: id, start: 2, end: 4, text: "hi" }],
    };
  };
  const drag = (t: TimelineData, dt: number) => withVoiceInSync(t, moveVoice(t, t.segments[0].id, dt));
  const at = (t: TimelineData) => placedCues(t, layout(t).placed)[0].globalStart;

  it("imported footage keeps its own sound", () => {
    expect(start().segments[0]).toMatchObject({ extraAudio: "a.mp4", extraVolume: 1 });
  });

  it("a subtitle follows its voice when the voice is dragged inside its clip", () => {
    expect(at(drag(voiced(), 5))).toBeCloseTo(7);
  });

  it("an unlinked subtitle stays put, and follows again once linked", () => {
    const t = setCuesLinked(voiced(), ["c"], false);
    expect(at(drag(t, 5))).toBeCloseTo(2);
    expect(at(drag(setCuesLinked(t, ["c"], true), 5))).toBeCloseTo(7);
  });

  it("a voice dragged past the end of its clip unlinks instead of stretching the clip", () => {
    const t = voiced();
    const out = moveVoice(t, t.segments[0].id, 17);
    expect(out.segments[0].audioStart).toBeCloseTo(14);
    expect(layout(out).total).toBeCloseTo(20);
  });

  it("trimming a clip that wasn't split leaves its subtitles' times alone", () => {
    const t = voiced();
    const trimmed = { ...t, segments: [{ ...t.segments[0], trimOut: 15 }] };
    expect(withVoiceInSync(t, trimmed).subtitles).toBe(t.subtitles);
  });
});

describe("splitting audio", () => {
  const bed = { ...emptyTimeline(), music: { path: "m.mp3", label: "m", volume: 0.5 } };

  it("cuts a sound in two that play on as one", () => {
    const { timeline: t, sound } = addSound(emptyTimeline(), { rel: "a.wav", name: "a", duration: 10 }, 2);
    const cut = splitSound(t, sound.id, 5)!;
    expect(cut.sounds!.map((s) => [s.start, s.trimIn, s.length])).toEqual([[2, 0, 3], [5, 3, 7]]);
    expect(splitSound(t, sound.id, 2.1)).toBeNull();
  });

  it("duplicates a sound right after itself, moving to a free layer if that spot is taken", () => {
    const { timeline: t, sound } = addSound(emptyTimeline(), { rel: "a.wav", name: "a", duration: 4 }, 1);
    const one = duplicateSound(t, sound.id)!;
    expect(one.sound).toMatchObject({ start: 5, track: sound.track, trimIn: 0, length: 4, volume: 1 });
    expect(one.sound.id).not.toBe(sound.id);
    expect(duplicateSound(one.timeline, sound.id)!.sound.track).toBe(sound.track + 1);
    expect(duplicateSound(t, "nope")).toBeNull();
  });

  it("cuts the music bed, sets a volume per part and mutes a part", () => {
    expect(splitMusic(emptyTimeline(), 5, 20)).toBeNull();
    expect(splitMusic(bed, 0.1, 20)).toBeNull();
    const cut = splitMusic(bed, 8, 20)!;
    const [a, b] = cut.music!.parts!;
    expect([a.start, a.end, b.start, b.end, a.volume, b.volume]).toEqual([0, 8, 8, 20, 0.5, 0.5]);
    const quiet = patchMusicPart(cut, b.id, 0.1, 20);
    expect([musicVolumeAt(quiet.music!, 3), musicVolumeAt(quiet.music!, 9)]).toEqual([0.5, 0.1]);
    const muted = removeMusicPart(quiet, a.id, 20);
    expect(musicVolumeAt(muted.music!, 3)).toBe(0);
    expect(musicParts(muted.music!, 20)).toHaveLength(2);
    expect(musicVolumeAt(muted.music!, 15)).toBe(0.1);
    expect(musicVolumeAt(muted.music!, 500)).toBe(0.1); // the last part runs on if the video grows
    expect(musicParts(muted.music!, 30)[1].end).toBe(30);
    expect(splitMusic(cut, 12, 20)!.music!.parts).toHaveLength(3);
  });

  it("plays the whole video at the bed volume until it is cut", () => {
    expect(musicVolumeAt(bed.music, 99)).toBe(0.5);
  });
});
