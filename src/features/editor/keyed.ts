// What has keyframes in a timeline: an overlay, a title or a sound, read and changed the same way.
import { DEFAULT_TEXT_KICKER_STYLE, DEFAULT_TEXT_SUBTITLE_STYLE, DEFAULT_TEXT_TITLE_STYLE, TEXT_DEFAULT_MARGIN, textBlockCenterY } from "../../utils/textStyle";
import { partsOf, patchSound } from "./audio";
import { type Keys, pop, type Prop, shifted, valueAt, withKey, withoutKey } from "./keyframes";
import {
  anchorCue, cardOf, layout, type Overlay, OVERLAY_ANIM_SECONDS, overlayFrame, placedOverlays, placedSounds, type PlacedSound, placedTexts, type PlacedText, type Sound, type TextClip, type TimelineData,
} from "./model";
import type { Selection } from "./TimelinePane";

/** Where an overlay is `t` seconds after it appears, when it is up for `length`. Its twin: keyframes.overlay_look. */
export function overlayLook(o: Pick<Overlay, "x" | "y" | "width" | "height" | "opacity" | "rotation" | "animIn" | "animOut" | "keys">, t: number, length: number) {
  const size = Math.max(0, valueAt(o.keys?.size, t)?.[0] ?? 1); // a curve of one's own can go past the ends
  const [cx, middle] = valueAt(o.keys?.position, t) ?? [o.x + o.width / 2, o.y + o.height / 2];
  const height = o.height * size;
  const { opacity, y } = overlayFrame({ ...o, y: middle - height / 2, height, opacity: valueAt(o.keys?.opacity, t)?.[0] ?? o.opacity }, t, length);
  const took = Math.min(OVERLAY_ANIM_SECONDS, length / 2);
  const popped = (o.animIn === "pop" ? pop(Math.max(0, t) / took) : 1) * (o.animOut === "pop" ? pop(Math.max(0, length - t) / took) : 1);
  return { cx, cy: y + height / 2, width: o.width * size * popped, height: height * popped, opacity, rotation: valueAt(o.keys?.rotation, t)?.[0] ?? o.rotation ?? 0 };
}

/** What is done to a whole title `t` seconds after it appears: moved by dx, dy, then sized and turned about its `textAnchor`. */
export function textLook(x: Pick<TextClip, "keys" | "rest">, t: number) {
  const of = (prop: Prop, none: number[]) => valueAt(x.keys?.[prop], t) ?? x.rest?.[prop] ?? none;
  const [dx, dy] = of("position", [0, 0]);
  return { dx, dy, size: Math.max(0, of("size", [1])[0]), rotation: of("rotation", [0])[0], opacity: of("opacity", [1])[0] };
}

/** The point a title is placed by: the middle of its lines, at the edge it is aligned to. */
export function textAnchor(x: TextClip): [number, number] {
  const card = cardOf(x);
  if (card) return [card.x + card.width / 2, card.y + card.height / 2];
  const size = (style: object | undefined, base: { font_size: number }) => ({ ...base, ...style }).font_size;
  const [title, sub, kicker] = [x.title, x.subtitle, x.kicker].map((line) => !!line?.text.trim());
  const y = textBlockCenterY(x.position, x.margin_v, size(x.title.style, DEFAULT_TEXT_TITLE_STYLE), size(x.subtitle.style, DEFAULT_TEXT_SUBTITLE_STYLE), title, sub, kicker ? size(x.kicker!.style, DEFAULT_TEXT_KICKER_STYLE) : 0);
  const side = x.margin_h ?? TEXT_DEFAULT_MARGIN;
  return [x.align === "left" ? side : x.align === "right" ? 1920 - side : 960, y];
}

const inFile = (s: PlacedSound, time: number) => s.trimIn + (time - s.globalStart) * (s.speed || 1);
const onVideo = (s: PlacedSound, t: number) => s.globalStart + (t - s.trimIn) / (s.speed || 1);

