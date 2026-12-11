// A banner's or section's paint and a page's background fill. Python's rules are services/paint.py: refuse the same values.
export type Edge = "bottom" | "top" | "left" | "right";
export interface Fill { color: string; color2?: string; angle?: number }
export interface Stroke { color: string; width: number }
export interface Tint { color: string; from: Edge; size: number; strength: number }
export interface Paint { fill?: Fill; stroke?: Stroke; shadow?: boolean; tint?: Tint }

const color = (v: unknown) => typeof v === "string" && /^#[0-9a-fA-F]{6}$/.test(v);
const within = (v: unknown, top: number) => typeof v === "number" && v >= 0 && v <= top;
const isObject = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);

export const validFill = (f: unknown): f is Fill =>
  isObject(f) && color(f.color) && (f.color2 === undefined || color(f.color2)) && (f.angle === undefined || within(f.angle, 360));

export function validPaint(p: unknown): p is Paint {
  if (!isObject(p)) return false;
  const { fill, stroke, shadow, tint } = p;
  return (fill === undefined || validFill(fill))
    && (stroke === undefined || (isObject(stroke) && color(stroke.color) && within(stroke.width, 40)))
    && (shadow === undefined || typeof shadow === "boolean")
    && (tint === undefined || (isObject(tint) && color(tint.color) && ["bottom", "top", "left", "right"].includes(tint.from as string) && within(tint.size, 1) && within(tint.strength, 1)));
}

/** The fill as CSS; the angle is 0 left to right, 90 top to bottom. */
export const fillCss = (f: Fill) => (f.color2 ? `linear-gradient(${(f.angle ?? 0) + 90}deg, ${f.color}, ${f.color2})` : f.color);

/** The text color that reads on a fill; Python's twin is hudtheme/cards.py _fill_css. */
export function textOn(f: Fill): string {
  const [r, g, b] = [1, 3, 5].map((i) => Math.floor((parseInt(f.color.slice(i, i + 2), 16) + parseInt((f.color2 ?? f.color).slice(i, i + 2), 16)) / 2));
  return 0.299 * r + 0.587 * g + 0.114 * b < 150 ? "#FFFFFF" : "#1A1A1A";
}

/** `paint` with `patch` laid over it, `undefined` removing a part; undefined when nothing is left. */
export function patchPaint(paint: Paint | undefined, patch: Paint): Paint | undefined {
  const next = Object.fromEntries(Object.entries({ ...paint, ...patch }).filter(([, v]) => v !== undefined));
  return Object.keys(next).length ? next : undefined;
}
