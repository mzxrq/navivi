import { describe, expect, it } from "vitest";
import { copied, duplicated, pasted, withoutCopied } from "../../../src/features/editor/clipboard";
import { layout, mergeDraft, mergeRender, placedCues, placedOverlays, placedSounds, placedTexts, splitAt, userEdit, type Segment, type Sound, type TimelineData } from "../../../src/features/editor/model";
import type { Selection } from "../../../src/features/editor/TimelinePane";

const seg = (id: string, over: Partial<Segment> = {}): Segment => ({ id, label: id, kind: "route", video: `02_waypoint_0${id}_X.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0, gen: `[1,[],[],6]`, voiceFile: `0${id}_x`, ...over });
const said = [{ text: "One.", start: 0, end: 2 }, { text: "Two.", start: 3, end: 5 }];
const voice = (clip: string, over: Partial<Sound> = {}): Sound => ({ id: `v${clip}`, path: `assets/audio/0${clip}_x.wav`, label: `v${clip}`, track: -1, role: "voice", link: { clip, at: 1 }, trimIn: 0, length: 6, duration: 6, volume: 0.8, sentences: said, ...over });
const card = (clip: string) => ({ id: `card${clip}`, segmentId: clip, start: 0, end: 10, track: 1, kind: "card", path: "n.png", x: 0, y: 0, width: 9, height: 9, card: { name: "next", by: "none", states: { 0: "n.png" }, trace: `t${clip}`, clipStart: 0, drawn: [9, 9] } });
const full = (): TimelineData => ({
  segments: [seg("1", { fadeIntoNext: 0.5, transition: "wipe" }), seg("2"), seg("3")],
  sounds: [voice("1"), voice("2"), { id: "own", path: "sea.mp3", label: "sea", track: 0, start: 12, trimIn: 1, length: 3, duration: 9, volume: 1 }],
  subtitles: [{ id: "c1", voice: "v1", start: 0, end: 2, text: "One." }, { id: "c2", voice: "v1", start: 3, end: 5, text: "Two." }, { id: "c3", segmentId: "2", start: 8, end: 9, text: "Free" }],
  texts: [{ id: "x1", segmentId: "1", start: 1, end: 4, title: { text: "Harbor" }, subtitle: { text: "" }, kind: "place" }],
  overlays: [card("1"), { id: "o1", segmentId: "1", start: 2, end: 6, kind: "banner", path: "b.png", x: 5, y: 5, width: 100, height: 20, animIn: "fade" }],
  customized: true,
}) as unknown as TimelineData;
const clip = (id: string): Selection => ({ type: "segment", id });
const paste = (t: TimelineData, s: Selection, time: number, from = t) => pasted(t, copied(from, s)!, time)!;
const order = (t: TimelineData) => t.segments.map((s) => s.label);
const allIds = (t: TimelineData) => [...t.segments, ...(t.sounds ?? []), ...t.subtitles, ...t.texts, ...(t.overlays ?? [])].map((x) => x.id);
const on = <T extends { segmentId?: string }>(items: T[] | undefined, id: string) => (items ?? []).filter((x) => x.segmentId === id);

describe("a clip", () => {
  it("goes to the join nearest the playhead, with its voice, title and banners", () => {
    const { timeline: t, selection } = paste(full(), clip("1"), 18);
    expect(order(t)).toEqual(["1", "2", "1", "3"]);
    const id = t.segments[2].id;
    expect(selection).toEqual(clip(id));
    expect(t.segments[2]).toEqual({ ...full().segments[0], id });
    const mine = t.sounds!.filter((s) => s.link?.clip === id);
    expect(mine).toHaveLength(1);
    expect(mine[0]).toMatchObject({ path: "assets/audio/01_x.wav", volume: 0.8, link: { at: 1 } });
    expect(t.subtitles.filter((c) => c.voice === mine[0].id).map((c) => c.text)).toEqual(["One.", "Two."]);
    expect(on(t.texts, id).map((x) => x.title.text)).toEqual(["Harbor"]);
    expect(on(t.overlays, id).map((o) => o.kind)).toEqual(["card", "banner"]);
    expect(new Set(allIds(t)).size).toBe(allIds(t).length);
    expect([0, 6, 14, 25, 30].map((x) => order(paste(full(), clip("1"), x).timeline).indexOf("1", 1))).toEqual([1, 1, 1, 2 + 1, 3]);
  });

  it("keeps the parts of its voice together, away from the original's", () => {
    const t = full();
    t.sounds![0] = voice("1", { length: 3 });
    t.sounds!.push(voice("1", { id: "v1b", group: "v1", trimIn: 3, length: 3, link: { clip: "1", at: 4.5 }, shift: 0.5 }));
    const { timeline: out } = paste(t, clip("1"), 10);
    const [a, b] = out.sounds!.filter((s) => s.link?.clip === out.segments[1].id);
    expect([a.group, b.group, b.shift]).toEqual([undefined, a.id, 0.5]);
    expect(a.id).not.toBe("v1");
  });

  it("can be pasted when the original is gone, and twice", () => {
    const c = copied(full(), clip("1"))!;
    const gone = withoutCopied(full(), clip("1"));
    expect([order(gone), gone.sounds!.map((s) => s.id), gone.texts, gone.overlays]).toEqual([["2", "3"], ["v2", "own"], [], []]);
    const once = pasted(gone, c, 0)!.timeline;
    const twice = pasted(once, c, 0)!.timeline;
    expect(order(twice)).toEqual(["1", "1", "2", "3"]);
    expect(new Set(allIds(twice)).size).toBe(allIds(twice).length);
  });

  it("cut and pasted back is not a deleted one", () => {
    const start = { ...full(), customized: false };
    const cut = userEdit(start, withoutCopied(start, clip("1")));
    expect(cut.removed).toHaveLength(2);
    const back = userEdit(cut, paste(cut, clip("1"), 0, start).timeline);
    expect(back.removed).toEqual([]);
    expect(back.sounds!.filter((s) => s.path.includes("01_x"))).toHaveLength(1);
    expect(back.segments[0]).toMatchObject({ transition: "wipe", fadeIntoNext: 0.5 });
  });

  it("takes the overview's voice, which is linked to nothing", () => {
    const t = full();
    t.segments[1] = seg("2", { kind: "overview", video: "01_overview.mp4", voiceFile: "00_overview_narration" });
    t.sounds = [voice("2", { path: "assets/audio/00_overview_narration.wav", link: undefined, start: 9, voiceStart: 9 })];
    const { timeline: out } = paste(t, clip("2"), 30);
    expect(out.sounds![1]).toMatchObject({ link: { clip: out.segments[3].id, at: -1 } });
    expect(out.sounds![1].start).toBeUndefined();
  });
});

describe("after a background update", () => {
  const fresh = (): TimelineData => {
    const t = full();
    const name = (x: string) => `n${x}`;
    return {
      ...t, customized: false,
      segments: t.segments.map((s) => ({ ...s, id: name(s.id), fadeIntoNext: 0, transition: undefined })),
      sounds: t.sounds!.slice(0, 2).map((s) => ({ ...s, id: name(s.id), link: { ...s.link!, clip: name(s.link!.clip) } })),
      subtitles: t.subtitles.slice(0, 2).map((c) => ({ ...c, id: name(c.id), voice: "nv1" })),
      texts: t.texts.map((x) => ({ ...x, id: name(x.id), segmentId: "n1" })),
      overlays: [{ ...t.overlays![0], id: "ncard", segmentId: "n1" }],
    } as TimelineData;
  };
  for (const [name, merge] of [["render", mergeRender], ["draft", mergeDraft]] as const)
    it(`${name}: nothing is doubled, lost or back`, () => {
      const copy = userEdit(full(), paste(full(), clip("1"), 30).timeline);
      const t = merge(copy, fresh());
      expect(order(t)).toEqual(order(copy));
      expect(t.sounds!.map((s) => s.path)).toEqual(copy.sounds!.map((s) => s.path));
      expect(t.subtitles.map((c) => c.text)).toEqual(copy.subtitles.map((c) => c.text));
      expect(t.segments.map((s) => on(t.overlays, s.id).map((o) => o.kind).sort())).toEqual([["banner", "card"], [], [], ["banner", "card"]]);
      expect(t.segments.map((s) => on(t.texts, s.id).length)).toEqual([1, 0, 0, 1]);

      const cut = userEdit(full(), withoutCopied(full(), clip("1")));
      expect(order(merge(cut, fresh()))).toEqual(["2", "3"]);
      const back = merge(userEdit(cut, paste(cut, clip("1"), 30, full()).timeline), fresh());
      expect(order(back)).toEqual(["2", "3", "1"]);
      expect(back.sounds!.filter((s) => s.path.includes("01_x"))).toHaveLength(1);
    });

  // The narration and the title of the first clip are made again with other words.
  const remade = (): TimelineData => {
    const t = fresh();
    const words = [{ text: "Now one.", start: 0, end: 2 }, { text: "Now two.", start: 3, end: 6 }];
    t.segments[0] = { ...t.segments[0], gen: "[1,[],[1],7]" };
    t.sounds![0] = { ...t.sounds![0], path: "assets/audio/01_x.wav", length: 7, duration: 7, sentences: words };
    t.subtitles = words.map((w, i) => ({ id: `new${i}`, voice: "nv1", ...w }));
    t.texts = [{ ...t.texts[0], title: { text: "Port" } }];
    return t;
  };
  for (const [name, merge] of [["render", mergeRender], ["draft", mergeDraft]] as const)
    it(`${name}: a new recording reaches the copy, with its subtitles and title`, () => {
      const copy = userEdit(full(), paste(full(), clip("1"), 30).timeline);
      const t = merge(copy, remade());
      const voices = t.sounds!.filter((s) => s.path.includes("01_x"));
      expect(voices.map((s) => s.duration)).toEqual([7, 7]);
      for (const v of voices) expect(t.subtitles.filter((c) => c.voice === v.id).map((c) => c.text)).toEqual(["Now one.", "Now two."]);
      expect(t.segments.map((s) => on(t.texts, s.id).map((x) => x.title.text))).toEqual([["Port"], [], [], ["Port"]]);
      expect(new Set(allIds(t)).size).toBe(allIds(t).length);
    });

  it("draft: subtitles that only move are not doubled", () => {
    const copy = userEdit(full(), paste(full(), clip("1"), 30).timeline);
    const said = (a: number) => [{ text: "One.", start: 1, end: 3 }, { text: "Two.", start: a, end: a + 2 }];
    copy.segments = copy.segments.map((s) => (s.label === "1" ? { ...s, gen: JSON.stringify([1, said(4), [], 6]) } : s));
    const next = fresh();
    next.segments[0] = { ...next.segments[0], gen: JSON.stringify([1, said(5), [], 7]) };
    next.sounds![0] = { ...next.sounds![0], length: 7, duration: 7, sentences: [{ text: "One.", start: 0, end: 2 }, { text: "Two.", start: 4, end: 6 }] };
    next.subtitles = [{ id: "n1", voice: "nv1", text: "One.", start: 0, end: 2 }, { id: "n2", voice: "nv1", text: "Two.", start: 4, end: 6 }];
    const t = mergeDraft(copy, next);
    for (const v of t.sounds!.filter((s) => s.path.includes("01_x"))) expect(t.subtitles.filter((c) => c.voice === v.id).map((c) => [c.text, c.start])).toEqual([["One.", 0], ["Two.", 4]]);
    expect(new Set(allIds(t)).size).toBe(allIds(t).length);
  });

  for (const [name, merge] of [["render", mergeRender], ["draft", mergeDraft]] as const)
    for (const [where, time] of [["after", 30], ["before", 0]] as const)
      it(`${name}: an old copy pasted ${where} the original leaves the original's edits alone`, () => {
        const c = copied(full(), clip("1"))!;
        const now = merge(userEdit(full(), full()), remade());
        const fixed = { ...now, subtitles: now.subtitles.map((x) => (x.text === "Now one." ? { ...x, text: "MY FIX" } : x)) };
        const original = fixed.segments[0].id;
        const t = merge(userEdit(fixed, pasted(fixed, c, time)!.timeline), remade());
        const words = (id: string) => t.subtitles.filter((x) => x.voice === t.sounds!.find((v) => v.link?.clip === id && v.role === "voice")!.id).map((x) => x.text);
        expect(words(original)).toEqual(["MY FIX", "Now two."]);
        expect(words(t.segments.find((x) => x.label === "1" && x.id !== original)!.id)).toEqual(["Now one.", "Now two."]);
        expect(merge(t, remade()).subtitles).toEqual(t.subtitles);
      });

  it("an old copy of a voice alone gets the new words, the original keeps its edits", () => {
    const c = copied(full(), { type: "sound", id: "v1" })!;
    const now = mergeRender(userEdit(full(), full()), remade());
    const fixed = { ...now, subtitles: now.subtitles.map((x) => (x.text === "Now one." ? { ...x, text: "MY FIX" } : x)) };
    const made = pasted(fixed, c, 21)!;
    const t = mergeRender(userEdit(fixed, made.timeline), remade());
    const words = (id: string) => t.subtitles.filter((x) => x.voice === id).map((x) => x.text);
    expect([words("v1"), words((made.selection as { id: string }).id)]).toEqual([["MY FIX", "Now two."], ["Now one.", "Now two."]]);
  });

  describe("one pasted sentence", () => {
    const again = (...words: string[]) => {
      const t = remade();
      const sentences = words.map((text, i) => ({ text, start: i * 3, end: i * 3 + 2 }));
      t.sounds![0] = { ...t.sounds![0], sentences, length: words.length * 3, duration: words.length * 3 };
      t.subtitles = sentences.map((w, i) => ({ id: `new${i}`, voice: "nv1", ...w }));
      return t;
    };
    const after = (index: number, next: TimelineData) => {
      const made = paste(full(), { type: "sound", id: "v1", sentence: index }, 21);
      const id = (made.selection as { id: string }).id;
      const t = mergeRender(userEdit(full(), made.timeline), next);
      const said = (v?: Sound) => (v ? v.sentences!.filter((x) => (x.start + x.end) / 2 > v.trimIn && (x.start + x.end) / 2 < v.trimIn + v.length).map((x) => x.text) : null);
      const cues = (key: string) => placedCues(t, layout(t).placed).filter((x) => x.voice === key).map((x) => x.text);
      return [t.sounds!.find((v) => v.id === "v1"), t.sounds!.find((v) => v.id === id)].map((v) => [said(v), v ? cues(v.id) : null]);
    };
    it("does not get the script's new sentences", () => {
      expect(after(0, again("One.", "New.", "Two."))).toEqual([[["One.", "New.", "Two."], ["One.", "New.", "Two."]], [["One."], ["One."]]]);
      expect(after(1, again("One.", "Two.", "New."))).toEqual([[["One.", "Two.", "New."], ["One.", "Two.", "New."]], [["Two."], ["Two."]]]);
    });
    it("is the sentence in its place in a new script, and gone with it", () => {
      expect(after(1, again("Now one.", "Now two."))).toEqual([[["Now one.", "Now two."], ["Now one.", "Now two."]], [["Now two."], ["Now two."]]]);
      expect(after(1, again("One."))).toEqual([[["One."], ["One."]], [null, null]]);
    });
    it("alone, its voice deleted, goes without an error", () => {
      const made = paste(full(), { type: "sound", id: "v1", sentence: 1 }, 21).timeline;
      const cut = userEdit(full(), withoutCopied(made, { type: "sound", id: "v1" }));
      const t = mergeRender(cut, again("One."));
      expect(t.sounds!.filter((v) => v.path.includes("01_x"))).toEqual([]);
      expect(t.subtitles.map((x) => x.text)).toEqual(["Free"]);
    });
  });

  it("the second half of a cut walk keeps its cards", () => {
    const t = mergeRender(userEdit(full(), splitAt(full(), 5)!), fresh());
    expect(t.segments.slice(0, 2).map((s) => on(t.overlays, s.id).filter((o) => o.card).length)).toEqual([1, 1]);
  });
});

