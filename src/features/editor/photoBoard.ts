import type { ProjectSettings } from "../../types";

export const PRESETS = ["fade", "slide_up", "pop", "drop", "draw_on", "stamp"] as const;
export const LAYER_IDS = ["photos", "trails", "stamp", "powered_by"] as const;
export type Preset = (typeof PRESETS)[number];
export type LayerId = (typeof LAYER_IDS)[number];
export type BoardPlace = "footer" | "center";

export interface BoardLayer {
  in: Preset;
  out: Preset | "none"; // "none": the piece stays to the end
  start: number | null; // null = right after the layer before
  duration: number;
  gap: number | null;
  hidden: boolean;
  place: BoardPlace | null;
}
export type Board = Record<LayerId, BoardLayer>;

export const LEGACY_BOARD: Board = {
  photos: { in: "pop", out: "none", start: 0.3, duration: 0.35, gap: 0.725, hidden: false, place: null },
  trails: { in: "draw_on", out: "none", start: 0.475, duration: 0.55, gap: 0.725, hidden: false, place: null },
  stamp: { in: "stamp", out: "none", start: null, duration: 0.25, gap: null, hidden: false, place: null },
  powered_by: { in: "fade", out: "none", start: 0.3, duration: 0.6, gap: null, hidden: false, place: "center" },
};
export const FACTORY_BOARD: Board = { ...LEGACY_BOARD, powered_by: { ...LEGACY_BOARD.powered_by, place: "footer" } };

const isPreset = (v: unknown): v is Preset => PRESETS.includes(v as Preset);
const seconds = (v: unknown, d: number, lo: number, hi: number) =>
  typeof v === "number" && Number.isFinite(v) ? Math.min(Math.max(v, lo), hi) : d;
const rec = (v: unknown): Record<string, unknown> => (v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {});

export function readBoard(settings: ProjectSettings): Board {
  const stored = rec(rec(rec(settings).photo_board).layers);
  const out = {} as Board;
  for (const id of LAYER_IDS) {
    const d = LEGACY_BOARD[id];
    const raw = rec(stored[id]);
    out[id] = {
      in: isPreset(raw.in) ? raw.in : d.in,
      out: raw.out === "none" || isPreset(raw.out) ? raw.out : d.out,
      start: "start" in raw && raw.start === null ? null : seconds(raw.start, d.start as number, 0, 60),
      duration: seconds(raw.duration, d.duration, 0.1, 10),
      gap: d.gap === null ? null : seconds(raw.gap, d.gap, 0, 10),
      hidden: typeof raw.hidden === "boolean" ? raw.hidden : d.hidden,
      place: d.place === null || (raw.place !== "footer" && raw.place !== "center") ? d.place : raw.place,
    };
  }
  return out;
}

// What the sidecar's `photo_board_spec` returns; the pieces are only passed on to board.js.
export interface BoardSpec {
  size: [number, number];
  background: string;
  pieces: unknown;
  layers: Board;
}

// The spec's layers (already shortened for a long walk) with only the fields the user has set laid on top.
export function mergeSpecLayers(specLayers: Board, settings: ProjectSettings): Board {
  const stored = rec(rec(rec(settings).photo_board).layers);
  const read = readBoard(settings);
  const out = {} as Board;
  for (const id of LAYER_IDS) {
    const set = rec(stored[id]);
    out[id] = { ...specLayers[id] };
    for (const key of Object.keys(LEGACY_BOARD[id]) as (keyof BoardLayer)[]) if (key in set) (out[id] as unknown as Record<string, unknown>)[key] = read[id][key];
  }
  return out;
}
