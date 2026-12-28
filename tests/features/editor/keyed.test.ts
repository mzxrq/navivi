import { describe, expect, it } from "vitest";
import { moveSentence, moveSound, splitSound, trimSound } from "../../../src/features/editor/audio";
import { carryCards } from "../../../src/features/editor/cards";
import { keyedOf, overlayLook, patchKeyed, setValue, textLook, textSpan, volumeAt } from "../../../src/features/editor/keyed";
import {
  emptyTimeline, layout, overlayFrame, overlayStartAt, placedOverlays, placedSounds, placedTexts, splitOverlay, type Overlay, type Segment, type Sound, type TextClip, type TimelineData,
} from "../../../src/features/editor/model";

const seg = (id: string, length = 20): Segment => ({ id, label: id, kind: "route", video: `${id}.mp4`, videoDuration: length, trimIn: 0, trimOut: length, fadeIntoNext: 0 });
const banner = (over: Partial<Overlay> = {}): Overlay => ({ id: "o", segmentId: "b", start: 2, end: 10, kind: "image", path: "o.png", x: 100, y: 200, width: 400, height: 100, ...over });
const title = (over: Partial<TextClip> = {}): TextClip => ({ id: "t", segmentId: "b", start: 2, end: 10, title: { text: "Cave" }, subtitle: { text: "" }, ...over });
const film = (over: Partial<TimelineData> = {}): TimelineData => ({ ...emptyTimeline(), segments: [seg("a"), seg("b")], ...over });
const move = { position: [{ t: 0, v: [300, 250] }, { t: 4, v: [700, 450], ease: "steady" as const }, { t: 8, v: [300, 250] }] };
const seen = (t: TimelineData, time: number) => {
  const o = placedOverlays(t, layout(t).placed).find((x) => time >= x.globalStart && time < x.globalEnd)!;
  return overlayLook(o, time - o.globalStart, o.globalEnd - o.globalStart);
};
const loud = (t: TimelineData, time: number) => {
  const s = placedSounds(t, layout(t).placed).find((x) => time >= x.globalStart && time < x.globalStart + x.length)!;
  return +volumeAt(s, time).toFixed(3);
};

describe("how an overlay looks", () => {
  it("is as before without keyframes", () => {
    for (const o of [banner(), banner({ animIn: "slide", animOut: "fade", opacity: 0.6 }), banner({ y: 900, animOut: "slide" })])
      for (const t of [0, 0.2, 4, 7.8]) {
        const { opacity, y } = overlayFrame(o, t, 8);
        expect(overlayLook(o, t, 8)).toEqual({ cx: 300, cy: y + 50, width: 400, height: 100, opacity, rotation: 0 });
      }
  });
  it("pops about its middle", () => {
    const o = banner({ animIn: "pop" });
    expect(overlayLook(o, 0, 8)).toMatchObject({ cx: 300, cy: 250, width: 0, opacity: 1 });
    expect(overlayLook(o, 0.3, 8).width).toBeGreaterThan(400);
    expect(overlayLook(o, 1, 8)).toMatchObject({ width: 400, height: 100 });
  });
  it("follows its keyframes, with Fade on top", () => {
    const o = banner({ animIn: "fade", keys: { ...move, size: [{ t: 0, v: [1], ease: "steady" }, { t: 4, v: [2] }], rotation: [{ t: 0, v: [90] }], opacity: [{ t: 0, v: [0.5] }] } });
    expect(overlayLook(o, 2, 8)).toEqual({ cx: 500, cy: 350, width: 600, height: 150, opacity: 0.5, rotation: 90 });
    expect(overlayLook(o, 0.25, 8).opacity).toBeCloseTo(0.25);
    expect(overlayLook(o, 6, 8)).toMatchObject({ cx: 500, cy: 350, width: 800 });
  });
});