export const volumeAt = (s: PlacedSound, time: number) => Math.max(0, valueAt(s.keys?.volume, inFile(s, time))?.[0] ?? s.volume);

/** A sound's volume keyframes in seconds of the video, as the export takes them. */
export function volumeKeys(s: PlacedSound) {
  const list = s.keys?.volume?.map((k) => ({ ...k, t: +onVideo(s, k.t).toFixed(3) }));
  const end = s.globalStart + s.length;
  // Of a voice in parts, each part takes those it plays between.
  return list?.filter((_, i) => !(list[i + 1]?.t <= s.globalStart) && !(list[i - 1]?.t >= end));
}

/** A title from `g0` to `g1` on the timeline. Its keyframes stay where they are when only its start is dragged. */
export function textSpan(t: TimelineData, x: PlacedText, g0: number, g1: number, mode: "move" | "start" | "end"): Pick<TextClip, "segmentId" | "start" | "end" | "keys"> {
  const { segmentId, start, end } = anchorCue(t, x, g0, g1, mode !== "move");
  const from = (layout(t).placed.find((p) => p.seg.id === segmentId)?.start ?? 0) + start; // not before its clip
  return { segmentId, start, end, ...(mode === "start" && x.keys ? { keys: shifted(x.keys, x.globalStart - from) } : {}) };
}

export interface Keyed {
  type: "overlay" | "text" | "sound";
  id: string;
  item: Overlay | TextClip | Sound;
  props: Prop[];
  keys: Keys;
  from: number;
  to: number;
  /** The time a keyframe has for a second of the video, and back: nothing where the item does not play it. */
  local(time: number): number;
  global(t: number): number | undefined;
  /** As the user reads it: position the middle in 1920 x 1080, size a share of the item's full size. */
  value(prop: Prop, time: number): number[];
  /** Such a value as a keyframe holds it. */
  stored(prop: Prop, v: number[]): number[];
}

const PICTURE: Prop[] = ["position", "size", "rotation", "opacity"];
export type KeyedPatch = Partial<Overlay> & Partial<TextClip> & Partial<Sound>;

export function keyedOf(timeline: TimelineData, selection: Selection): Keyed | null {
  if (!selection) return null;
  const { placed } = layout(timeline);
  const shown = { ...timeline, off: undefined };
  const { type, id } = selection;
  const span = (from: number, to: number) => ({
    from, to, local: (time: number) => +(time - from).toFixed(3), global: (t: number) => (t < -0.001 || from + t > to + 0.001 ? undefined : from + t),
  });
  if (type === "overlay") {
    const o = placedOverlays(shown, placed, true).find((x) => x.id === id);
    if (!o) return null;
    const share = o.width / (o.fullWidth ?? o.card?.drawn[0] ?? o.width);
    return {
      type, id, item: o, props: PICTURE, keys: o.keys ?? {}, ...span(o.globalStart, o.globalEnd),
      value: (prop, time) => {
        const look = overlayLook({ ...o, animIn: undefined, animOut: undefined }, time - o.globalStart, o.globalEnd - o.globalStart);
        return { position: [look.cx, look.cy], size: [(look.width / o.width) * share], rotation: [look.rotation], opacity: [look.opacity], volume: [] }[prop];
      },
      stored: (prop, v) => (prop === "size" ? [v[0] / share] : v),
    };
  }
  if (type === "text") {
    const x = placedTexts(shown, placed).find((y) => y.id === id);
    if (!x || x.burned_in) return null;
    const [ax, ay] = textAnchor(x);
    return {
      type, id, item: x, props: PICTURE, keys: x.keys ?? {}, ...span(x.globalStart, x.globalEnd),
      value: (prop, time) => {
        const look = textLook(x, time - x.globalStart);
        return { position: [ax + look.dx, ay + look.dy], size: [look.size], rotation: [look.rotation], opacity: [look.opacity], volume: [] }[prop];
      },
      stored: (prop, v) => (prop === "position" ? [v[0] - ax, v[1] - ay] : v),
    };
  }
  if (type !== "sound") return null;
  const ids = partsOf(timeline, id).map((s) => s.id);
  const parts = placedSounds(shown, placed).filter((s) => ids.includes(s.id));
  if (!parts.length) return null;
  const away = (s: PlacedSound, time: number) => Math.max(s.globalStart - time, time - s.globalStart - s.length, 0);
  const nearest = (time: number) => parts.reduce((a, b) => (away(b, time) < away(a, time) ? b : a));
  return {
    type, id, item: parts[0], props: ["volume"], keys: parts[0].keys ?? {},
    from: Math.min(...parts.map((s) => s.globalStart)), to: Math.max(...parts.map((s) => s.globalStart + s.length)),
    local: (time) => +inFile(nearest(time), time).toFixed(3),
    global: (t) => parts.map((s) => [s, onVideo(s, t)] as const).find(([s, time]) => away(s, time) < 0.001)?.[1],
    value: (_prop, time) => [volumeAt(nearest(time), time)],
    stored: (_prop, v) => v,
  };
}

