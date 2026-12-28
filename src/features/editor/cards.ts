import { readTextFile } from "@tauri-apps/plugin-fs";
import { t } from "@lingui/core/macro";
import type { Keys, Prop } from "./keyframes";
import type { Overlay } from "./model";

export const CARD_FRAME: [number, number] = [1920, 1080];
// One layer for every card: the first track above V2 (track 0).
export const CARD_TRACK = 1;

export interface CardRef {
  name: string;
  by: "window" | "share" | "heading" | "none";
  // State key -> absolute picture path.
  states: Record<string, string>;
  // Absolute path of the leg's `.cards.json`; its trace runs in the leg's time.
  trace: string;
  // Where in the leg's trace this entry's clip file begins. Trace time = clipStart + the clip's trimIn + seconds into
  // the entry; `placedOverlays` folds the trimIn in, so read `clipStart` from there.
  clipStart: number;
  // The clip's playback speed (set by `placedOverlays`); trace time advances this fast per timeline second.
  speed?: number;
  // The picture size as rendered: a box that differs from it was resized by the team.
  drawn: [number, number];
  // Where the render put it: a card still there follows the next render's layout. Missing in older timelines.
  at?: [number, number];
}

export interface Trace {
  seconds: number[];
  share: number[];
  heading: number[];
  window: [number, number][];
  clip_starts: number[];
}

const traces = new Map<string, Promise<Trace>>();

export function cardTrace(path: string): Promise<Trace> {
  let t = traces.get(path);
  if (!t) {
    t = readTextFile(path).then((s) => (JSON.parse(s) as { trace: Trace }).trace);
    t.catch(() => traces.delete(path));
    traces.set(path, t);
  }
  return t;
}

/** A render rewrites the card files: forget what was read. */
export const clearCardTraces = () => traces.clear();

/** The card's picture at `seconds` of the leg's trace (the nearest sample at or before it). */
export function cardStateAt(card: Pick<CardRef, "by" | "states">, trace: Trace, seconds: number): string {
  let lo = 0;
  for (let hi = trace.seconds.length - 1; lo < hi; ) {
    const mid = (lo + hi + 1) >> 1;
    if (trace.seconds[mid] <= seconds) lo = mid;
    else hi = mid - 1;
  }
  // Python's themed_leg._states keys: "a-b", the heading step, the share in whole percent, "0".
  const key =
    card.by === "window" ? trace.window[lo]?.join("-")
    : card.by === "heading" ? String(trace.heading[lo])
    : card.by === "share" ? String(Math.round(Math.min(1, Math.max(0, trace.share[lo])) * 100))
    : "0";
  const states = card.states;
  if (key !== undefined && key in states) return states[key];
  // A key the card file did not draw: the nearest number, else the first picture.
  const n = Number(key);
  const keys = Object.keys(states);
  const near = Number.isFinite(n) ? keys.reduce<string | undefined>((b, k) => (b === undefined || Math.abs(Number(k) - n) < Math.abs(Number(b) - n) ? k : b), undefined) : undefined;
  return states[near ?? keys[0]] ?? "";
}

/** One overlay for a `cards` entry of a timeline.json track (the leg's own card, over the whole entry). */
export function cardOverlay(c: any, segmentId: string, clipStart: number, length: number, id: string): Overlay {
  const states: Record<string, string> = c.states ?? {};
  return {
    id,
    segmentId,
    start: 0,
    end: length,
    track: CARD_TRACK,
    kind: "card",
    path: Object.values(states)[0] ?? "",
    x: Number(c.x) || 0,
    y: Number(c.y) || 0,
    width: Number(c.width) || 0,
    height: Number(c.height) || 0,
    ...(c.anim === "fade" || c.anim === "slide" ? { animIn: c.anim } : {}),
    card: { name: String(c.name), by: c.by ?? "none", states, trace: String(c.trace ?? ""), clipStart, drawn: [Number(c.width) || 0, Number(c.height) || 0], at: [Number(c.x) || 0, Number(c.y) || 0] },
  };
}

const cardKey = (o: Overlay) => `${o.card?.trace}|${o.card?.name}`;

/** The fresh render's cards with the team's place (if they moved it) and hiding from the old card of the same leg and name, and its size if the team resized it. */
export function carryCards(prev: Overlay[] | undefined, fresh: Overlay[]): Overlay[] {
  const old = new Map((prev ?? []).filter((o) => o.card).map((o) => [cardKey(o), o]));
  return fresh.map((o) => {
    const m = old.get(cardKey(o));
    if (!m) return o;
    const [dw, dh] = m.card!.drawn ?? [m.width, m.height];
    const resized = m.width !== dw || m.height !== dh;
    const at = m.card!.at;
    const moved = !at || m.x !== at[0] || m.y !== at[1];
    return { ...o, ...(moved ? { x: m.x, y: m.y } : {}), ...(resized ? { width: m.width, height: m.height } : {}), ...(m.hidden ? { hidden: true } : {}), ...(m.keys ? { keys: m.keys } : {}), ...(m.rotation ? { rotation: m.rotation } : {}) };
  });
}

