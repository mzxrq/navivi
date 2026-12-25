import { beforeEach, describe, expect, it, vi } from "vitest";

const invoke = vi.hoisted(() => vi.fn());
vi.mock("@tauri-apps/api/core", () => ({ invoke }));

import { moveSentence } from "../../src/features/editor/audio";
import { emptyTimeline, type Segment, type Sound, type TimelineData } from "../../src/features/editor/model";
import { clipFiles, voiceFiles, fileIsStop, isBusyClip, lastJson, legOf, narrationOf, onlyNarration, refreshLeg, refreshRouteClip, refreshStopMedia, regenModes, regenTargetOf, routeClipModes, legIsCurrent, runRegen, walkLegOf, withLegFiles, stopIndexOf, withOutroBurnedIn, withoutThemedOutroTitle } from "../../src/services/stopRegen";

beforeEach(() => invoke.mockReset());

const both = { hasArrivalVoice: true, hasAttractionVoice: true };
const arrivalOnly = { hasArrivalVoice: true, hasAttractionVoice: false };

describe("regenModes", () => {
  it("redoes the voice, then the subtitles that depend on it", () => {
    expect(regenModes("voice", 3, arrivalOnly)).toEqual(["tts 3 --force", "subtitle 3 --force"]);
    expect(regenModes("voice", 3, both)).toEqual(["tts 3 --force", "attraction-tts 3 --force", "subtitle 3 --force", "subtitle-all"]);
  });

  it("voices only the picked sentences again, the rest keep their audio", () => {
    const attractionOnly = { hasArrivalVoice: false, hasAttractionVoice: true };
    expect(regenModes("voice", 2, attractionOnly, [0, 3])).toEqual(["attraction-tts 2 --retake=0,3", "subtitle-all"]);
    expect(regenModes("voice", 2, arrivalOnly, [1])).toEqual(["tts 2 --retake=1", "subtitle 2 --force"]);
    expect(regenModes("voice", 2, arrivalOnly, [])).toEqual(["tts 2 --force", "subtitle 2 --force"]);
  });

  it("makes sure the photo clip has its narration to size against, without redoing it", () => {
    expect(regenModes("photo", 2, both)).toEqual(["attraction-tts 2", "attraction 2 --force"]);
    expect(regenModes("photo", 2, arrivalOnly)).toEqual(["attraction 2 --force"]);
  });

  it("redoes only the subtitles of the stop", () => {
    expect(regenModes("subtitles", 0, both)).toEqual(["subtitle 0 --force"]);
  });
});

describe("runRegen", () => {
  it("runs the modes one after another and reports a skipped one", async () => {
    invoke
      .mockResolvedValueOnce('progress\n{\n  "success": true,\n  "skipped": "no narration"\n}\n')
      .mockResolvedValueOnce('{\n  "success": true\n}\n');
    const steps: number[] = [];
    const result = await runRegen("C:/p/job_config.json", ["tts 1 --force", "subtitle 1 --force"], (done) => steps.push(done));
    expect(invoke.mock.calls.map((c) => c[1])).toEqual([
      { action: "C:/p/job_config.json", payload: "tts 1 --force" },
      { action: "C:/p/job_config.json", payload: "subtitle 1 --force" },
    ]);
    expect(steps).toEqual([0, 1]);
    expect(result.skipped).toBe("no narration");
  });

  it("stops at the first failure", async () => {
    invoke.mockResolvedValueOnce('{\n  "success": false,\n  "error": "TTS audio not found"\n}\n');
    await expect(runRegen("C:/p/job_config.json", ["subtitle 1 --force", "x"])).rejects.toThrow("TTS audio not found");
    expect(invoke).toHaveBeenCalledTimes(1);
  });
});

describe("lastJson", () => {
  it("reads an indented reply after progress text, and tolerates garbage", () => {
    expect(lastJson('[00:01] working\n{\n  "success": true\n}')).toEqual({ success: true });
    expect(lastJson("Traceback")).toEqual({});
  });
});

const seg = (patch: Partial<Segment>): Segment => ({
  id: "s", label: "x", kind: "route", video: "assets/video/route/a.mp4", videoDuration: 10, trimIn: 0, trimOut: 10,
  fadeIntoNext: 0, ...patch,
});
const voice = (clip: string, name: string, length: number, over: Partial<Sound> = {}): Sound => ({
  id: `v-${clip}`, path: `assets/audio/${name}.wav`, subtitleFile: `assets/subtitles/${name}.srt`, label: name, track: -1, role: "voice", link: { clip, at: 0 }, trimIn: 0, length, duration: length, volume: 1, ...over,
});