describe("keyframes stay at their time on the video", () => {
  const t = film({ overlays: [banner({ keys: move })] });
  it("when the overlay is cut", () => {
    const cut = splitOverlay(t, "o", 25)!;
    expect(cut.overlays).toHaveLength(2);
    for (const time of [22, 24, 24.99, 25, 26.5, 29.9]) expect(seen(cut, time)).toEqual(seen(t, time));
  });
  it("when its start is dragged", () => {
    const o = t.overlays![0];
    const later = film({ overlays: [{ ...o, ...overlayStartAt(o, 5) }] });
    for (const time of [25, 26, 29]) expect(seen(later, time)).toEqual(seen(t, time));
    expect(overlayStartAt(banner(), 5)).toEqual({ start: 5 });
  });
  it("when a title's start is dragged, but not when all of it moves", () => {
    const x = film({ texts: [title({ keys: move })] });
    const placed = placedTexts(x, layout(x).placed)[0];
    expect(textSpan(x, placed, 25, 30, "start").keys!.position!.map((k) => k.t)).toEqual([-3, 1, 5]);
    expect(textSpan(x, placed, 25, 33, "move")).toEqual({ segmentId: "b", start: 5, end: 13 });
    expect(textSpan(film({ texts: [title()] }), { ...placed, keys: undefined }, 25, 30, "start")).not.toHaveProperty("keys");
  });
});

describe("a volume over time", () => {
  const song = (over: Partial<Sound> = {}): Sound => ({ id: "m", path: "m.mp3", label: "m", track: -2, role: "music", start: 0, trimIn: 0, length: 30, duration: 8, volume: 0.4, keys: { volume: [{ t: 10, v: [0.4], ease: "steady" }, { t: 20, v: [0] }] }, ...over });
  const t = film({ sounds: [song()] });
  it("is the song's own without keyframes", () => expect(loud(film({ sounds: [song({ keys: undefined })] }), 15)).toBe(0.4));
  it("stays where it was when a looping song is cut or its start dragged past the end of its file", () => {
    const want = [12, 15, 18, 25].map((x) => loud(t, x));
    expect(want).toEqual([0.32, 0.2, 0.08, 0]);
    expect([12, 15, 18, 25].map((x) => loud(splitSound(t, "m", 11)!, x))).toEqual(want);
    expect([12, 15, 18, 25].map((x) => loud(trimSound(t, "m", "start", 11.5), x))).toEqual(want);
  });
  it("goes along with a sound that is moved, and with its speed", () => {
    const s: Sound = { ...song(), role: undefined, track: 0, duration: 40 };
    expect(loud(moveSound(film({ sounds: [s] }), "m", 5), 20)).toBe(0.2);
    expect(loud(film({ sounds: [{ ...s, speed: 2, length: 15 }] }), 7.5)).toBe(0.2);
  });
  it("stays on the words of a voice whose sentence is moved", () => {
    const voice: Sound = {
      id: "v", path: "v.wav", label: "v", role: "voice", track: -1, start: 0, trimIn: 0, length: 10, duration: 10, volume: 1,
      sentences: [{ text: "One.", start: 0, end: 4 }, { text: "Two.", start: 5, end: 9 }], keys: { volume: [{ t: 6, v: [1], ease: "steady" }, { t: 8, v: [0.5] }] },
    };
    const moved = moveSentence(film({ sounds: [voice] }), "v", 1, 12);
    expect(loud(moved, 14)).toBe(0.75);
  });
});