describe("audio", () => {
  const start = (t: TimelineData, id: string) => placedSounds(t, layout(t).placed).find((s) => s.id === id)!.globalStart;
  it("a voice is pasted at the playhead with its subtitles, on the clip there", () => {
    const { timeline: t, selection } = paste(full(), { type: "sound", id: "v1" }, 21);
    const id = (selection as { id: string }).id;
    expect(start(t, id)).toBe(21);
    expect(t.sounds!.find((s) => s.id === id)).toMatchObject({ link: { clip: "3", at: 1 }, volume: 0.8, track: -1 });
    expect(placedCues(t, layout(t).placed).filter((c) => c.voice === id).map((c) => c.globalStart)).toEqual([21, 24]);
  });
  it("cut takes the subtitles too, and paste brings one of each back", () => {
    const cut = withoutCopied(full(), { type: "sound", id: "v1" });
    expect([cut.sounds!.map((s) => s.id), cut.subtitles.map((c) => c.id)]).toEqual([["v2", "own"], ["c3"]]);
    expect(layout(cut).total).toBe(layout(full()).total);
    expect(paste(cut, { type: "sound", id: "v1" }, 1, full()).timeline.subtitles).toHaveLength(3);
  });
  it("one sentence alone", () => {
    const s: Selection = { type: "sound", id: "v1", sentence: 1 };
    const { timeline: t, selection } = paste(full(), s, 25);
    const made = t.sounds!.find((x) => x.id === (selection as { id: string }).id)!;
    expect([made.trimIn, made.group, start(t, made.id)]).toEqual([3, undefined, 25]);
    expect(t.subtitles.filter((c) => c.voice === made.id).map((c) => c.text)).toEqual(["Two."]);
    const cut = withoutCopied(full(), s);
    expect(cut.subtitles.map((c) => c.text)).toEqual(["One.", "Free"]);
    expect(cut.sounds!.find((x) => x.id === "v1")!.length).toBe(3);
  });
  it("other audio goes to a free lane, and stays inside the video", () => {
    const { timeline: t, selection } = paste(full(), { type: "sound", id: "own" }, 13);
    expect(t.sounds!.find((s) => s.id === (selection as { id: string }).id)).toMatchObject({ start: 13, track: 1, trimIn: 1, length: 3 });
    const end = paste(full(), { type: "sound", id: "own" }, 30).timeline;
    expect(end.sounds![end.sounds!.length - 1].start).toBe(27);
  });
  it("songs do not overlap", () => {
    const song: Sound = { id: "m", path: "a.mp3", label: "a", track: -2, role: "music", start: 0, toEnd: true, trimIn: 2, length: 30, duration: 60, volume: 0.4, duck: false };
    const t = { ...full(), sounds: [song] };
    const { timeline: out } = paste(t, { type: "sound", id: "m" }, 10);
    expect(out.sounds!.map((s) => [s.start, s.length, !!s.toEnd, s.volume, s.duck, s.trimIn])).toEqual([[0, 10, false, 0.4, false, 2], [10, 20, true, 0.4, false, 2]]);
    const cut = withoutCopied(t, { type: "sound", id: "m" });
    expect(cut.sounds).toEqual([]);
    expect(paste(cut, { type: "sound", id: "m" }, 10, t).timeline.sounds![0]).toMatchObject({ start: 10, toEnd: true });
    const short = { ...t, sounds: [{ ...song, toEnd: undefined, length: 4 }] };
    expect(paste(short, { type: "sound", id: "m" }, 10).timeline.sounds![1]).toMatchObject({ start: 10, length: 4, toEnd: undefined });
    expect(pasted(t, copied(t, { type: "sound", id: "m" })!, 30)).toBeNull();
  });
});