const timeline = (): TimelineData => ({
  ...emptyTimeline(),
  segments: [
    seg({ id: "leg" }),
    seg({ id: "other" }),
    seg({ id: "photo", kind: "attraction", video: "assets/video/attraction/04_attraction_03_Castle.mp4", videoDuration: 6, trimOut: 6 }),
  ],
  sounds: [voice("leg", "02_waypoint_04_Castle", 4), voice("other", "02_waypoint_05_Park", 4)],
  subtitles: [
    { id: "c1", voice: "v-leg", start: 0, end: 1, text: "old" },
    { id: "c2", voice: "v-other", start: 0, end: 1, text: "keep" },
  ],
});

describe("refreshStopMedia", () => {
  const io = {
    probe: vi.fn(async (_p: string, kind: string) => (kind === "audio" ? 7 : 9)),
    readText: vi.fn(async () => "1\n00:00:00,000 --> 00:00:02,000\nnew line\n"),
  };

  it("measures a remade voice again and swaps only that clip's cues", async () => {
    const out = await refreshStopMedia(timeline(), 3, "voice", io);
    expect(out?.sounds?.map((s) => [s.length, s.duration])).toEqual([[7, 7], [4, 4]]);
    expect(out?.subtitles.map((c) => c.text).sort()).toEqual(["keep", "new line"]);
  });

  it("finds a remade voice wherever the user put it", async () => {
    const t = timeline();
    const moved = { ...t, segments: t.segments.slice(1), sounds: [{ ...t.sounds![0], link: undefined, start: 20 }, t.sounds![1]] };
    expect((await refreshStopMedia(moved, 3, "voice", io))?.sounds).toMatchObject([{ start: 20, length: 7 }, { length: 4 }]);
  });

  it("measures a remade photo clip and keeps its untrimmed end", async () => {
    const out = await refreshStopMedia(timeline(), 3, "photo", io);
    const photo = out?.segments.find((s) => s.id === "photo");
    expect(photo).toMatchObject({ videoDuration: 9, trimOut: 9 });
    expect(out?.subtitles).toHaveLength(2);
  });

  it("leaves a moved sentence where it is when its voice is made again", async () => {
    const said = (b: number) => [{ text: "A.", start: 0, end: 2 }, { text: "B.", start: b, end: b + 1 }];
    const t = timeline();
    const voice = { ...t.sounds![0], sentences: said(2.5) };
    const mine = moveSentence({ ...t, sounds: [voice, t.sounds![1]] }, voice.id, 1, 3);
    const out = await refreshStopMedia(mine, 3, "voice", { ...io, sentences: { "02_waypoint_04_Castle.wav": said(2.8) } });
    expect(out?.sounds?.slice(0, 2).map((s) => [s.trimIn, s.shift])).toEqual([[0, undefined], [2.8, 0.2]]);
  });

  it("keeps a voice whose new recording has no sentences to tell", async () => {
    const t = timeline();
    const voice = { ...t.sounds![0], sentences: [{ text: "A.", start: 0, end: 2 }, { text: "B.", start: 2.5, end: 3.5 }] };
    const mine = moveSentence({ ...t, sounds: [voice, t.sounds![1]] }, voice.id, 1, 3);
    for (const readText of [io.readText, async () => Promise.reject(new Error("gone"))]) {
      const out = await refreshStopMedia(mine, 3, "voice", { ...io, readText, sentences: { "02_waypoint_04_Castle.wav": [] } });
      expect(out?.sounds).toHaveLength(2);
      expect(out?.sounds?.[0]).toMatchObject({ id: voice.id, link: voice.link, trimIn: 0, length: 7 });
      expect(out?.sounds?.[0].sentences).toBeUndefined();
    }
  });

  it("returns null when nothing in the timeline belongs to the stop", async () => {
    expect(await refreshStopMedia(timeline(), 9, "voice", io)).toBeNull();
  });
});