describe("setting a value", () => {
  const at = (t: TimelineData, type: "overlay" | "text" | "sound", id: string) => keyedOf(t, { type, id })!;
  const set = (t: TimelineData, type: "overlay" | "text" | "sound", id: string, prop: "position" | "size" | "rotation" | "opacity" | "volume", v: number[], time: number) => {
    const k = at(t, type, id);
    return patchKeyed(t, k, setValue(k, prop, v, time));
  };
  it("changes the whole time of an overlay without keyframes, about its middle", () => {
    let t = film({ overlays: [banner()] });
    expect(at(t, "overlay", "o")).toMatchObject({ props: ["position", "size", "rotation", "opacity"], from: 22, to: 30 });
    expect(at(t, "overlay", "o").value("position", 25)).toEqual([300, 250]);
    t = set(t, "overlay", "o", "position", [500, 300], 25);
    expect(t.overlays![0]).toMatchObject({ x: 300, y: 250 });
    t = set(t, "overlay", "o", "size", [1.5], 25);
    expect(t.overlays![0]).toMatchObject({ x: 200, y: 225, width: 600, height: 150 });
    expect(at(t, "overlay", "o").value("size", 25)).toEqual([1.5]); // still of the size it had first
    t = set(set(t, "overlay", "o", "rotation", [30], 25), "overlay", "o", "opacity", [0.5], 25);
    expect(t.overlays![0]).toMatchObject({ rotation: 30, opacity: 0.5 });
    expect(t.overlays![0]).not.toHaveProperty("keys");
  });
  it("sets a keyframe at that time when the property has some", () => {
    const t = set(film({ overlays: [banner({ width: 200, height: 50, fullWidth: 400, keys: { size: [{ t: 0, v: [1] }] } })] }), "overlay", "o", "size", [1], 25);
    expect(t.overlays![0]).toMatchObject({ width: 200, keys: { size: [{ t: 0, v: [1] }, { t: 3, v: [2] }] } });
    expect(at(t, "overlay", "o").value("size", 25)).toEqual([1]);
  });
  it("keeps a title's place as a distance from where its settings put it", () => {
    let t = film({ texts: [title({ position: "top", margin_v: 100 })] });
    const [x, y] = at(t, "text", "t").value("position", 25);
    expect(x).toBe(960);
    t = set(t, "text", "t", "position", [x + 40, y - 10], 25);
    expect(t.texts[0].rest).toEqual({ position: [40, -10] });
    expect(textLook(t.texts[0], 3)).toEqual({ dx: 40, dy: -10, size: 1, rotation: 0, opacity: 1 });
    t = { ...t, texts: [{ ...t.texts[0], keys: { size: [{ t: 0, v: [1], ease: "steady" }, { t: 4, v: [3] }] } }] };
    expect(textLook(t.texts[0], 2)).toMatchObject({ dx: 40, size: 2 });
  });
  it("sets the volume of every part of a sound", () => {
    const s: Sound = { id: "m", path: "m.mp3", label: "m", track: 0, start: 5, trimIn: 3, length: 10, duration: 30, volume: 1 };
    let t = set(film({ sounds: [s] }), "sound", "m", "volume", [0.3], 10);
    expect(t.sounds![0].volume).toBe(0.3);
    t = patchKeyed(t, at(t, "sound", "m"), { keys: { volume: [{ t: 3, v: [0.3] }] } });
    t = set(t, "sound", "m", "volume", [0.9], 10);
    expect(t.sounds![0].keys!.volume).toEqual([{ t: 3, v: [0.3] }, { t: 8, v: [0.9] }]);
    expect(at(t, "sound", "m").global(8)).toBe(10);
    expect(at(t, "sound", "m").global(20)).toBeUndefined();
  });
  it("is not there for a clip, a subtitle, nothing, or a title drawn into its clip", () => {
    const t = film({ texts: [title({ burned_in: true })] });
    for (const s of [null, { type: "segment", id: "a" }, { type: "cue", id: "c" }, { type: "text", id: "t" }, { type: "overlay", id: "gone" }] as const) expect(keyedOf(t, s)).toBeNull();
  });
});

it("a card keeps its keyframes when its walk is made again", () => {
  const card = { name: "next", by: "none" as const, states: { "0": "n.png" }, trace: "w.cards.json", clipStart: 0, drawn: [400, 100] as [number, number], at: [100, 200] as [number, number] };
  const old = banner({ kind: "card", card, keys: move, rotation: 5 });
  expect(carryCards([old], [banner({ id: "new", kind: "card", card })])[0]).toMatchObject({ id: "new", keys: move, rotation: 5 });
});