describe("titles, banners and subtitles", () => {
  it("a title keeps its look and is the user's own", () => {
    const { timeline: t, selection } = paste(full(), { type: "text", id: "x1" }, 12);
    const x = placedTexts(t, layout(t).placed).find((y) => y.id === (selection as { id: string }).id)!;
    expect([x.title.text, x.globalStart, x.globalEnd, x.kind]).toEqual(["Harbor", 12, 15, undefined]);
    expect(withoutCopied(full(), { type: "text", id: "x1" }).texts).toEqual([]);
  });
  it("a banner stays inside the video", () => {
    const { timeline: t } = paste(full(), { type: "overlay", id: "o1" }, 30);
    const o = placedOverlays(t, layout(t).placed).find((y) => y.segmentId === "3")!;
    expect([o.globalStart, o.globalEnd, o.animIn]).toEqual([26, 30, "fade"]);
  });
  it("a card belongs to its walk", () => {
    expect(copied(full(), { type: "overlay", id: "card1" })).toBeNull();
  });
  it("several subtitles keep the time between them", () => {
    const s: Selection = { type: "cue", id: "c1", ids: ["c1", "c2"] };
    const { timeline: t, selection } = paste(full(), s, 20.5);
    const ids = (selection as { ids: string[] }).ids;
    expect(placedCues(t, layout(t).placed).filter((c) => ids.includes(c.id)).map((c) => [c.text, c.globalStart, c.globalEnd])).toEqual([["One.", 20.5, 22.5], ["Two.", 23.5, 25.5]]);
    expect(withoutCopied(full(), s).subtitles.map((c) => c.id)).toEqual(["c3"]);
  });
  it("there is no place for them in an empty video", () => {
    const none = { ...full(), segments: [], overlays: [], texts: [], subtitles: [], sounds: [] };
    for (const s of [{ type: "text", id: "x1" }, { type: "overlay", id: "o1" }, { type: "cue", id: "c1" }] as Selection[]) expect(pasted(none, copied(full(), s)!, 0)).toBeNull();
    expect(order(pasted(none, copied(full(), clip("1"))!, 0)!.timeline)).toEqual(["1"]);
  });
  it("a duplicate comes right after the original", () => {
    const at = (s: Selection) => {
      const made = duplicated(full(), s)!;
      const { placed } = layout(made.timeline);
      const all = [...placedTexts(made.timeline, placed), ...placedOverlays(made.timeline, placed), ...placedCues(made.timeline, placed)];
      return all.find((x) => x.id === (made.selection as { id: string }).id)!.globalStart;
    };
    expect([at({ type: "text", id: "x1" }), at({ type: "overlay", id: "o1" }), at({ type: "cue", id: "c3" })]).toEqual([4, 6, 19]);
    expect(duplicated(full(), { type: "overlay", id: "card1" })).toBeNull();
  });
});