describe("stopIndexOf", () => {
  it("a clip's files are its picture's and its linked voice's", () => {
    const t = timeline();
    expect(clipFiles(t, t.segments[0])).toMatchObject({ video: "assets/video/route/a.mp4", audio: "assets/audio/02_waypoint_04_Castle.wav" });
    expect(stopIndexOf(clipFiles(t, t.segments[0]))).toBe(3);
    expect(clipFiles({ ...t, sounds: [] }, t.segments[0]).audio).toBeUndefined();
  });

  it("a narration is known by its own file, wherever it is", () => {
    const target = (name: string) => regenTargetOf(voiceFiles(`assets/audio/${name}.wav`));
    expect(["00_intro_narration", "00_overview_narration", "02_waypoint_04_Castle", "04_attraction_03_Castle", "mine"].map(target)).toEqual(["intro", "overview", 3, 3, null]);
  });

  it("finds the stop from a clip's photo clip or narration file", () => {
    expect(stopIndexOf({ video: "assets/video/attraction/04_attraction_06_九品寺.mp4" })).toBe(6);
    expect(stopIndexOf({ video: "assets/video/route/02_leg.mp4", audio: "assets/audio/02_waypoint_07_九品寺.wav" })).toBe(6);
    expect(stopIndexOf({ video: "assets/video/route/01_overview.mp4", audio: "assets/audio/00_overview_narration.wav" })).toBeNull();
  });
});

describe("intro and overview clips", () => {
  const io = {
    probe: vi.fn(async (_p: string, kind: string) => (kind === "audio" ? 21 : 22.5)),
    readText: vi.fn(async () => "1\n00:00:00,000 --> 00:00:02,000\nようこそ\n"),
  };
  const clips = (): TimelineData => ({
    ...emptyTimeline(),
    segments: [
      seg({ id: "intro", video: "assets/video/00_intro.mp4", videoDuration: 20, trimOut: 20 }),
      seg({ id: "overview", video: "assets/video/route/01_overview.mp4", videoDuration: 80, trimOut: 80 }),
      seg({ id: "leg" }),
    ],
    sounds: [voice("intro", "00_intro_narration", 19), voice("overview", "00_overview_narration", 75, { subtitleFile: undefined }), voice("leg", "02_waypoint_02_Park", 4)],
  });

  it("are made again through their own modes; the voice is never forced", () => {
    expect(regenTargetOf({ video: "assets/video/00_intro.mp4" })).toBe("intro");
    expect(regenTargetOf({ video: "assets/video/route/01_overview.mp4", audio: "assets/audio/00_overview_narration.wav" })).toBe("overview");
    expect(routeClipModes("intro", "video")).toEqual(["intro"]);
    expect(routeClipModes("overview", "video")).toEqual(["overview --force"]);
    expect(routeClipModes("outro", "video")).toEqual(["outro"]);
    expect(regenTargetOf({ video: "assets/video/99_outro.mp4" })).toBe("outro");
    expect(routeClipModes("intro", "voice")).toEqual(["overview-tts --retake=intro", "subtitle-all"]);
  });

  it("re-reads only their own files", async () => {
    const out = await refreshRouteClip(clips(), "intro", "video", io);
    expect(out?.segments.map((s) => s.videoDuration)).toEqual([22.5, 80, 10]);
    const voiced = await refreshRouteClip(clips(), "overview", "voice", io);
    expect(voiced?.sounds?.map((s) => s.length)).toEqual([21, 21, 4]);
    expect(voiced?.subtitles.map((c) => c.text)).toEqual(["ようこそ"]);
  });
});

describe("one narration from a timeline clip", () => {
  it("knows which narration a clip plays", () => {
    expect(narrationOf({ video: "assets/video/route/02_waypoint_03_A.mp4", audio: "assets/audio/02_waypoint_03_A.wav" })).toBe("arrival");
    expect(narrationOf({ video: "assets/video/attraction/04_attraction_02_A.mp4", audio: "assets/audio/04_attraction_02_A.wav" })).toBe("attraction");
    expect(narrationOf({ video: "assets/video/route/01_overview.mp4" })).toBeNull();
  });

  it("redoes only that narration and its subtitles", () => {
    expect(regenModes("voice", 3, onlyNarration(both, "arrival"))).toEqual(["tts 3 --force", "subtitle 3 --force"]);
    expect(regenModes("voice", 3, onlyNarration(both, "attraction"))).toEqual(["attraction-tts 3 --force", "subtitle-all"]);
    expect(regenModes("subtitles", 3, onlyNarration(both, "attraction"))).toEqual(["subtitle-all --force"]);
    expect(onlyNarration(both, null)).toEqual(both);
  });
});

