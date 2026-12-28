// Keyframes: values of one property at times, and what it is in between. The export's twin: services/vdoprocessing/keyframes.py.

/** How a value goes to the next keyframe; absent: smooth. Four numbers: a curve drawn by the user, as in CSS cubic-bezier. */
export type Ease = "steady" | "jump" | [number, number, number, number];
/** `t`: seconds from the start of a picture or title; of a sound, seconds of its file. */
export interface Key {
  t: number;
  v: number[];
  ease?: Ease;
}
export type Prop = "position" | "size" | "rotation" | "opacity" | "volume";
export type Keys = Partial<Record<Prop, Key[]>>;

/** Nearer than this is the same time. */
export const SAME = 0.05;
const same = (a: number, b: number) => Math.abs(a - b) < SAME;
const inOrder = (list: Key[]) => list.sort((a, b) => a.t - b.t);
const ms = (v: number) => +v.toFixed(3);

const bezier = (a: number, b: number, s: number) => 3 * a * s * (1 - s) ** 2 + 3 * b * s * s * (1 - s) + s ** 3;

export function eased(ease: Ease | undefined, p: number): number {
  if (ease === "jump") return 0;
  if (ease === "steady") return p;
  if (!ease) return p * p * (3 - 2 * p);
  let [lo, hi] = [0, 1];
  for (let i = 0; i < 30; i++) {
    const mid = (lo + hi) / 2;
    if (bezier(ease[0], ease[2], mid) < p) lo = mid;
    else hi = mid;
  }
  return bezier(ease[1], ease[3], lo);
}

export function valueAt(list: Key[] | undefined, t: number): number[] | undefined {
  if (!list?.length) return undefined;
  const next = list.findIndex((k) => k.t > t);
  if (next === 0) return list[0].v;
  if (next < 0) return list[list.length - 1].v;
  const [a, b] = [list[next - 1], list[next]];
  const p = eased(a.ease, (t - a.t) / (b.t - a.t));
  return a.v.map((v, i) => v + (b.v[i] - v) * p);
}

export const keyAt = (list: Key[] | undefined, t: number) => list?.find((k) => same(k.t, t));

export function withKey(list: Key[] | undefined, t: number, v: number[]): Key[] {
  const there = keyAt(list, t);
  if (there) return list!.map((k) => (k === there ? { ...k, v } : k));
  return inOrder([...(list ?? []), { t: ms(t), v }]);
}

export const withoutKey = (list: Key[] | undefined, t: number): Key[] => (list ?? []).filter((k) => !same(k.t, t));

const each = (keys: Keys, change: (list: Key[]) => Key[]): Keys => Object.fromEntries(Object.entries(keys).map(([prop, list]) => [prop, change(list)]));

export const keyTimes = (keys: Keys | undefined): number[] => [...new Set(Object.values(keys ?? {}).flat().map((k) => k.t))].sort((a, b) => a - b);

/** The keyframes at `from` moved to `to`, over any that are there. */
export const retimed = (keys: Keys, from: number, to: number): Keys =>
  each(keys, (list) => {
    const moved = list.filter((k) => same(k.t, from)).map((k) => ({ ...k, t: ms(to) }));
    return moved.length ? inOrder([...withoutKey(list.filter((k) => !same(k.t, from)), to), ...moved]) : list;
  });

/** The keyframes on both sides of `t` changed by `by`, so what is between them moves as one. */
export function lifted(list: Key[], t: number, by: number, max: number): Key[] {
  const next = list.findIndex((k) => k.t > t);
  const ends = next < 0 ? [list.length - 1] : [Math.max(0, next - 1), next];
  return list.map((k, i) => (ends.includes(i) ? { ...k, v: [Math.min(max, Math.max(0, k.v[0] + by))] } : k));
}

export const shifted = (keys: Keys | undefined, by: number): Keys | undefined => keys && each(keys, (list) => list.map((k) => ({ ...k, t: ms(k.t + by) })));

/** The size of something popping in, from 0 past 1 back to 1. */
export const pop = (p: number) => (p >= 1 ? 1 : Math.max(0, 1 + 2.7 * (p - 1) ** 3 + 1.7 * (p - 1) ** 2));
