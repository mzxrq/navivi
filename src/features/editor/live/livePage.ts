import { convertFileSrc } from "@tauri-apps/api/core";
import { legOf, walkLegOf } from "../../../services/stopRegen";
import { speedOf, trimmedLength, type Segment } from "../model";
import type { Stop } from "../../../utils/courses";

export type Rgb = [number, number, number];
export interface LivePlan {
  path: string;
  // When it was written: a walk made again has a new plan at the same place.
  made: number;
  fps: number;
  size: [number, number];
  frames: number;
  clips: { file: string; start: number }[];
}
/** What services/live_walks.py says of a walk that has a video. `recorded`: the video has `color`. */
export interface LiveWalk {
  leg: number;
  color: Rgb;
  recorded: boolean;
  plan: LivePlan | null;
}
export interface LivePiece {
  leg: number;
  fps: number;
  start: number;
  last: number;
}

const fileOf = (path: string) => path.split(/[\\/]/).pop()!.replace(/_padded(?=\.[^.]+$)/, "");

/** The walk whose video this clip plays; null for the user's own footage and for a clip with its subtitles drawn in. */
export const walkOf = (walks: LiveWalk[], seg: Segment) => {
  if (seg.own || seg.replacedFrom || !seg.video || /[\\/]sub_course[\\/]/.test(seg.video)) return null;
  const file = fileOf(seg.video);
  return walks.find((w) => w.plan?.clips.some((c) => c.file === file) || (!w.plan && legOf(seg) === w.leg && !/_subtitled/.test(file))) ?? null;
};

/** The walks this timeline plays; not those from before the stops changed, whose numbers now mean other stops. */
export const currentWalks = (walks: LiveWalk[], segments: Segment[], waypoints: Stop[]) => {
  const legs = new Set(segments.map((s) => walkLegOf(s, waypoints)));
  return walks.filter((w) => legs.has(w.leg));
};

/** The frames of its walk's plan that this clip plays; null when it has no plan. */
export function pieceOf(walks: LiveWalk[], seg: Segment): LivePiece | null {
  const walk = walkOf(walks, seg);
  if (!walk?.plan) return null;
  const { clips, fps, frames } = walk.plan;
  const i = clips.findIndex((c) => c.file === fileOf(seg.video));
  return { leg: walk.leg, fps, start: clips[i].start, last: (clips[i + 1]?.start ?? frames) - 1 };
}

/** The plan's frame at `local` seconds into the clip; a clip longer than its walk holds the last one, like its video. */
export const liveFrame = (piece: LivePiece, seg: Segment, local: number) =>
  Math.min(piece.last, piece.start + Math.floor((seg.trimIn + Math.min(local, trimmedLength(seg)) * speedOf(seg)) * piece.fps + 1e-6));

const folderOf = (planPath: string) => planPath.replace(/\\/g, "/").replace(/[^/]+$/, "");
export const liveFolderUrl = (planPath: string) => convertFileSrc(folderOf(planPath));
/** The page's own address, not `srcdoc`: that would inherit this app's policy, which stops its scripts. */
export const livePageUrl = (plan: LivePlan, key: string) => `${convertFileSrc(`${folderOf(plan.path)}leg.html`)}?v=${plan.made}#${encodeURIComponent(key)}`;
