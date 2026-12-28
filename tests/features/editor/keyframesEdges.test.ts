import { describe, expect, it } from "vitest";
import { editCard } from "../../../src/features/editor/cards";
import { keyedOf, removeKeys, setValue, textSpan, volumeKeys } from "../../../src/features/editor/keyed";
import { emptyTimeline, layout, type Overlay, placedSounds, placedTexts, type Segment, splitAt, type TextClip, type TimelineData } from "../../../src/features/editor/model";

const seg = (id: string): Segment => ({ id, label: id, kind: "custom", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, fadeIntoNext: 0 });
const film = (over: Partial<TimelineData>): TimelineData => ({ ...emptyTimeline(), segments: [seg("a"), seg("b")], ...over });
const title = (over: Partial<TextClip>): TextClip => ({ id: "t", segmentId: "b", start: 1, end: 8, title: { text: "Cave" }, subtitle: { text: "" }, keys: { opacity: [{ t: 2, v: [0] }] }, ...over });
/** When on the video each title's keyframe is. */
const seen = (t: TimelineData) => placedTexts(t, layout(t).placed).map((x) => x.globalStart + x.keys!.opacity![0].t);

describe("a title's keyframes stay where they are", () => {
  it("when its start is dragged past the start of its clip", () => {
    const t = film({ texts: [title({})] });
    const [x] = placedTexts(t, layout(t).placed);
    expect(seen(t)).toEqual([13]);
    expect(seen({ ...t, texts: [{ ...t.texts[0], ...textSpan(t, x, 5, x.globalEnd, "start") }] })).toEqual([13]);
  });
  it("when its clip is cut under it", () => {
    const t = film({ texts: [title({ segmentId: "a", start: 2, end: 9, keys: { opacity: [{ t: 3, v: [0] }] } })] });
    expect(seen(t)).toEqual([5]);
    expect(seen(splitAt(t, 4)!)).toEqual([5]);
    expect(seen(splitAt(t, 8)!)).toEqual([5]);
  });
});

it("a part of a sound takes only the volume points that are heard in it", () => {
  const volume = [0, 2, 4, 6, 8, 12].map((t) => ({ t, v: [t / 12] }));
  const t = film({ sounds: [{ id: "s", path: "s.mp3", label: "s", track: 0, start: 1, trimIn: 5, length: 2, duration: 20, volume: 1, keys: { volume } }] });
  expect(volumeKeys(placedSounds(t, layout(t).placed)[0])!.map((k) => k.t)).toEqual([0, 2, 4]); // file seconds 4, 6 and 8
});

describe("a change to every walk's card", () => {
  const card = (id: string, over: Partial<Overlay> = {}): Overlay => ({
    id, segmentId: id, start: 0, end: 5, kind: "card", path: "p.png", x: 100, y: 200, width: 300, height: 100, card: { name: "next", by: "none", states: {}, trace: "t", clipStart: 0, drawn: [300, 100] }, ...over,
  });
  const wide = card("b", { x: 50, y: 700, width: 600, card: { ...card("b").card!, drawn: [600, 100] } });
  const all = (t: TimelineData, patch: Partial<Overlay>) => editCard(t, "a", patch, "all").overlays![1];

  it("leaves what did not change: another walk's keyframes, its other coordinate", () => {
    const position = [{ t: 1, v: [5, 5] }];
    const t = film({ overlays: [card("a"), { ...wide, keys: { position } }] });
    const k = keyedOf(t, { type: "overlay", id: "a" })!;
    expect(all(t, { keys: { opacity: [{ t: 0, v: [0] }] } }).keys).toEqual({ position, opacity: [{ t: 0, v: [0] }] });
    expect(all(t, setValue(k, "position", [450, 250], 0))).toMatchObject({ x: 300, y: 700 });
  });
  it("sizes each by its own width, about its middle", () => {
    const t = film({ overlays: [card("a"), wide] });
    const k = keyedOf(t, { type: "overlay", id: "a" })!;
    expect(all(t, setValue(k, "size", [0.5], 0))).toMatchObject({ width: 300, height: 50, x: 200, y: 725 });
  });
  it("takes a property's keyframes off each, and only those", () => {
    const keys = { size: [{ t: 0, v: [2] }], rotation: [{ t: 0, v: [9] }] };
    const t = film({ overlays: [card("a", { keys }), { ...wide, keys }] });
    const b = all(t, removeKeys(keyedOf(t, { type: "overlay", id: "a" })!, ["size"], 0));
    expect(b.keys).toEqual({ rotation: [{ t: 0, v: [9] }] });
    expect(b).toMatchObject({ width: 1200, height: 200 });
  });
});

it("one time is taken off every property that has it, and the last one leaves its value", () => {
  const o: Overlay = { id: "o", segmentId: "a", start: 0, end: 5, kind: "image", path: "p.png", x: 100, y: 200, width: 300, height: 100, keys: { opacity: [{ t: 1, v: [0.5] }], rotation: [{ t: 1, v: [5] }, { t: 3, v: [9] }] } };
  const k = keyedOf(film({ overlays: [o] }), { type: "overlay", id: "o" })!;
  expect(removeKeys(k, k.props, 1, 1)).toEqual({ opacity: 0.5, keys: { rotation: [{ t: 3, v: [9] }] } });
});