describe("walking clip made again", () => {
  const io = {
    probe: vi.fn(async () => 14),
    readText: vi.fn(async (p: string) =>
      p.endsWith(".timing.json") ? '{"audio_offset_seconds": 2.0}' : "1\n00:00:01,000 --> 00:00:02,000\nまもなく\n"),
  };
  const legs = (): TimelineData => ({
    ...emptyTimeline(),
    segments: [
      seg({ id: "leg", video: "assets/video/route/02_waypoint_05_Temple.mp4", videoDuration: 12, trimOut: 12, gen: "[2.875]" }),
      seg({ id: "other", video: "assets/video/route/02_waypoint_06_Hill.mp4", videoDuration: 8, trimOut: 8 }),
    ],
    sounds: [voice("leg", "02_waypoint_06_Temple", 5, { link: { clip: "leg", at: 2.875 } })],
    subtitles: [{ id: "c", voice: "v-leg", start: 1, end: 2, text: "まもなく" }],
  });

  it("finds the leg number from the clip", () => {
    expect(legOf({ video: "assets/video/route/02_waypoint_05_Temple_cont1.mp4" })).toBe(5);
    expect(legOf({ video: "assets/video/attraction/04_attraction_05_Temple.mp4" })).toBeNull();
  });

  it("takes the leg's new length and voice start, and moves its cues", async () => {
    const out = await refreshLeg(legs(), 5, io);
    expect(out?.segments[0]).toMatchObject({ videoDuration: 14, trimOut: 14 });
    expect(out?.sounds).toMatchObject([{ link: { clip: "leg", at: 2 } }]);
    expect(out?.segments[1].videoDuration).toBe(8);
    expect(io.readText).toHaveBeenCalledWith("assets/video/route/02_waypoint_05_Temple.timing.json");
    expect(out?.subtitles).toEqual(legs().subtitles); // on the voice: they moved with it
  });

  it("a voice the user moved stays there", async () => {
    const t = legs();
    const moved = { ...t, sounds: [{ ...t.sounds![0], link: { clip: "leg", at: 4 } }] };
    expect((await refreshLeg(moved, 5, io))?.sounds).toEqual(moved.sounds);
  });
});

describe("isBusyClip", () => {
  const leg = { video: "assets/video/route/02_waypoint_10_Temple.mp4", audio: "assets/audio/02_waypoint_11_Temple.wav" };
  const place = { video: "assets/video/attraction/04_attraction_10_Temple.mp4" };
  it("spins only the clips the job remakes", () => {
    expect(isBusyClip(leg, { index: 10, kind: "walk", leg: 10 })).toBe(true);
    expect(isBusyClip(place, { index: 10, kind: "walk", leg: 10 })).toBe(false);
    expect(isBusyClip(leg, { index: 10, kind: "photo" })).toBe(false);
    expect(isBusyClip(place, { index: 10, kind: "photo" })).toBe(true);
    expect(isBusyClip(leg, { index: 10, kind: "voice" })).toBe(true);
  });
});

describe("withOutroBurnedIn", () => {
  it("marks the outro title as drawn into its clip, ending where the end card starts", () => {
    const tl = {
      segments: [{ id: "s", videoDuration: 14.3 }],
      texts: [{ id: "o", segmentId: "s", kind: "outro", start: 0, end: 5, wipe_out: 1 }, { id: "i", segmentId: "s", kind: "intro", start: 0, end: 3 }],
    } as any;
    const next = withOutroBurnedIn(tl)!;
    expect(next.texts[0]).toMatchObject({ burned_in: true });
    expect(next.texts[0].wipe_out).toBeUndefined();
    expect(next.texts[0].end).toBeCloseTo(10.5);
    expect(next.texts[1]).toBe(tl.texts[1]);
    expect(withOutroBurnedIn(next)).toBeNull();
  });
});