/** The timeline with every card's picture and trace path put through `resolve` (project moved, .nvv imported). */
export async function resolveCardPaths<T extends { overlays?: Overlay[] }>(t: T, resolve: (p: string) => Promise<string>): Promise<T> {
  if (!t.overlays?.some((o) => o.card)) return t;
  const overlays = await Promise.all(
    t.overlays.map(async (o) => {
      if (!o.card) return o;
      const entries = await Promise.all(Object.entries(o.card.states).map(async ([k, p]) => [k, await resolve(p)] as const));
      const states = Object.fromEntries(entries);
      return { ...o, path: Object.values(states)[0] ?? o.path, card: { ...o.card, states, trace: await resolve(o.card.trace) } };
    }),
  );
  return { ...t, overlays };
}

/** `patch` on every card overlay named `cardName`, on every leg. */
export function applyToLegs<T extends { overlays?: Overlay[] }>(timeline: T, cardName: string, patch: Partial<Overlay>): T {
  if (!timeline.overlays?.some((o) => o.card?.name === cardName)) return timeline;
  return { ...timeline, overlays: timeline.overlays.map((o) => (o.card?.name === cardName ? { ...o, ...patch } : o)) };
}

/** What `patch` changes on card `o`, for the same card of another walk: its own keyframes and place stay where the edit did not touch them. */
function sameChange(o: Overlay, patch: Partial<Overlay>, other: Overlay): Partial<Overlay> {
  const change = Object.fromEntries(Object.entries(patch).filter(([key, v]) => v !== o[key as keyof Overlay])) as Partial<Overlay>;
  if ("keys" in change) {
    const props = Object.keys({ ...o.keys, ...patch.keys }) as Prop[];
    const keys: Keys = { ...other.keys };
    for (const prop of props) {
      if (patch.keys?.[prop] === o.keys?.[prop]) continue;
      if (patch.keys?.[prop]) keys[prop] = patch.keys[prop];
      else delete keys[prop];
    }
    change.keys = Object.keys(keys).length ? keys : undefined;
  }
  if (change.width) {
    // The same share of the size it is drawn at, about the same middle; the cards of two walks can differ in width.
    const width = Math.round((change.width / (o.card?.drawn[0] ?? o.width)) * (other.card?.drawn[0] ?? other.width));
    const height = Math.round((width * other.height) / other.width);
    const middle = (x: Overlay) => [x.x + x.width / 2, x.y + x.height / 2];
    const [was, now] = [middle(o), middle({ ...o, ...patch })];
    const [cx, cy] = middle(other).map((own, i) => (Math.abs(now[i] - was[i]) > 1 ? now[i] : own));
    Object.assign(change, { width, height, x: Math.round(cx - width / 2), y: Math.round(cy - height / 2) });
  }
  return change;
}

/** One edit of a card as one new timeline: on its own leg, or on every card of its name (a single undo step either way). */
export function editCard<T extends { overlays?: Overlay[] }>(timeline: T, id: string, patch: Partial<Overlay>, scope: "leg" | "all"): T {
  const o = timeline.overlays?.find((x) => x.id === id);
  if (!o) return timeline;
  if (scope === "all" && o.card)
    return { ...timeline, overlays: timeline.overlays!.map((x) => (x.id === id ? { ...x, ...patch } : x.card?.name === o.card!.name ? { ...x, ...sameChange(o, patch, x) } : x)) };
  return { ...timeline, overlays: timeline.overlays!.map((x) => (x.id === id ? { ...x, ...patch } : x)) };
}

/** The label of a card in the timeline: a built-in card's own name, else the name it has (a banner of the team's). */
export const cardLabel = (name: string): string =>
  ({ next: t`Next stop`, leg_banner: t`Leg title`, compass: t`Compass`, leg_rail: t`Route progress`, remaining: t`Distance left` })[name] ?? name;

/** After `redraw_cards`: each card takes the size its `.cards.json` now reports (`sizes[trace][name]`), unless the team resized it; its x and y stay. Always a new object, so the preview loads the pictures again. */
export function redrawnCards<T extends { overlays?: Overlay[] }>(timeline: T, sizes: Record<string, Record<string, [number, number]>>): T {
  return {
    ...timeline,
    overlays: timeline.overlays?.map((o) => {
      const s = o.card && sizes[o.card.trace]?.[o.card.name];
      if (!o.card || !s) return o;
      const resized = o.width !== o.card.drawn[0] || o.height !== o.card.drawn[1];
      return { ...o, ...(resized ? {} : { width: s[0], height: s[1] }), card: { ...o.card, drawn: s } };
    }),
  };
}

/** Every card (picture, drawn size and box) grown or shrunk from text size `from` to `to`, keeping its top-left corner unless that would leave the frame (then it is pulled back in); redrawn sharper by `redraw_cards`. */
export function scaleCards<T extends { overlays?: Overlay[] }>(timeline: T, from: number, to: number): T {
  if (from === to || !timeline.overlays?.some((o) => o.card)) return timeline;
  const k = to / from;
  const r = (n: number) => Math.round(n * k);
  return {
    ...timeline,
    overlays: timeline.overlays.map((o) => {
      if (!o.card) return o;
      const [width, height] = [r(o.width), r(o.height)];
      const inside = (n: number, size: number, max: number) => Math.max(0, Math.min(n, max - size));
      const [x, y] = [inside(o.x, width, CARD_FRAME[0]), inside(o.y, height, CARD_FRAME[1])];
      const { at } = o.card;
      const unmoved = at && o.x === at[0] && o.y === at[1];
      return { ...o, width, height, x, y, card: { ...o.card, drawn: [r(o.card.drawn[0]), r(o.card.drawn[1])], ...(unmoved ? { at: [x, y] as [number, number] } : {}) } };
    }),
  };
}