/** The nearest time at which it is there. */
export const within = (k: Pick<Keyed, "from" | "to">, time: number) => Math.min(k.to, Math.max(k.from, time));

/** The change that gives `prop` that value: a keyframe at `time` when it has some, else the value for the whole time. */
export function setValue(k: Keyed, prop: Prop, v: number[], time: number): KeyedPatch {
  const stored = k.stored(prop, v);
  if (k.keys[prop]?.length) return { keys: { ...k.keys, [prop]: withKey(k.keys[prop], k.local(within(k, time)), stored) } };
  return settled(k, { [prop]: v });
}

/** The values as the item's own, for its whole time. */
export function settled(k: Keyed, values: Partial<Record<Prop, number[]>>): KeyedPatch {
  if (k.type === "sound") return values.volume ? { volume: values.volume[0] } : {};
  if (k.type === "text") {
    const rest = Object.fromEntries(Object.entries(values).map(([prop, v]) => [prop, k.stored(prop as Prop, v)]));
    return { rest: { ...(k.item as TextClip).rest, ...rest } };
  }
  const o = k.item as Overlay;
  const full = o.fullWidth ?? o.card?.drawn[0] ?? o.width;
  const width = values.size ? Math.max(1, Math.round(full * values.size[0])) : o.width;
  const height = values.size ? Math.round((width * o.height) / o.width) : o.height;
  const [cx, cy] = values.position ?? [o.x + o.width / 2, o.y + o.height / 2];
  return {
    ...(values.position || values.size ? { x: Math.round(cx - width / 2), y: Math.round(cy - height / 2) } : {}),
    ...(values.size ? { width, height, ...(o.card ? {} : { fullWidth: full }) } : {}),
    ...(values.rotation ? { rotation: values.rotation[0] || undefined } : {}),
    ...(values.opacity ? { opacity: values.opacity[0] } : {}),
  };
}

/** Without those keyframes (all, or those at `at`); a property that loses its last one keeps the value it has at `time`. */
export function removeKeys(k: Keyed, props: Prop[], time: number, at?: number): KeyedPatch {
  const keys: Keys = { ...k.keys };
  const values: Partial<Record<Prop, number[]>> = {};
  for (const prop of props) {
    if (!keys[prop]?.length) continue;
    const left = at === undefined ? [] : withoutKey(keys[prop], at);
    if (left.length) keys[prop] = left;
    else {
      delete keys[prop];
      values[prop] = k.value(prop, within(k, time));
    }
  }
  return { ...settled(k, values), keys: Object.keys(keys).length ? keys : undefined };
}

export function patchKeyed(t: TimelineData, k: Pick<Keyed, "type" | "id">, patch: KeyedPatch): TimelineData {
  if (k.type === "sound") return patchSound(t, k.id, patch);
  const change = <T extends { id: string }>(x: T) => (x.id === k.id ? { ...x, ...patch } : x);
  return k.type === "text" ? { ...t, texts: t.texts.map(change) } : { ...t, overlays: t.overlays?.map(change) };
}