describe("withoutThemedOutroTitle", () => {
  const timeline = {
    segments: [{ id: "o", video: "assets/video/99_outro.mp4" }],
    texts: [{ id: "t", kind: "outro", segmentId: "o" }, { id: "k", kind: "caption", segmentId: "o" }],
  } as unknown as TimelineData;

  it("drops the outro title when the clip carries its own", async () => {
    const read = vi.fn(() => Promise.resolve('{"title_in_clip": true}'));
    const next = await withoutThemedOutroTitle(timeline, read);
    expect(read).toHaveBeenCalledWith("assets/video/99_outro.themed.json");
    expect(next?.texts.map((x) => x.id)).toEqual(["k"]);
  });

  it("changes nothing without the marker", async () => {
    expect(await withoutThemedOutroTitle(timeline, () => Promise.reject(new Error("no file")))).toBeNull();
  });
});

describe("the walk a clip plays", () => {
  const stop = (name: string, over = {}) => ({ name, lat: 0, lng: 0, ...over });
  const seg = (video: string, over = {}) => ({ video: `assets/video/route/${video}`, ...over }) as any;
  const via = [stop("A"), stop("B", { isStopBy: true, connectToRoute: true }), stop("C"), stop("D")];

  it("ends at the next real stop when it passes stop-bys", () => {
    for (const file of ["02_waypoint_01_C.mp4", "02_waypoint_01_C_cont2_padded.mp4", "02_waypoint_01_B.mp4"]) expect(walkLegOf(seg(file), via), file).toBe(1);
    expect(walkLegOf(seg("02_waypoint_01_D.mp4"), via)).toBeNull(); // from before the stops changed
    expect(walkLegOf(seg("02_waypoint_03_D.mp4"), via)).toBe(3);
  });

  it("counts the stops as Python does: street views and the sub course are not among them", () => {
    const all = [stop("A"), stop("B"), stop("View", { isStopBy: true, isStreetView: true }), stop("C"), stop("S", { course: "sub" })];
    expect(walkLegOf(seg("02_waypoint_02_C.mp4"), all)).toBe(2);
    expect(walkLegOf({ video: ".navivi/sub_course/route/02_waypoint_02_C.mp4" } as any, all)).toBeNull();
  });

  it("knows the last walk of an older project by its arrival name", () => {
    for (const file of ["02_waypoint_03_到着_D.mp4", "02_waypoint_03_Arrival__D.mp4"]) expect(walkLegOf(seg(file), via), file).toBe(3);
  });

  it("is null for the user's own footage, though Make again still knows the walk under it", () => {
    const replaced = seg("mine.mp4", { replacedFrom: "assets/video/route/02_waypoint_01_C.mp4" });
    expect(walkLegOf(replaced, via)).toBeNull();
    expect(legIsCurrent(replaced, via)).toBe(true);
  });
});

describe("withLegFiles", () => {
  it("follows a walk whose files got other names, piece by piece", () => {
    const clip = (video: string, over = {}) => ({ id: video, video: `r/${video}`, ...over });
    const timeline = { segments: [clip("02_waypoint_01_到着_C.mp4"), clip("02_waypoint_01_到着_C_cont2.mp4"), clip("02_waypoint_02_D.mp4"), clip("mine.mp4", { replacedFrom: "r/02_waypoint_01_到着_C.mp4" })] } as any;
    const next = withLegFiles(timeline, 1, ["C:\\p\\r\\02_waypoint_01_C.mp4", "C:\\p\\r\\02_waypoint_01_C_cont2_padded.mp4"]);
    expect(next.segments.map((s: any) => [s.video, s.replacedFrom])).toEqual([
      ["r/02_waypoint_01_C.mp4", undefined], ["r/02_waypoint_01_C_cont2_padded.mp4", undefined], ["r/02_waypoint_02_D.mp4", undefined], ["r/mine.mp4", "r/02_waypoint_01_C.mp4"]]);
    expect(withLegFiles(next, 1, ["02_waypoint_01_C.mp4", "02_waypoint_01_C_cont2_padded.mp4"])).toBe(next);
  });
});

describe("fileIsStop", () => {
  it("matches a narration file to the stop it was made for, not to the stop that now has its number", () => {
    expect(fileIsStop("04_attraction_02_Nakamura_Residence", { name: "Nakamura Residence" })).toBe(true);
    expect(fileIsStop("02_waypoint_04_Nakamura_Residence", { name: "Nagara Museum of Postal Service" })).toBe(false);
    expect(fileIsStop("02_waypoint_03_葛城一言主神社", { name: "葛城 一言主神社" })).toBe(true);
    expect(fileIsStop("04_attraction_11_JR_Tamade_Station", undefined)).toBe(false);
  });
});
