// The shape of a banner or section, in fractions of its box; no shape = rectangle. Python's rule is services/shapes.py.
export type Point = [number, number];
export type Shape = { kind: "ellipse" } | { kind: "polygon"; points: Point[]; round?: number };
export type ShapePreset = "rect" | "rounded" | "ellipse" | "polygon" | "slant";

const BOX: Point[] = [[0, 0], [1, 0], [1, 1], [0, 1]];
const round4 = (n: number) => Math.round(n * 1e4) / 1e4 + 0; // + 0: no -0
const within = (v: unknown, top: number) => typeof v === "number" && v >= 0 && v <= top;
const samePoints = (a: Point[], b: Point[]) => a.length === b.length && a.every((p, i) => p[0] === b[i][0] && p[1] === b[i][1]);

export function validShape(v: unknown): v is Shape {
  const s = v as { kind?: unknown; points?: unknown; round?: unknown } | null;
  if (s?.kind === "ellipse") return true;
  return s?.kind === "polygon" && Array.isArray(s.points) && s.points.length >= 3 && s.points.length <= 8
    && s.points.every((p) => Array.isArray(p) && p.length === 2 && within(p[0], 1) && within(p[1], 1))
    && (s.round === undefined || within(s.round, 0.5));
}

/** Corners from the top, clockwise, stretched to fill the box. */
export function regularPolygon(sides: number): Shape {
  const raw = Array.from({ length: sides }, (_, i) => {
    const a = (2 * Math.PI * i) / sides - Math.PI / 2;
    return [Math.cos(a), Math.sin(a)];
  });
  const stretch = (k: number) => { const all = raw.map((p) => p[k]); const low = Math.min(...all); return (v: number) => round4((v - low) / (Math.max(...all) - low)); };
  const x = stretch(0), y = stretch(1);
  return { kind: "polygon", points: raw.map((p) => [x(p[0]), y(p[1])]) };
}

export const slanted = (s: number): Shape => ({ kind: "polygon", points: s >= 0 ? [[round4(s), 0], [1, 0], [round4(1 - s), 1], [0, 1]] : [[0, 0], [round4(1 + s), 0], [1, 1], [round4(-s), 1]] });

export function presetShape(preset: ShapePreset): Shape | undefined {
  switch (preset) {
    case "rect": return undefined;
    case "rounded": return { kind: "polygon", points: BOX.map(([x, y]) => [x, y]), round: 0.15 };
    case "ellipse": return { kind: "ellipse" };
    case "polygon": return regularPolygon(5);
    case "slant": return slanted(0.15);
  }
}

/** The slant of a slanted shape (0 for the plain box), or null when the corners are not a slant. */
export function slantOf(shape?: Shape): number | null {
  if (shape?.kind !== "polygon" || shape.points.length !== 4) return null;
  const s = shape.points[0][0] || -shape.points[3][0] || 0;
  return samePoints(shape.points, (slanted(s) as { points: Point[] }).points) ? s : null;
}

export function presetOf(shape?: Shape): ShapePreset {
  if (!shape) return "rect";
  if (shape.kind === "ellipse") return "ellipse";
  if (samePoints(shape.points, BOX)) return "rounded";
  return slantOf(shape) === null ? "polygon" : "slant";
}

/** The px points round `shape` in a `w` x `h` box; the same rule as the video's. */
export function outline(shape: Shape | undefined, w: number, h: number): Point[] {
  if (shape?.kind === "ellipse") {
    return Array.from({ length: 64 }, (_, i) => {
      const a = (2 * Math.PI * i) / 64 - Math.PI / 2;
      return [(w / 2) * (1 + Math.cos(a)), (h / 2) * (1 + Math.sin(a))];
    });
  }
  const corners = (shape?.points ?? BOX).map(([x, y]): Point => [x * w, y * h]);
  const radius = (shape?.round ?? 0) * Math.min(w, h);
  if (!radius) return corners;
  return corners.flatMap((corner, i) => {
    const before = corners[(i - 1 + corners.length) % corners.length], after = corners[(i + 1) % corners.length];
    const cut = Math.min(radius, Math.hypot(corner[0] - before[0], corner[1] - before[1]) / 2, Math.hypot(corner[0] - after[0], corner[1] - after[1]) / 2);
    const toward = (end: Point): Point => {
      const length = Math.hypot(end[0] - corner[0], end[1] - corner[1]);
      const share = length ? cut / length : 0;
      return [corner[0] + (end[0] - corner[0]) * share, corner[1] + (end[1] - corner[1]) * share];
    };
    const a = toward(before), b = toward(after);
    return Array.from({ length: 9 }, (_, step): Point => {
      const u = step / 8;
      return [0, 1].map((k) => (1 - u) ** 2 * a[k] + 2 * u * (1 - u) * corner[k] + u ** 2 * b[k]) as Point;
    });
  });
}

/** `shape` with corner `at` moved to (x, y), kept inside the box. */
export function movePoint(shape: Shape, at: number, x: number, y: number): Shape {
  if (shape.kind !== "polygon") return shape;
  const inside = (n: number) => round4(Math.min(1, Math.max(0, n)));
  return { ...shape, points: shape.points.map((p, i): Point => (i === at ? [inside(x), inside(y)] : p)) };
}
