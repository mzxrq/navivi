import type { Segment, TimelineData } from "./model";

/** How a clip gives way to the next one; absent with a length = a fade. The export draws the same (vdoexporter._transition_into). */
export type Transition = "black" | "slide" | "wipe";
export interface TransitionChoice {
  kind?: Transition;
  seconds: number;
}

/** The leaving picture, on top of the one that comes in; `p` runs from 0 to 1. */
export function leavingStyle(kind: Transition | undefined, p: number): { opacity: number; transform?: string; clipPath?: string } {
  if (kind === "slide") return { opacity: 1, transform: `translateX(${-p * 100}%)` };
  if (kind === "wipe") return { opacity: 1, clipPath: `inset(0 0 0 ${p * 100}%)` };
  if (kind === "black") return { opacity: p < 0.5 ? 1 : 0 };
  return { opacity: 1 - p };
}

/** How black the whole picture is. */
export const blackness = (kind: Transition | undefined, p: number) => (kind === "black" ? 1 - Math.abs(2 * p - 1) : 0);

const withChoice = ({ transition: _old, ...s }: Segment, { kind, seconds }: TransitionChoice): Segment => ({
  ...s,
  fadeIntoNext: seconds,
  ...(kind && seconds > 0 ? { transition: kind } : {}),
});

export const setTransition = (t: TimelineData, id: string, choice: TransitionChoice): TimelineData => ({
  ...t,
  segments: t.segments.map((s) => (s.id === id ? withChoice(s, choice) : s)),
});

export const setAllTransitions = (t: TimelineData, choice: TransitionChoice): TimelineData => ({
  ...t,
  segments: t.segments.map((s, i) => (i < t.segments.length - 1 ? withChoice(s, choice) : s)),
});
