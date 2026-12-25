import { Segment, sourceOf } from "./model";

export type ClipWords = { walkTo: (name: string) => string; overview: string; intro: string; outro: string; finale: string };

// Same as Python's safe_label (videopipeline/helpers.py), which names the clip files.
export const safeLabel = (label: string) => label.replace(/[^\p{L}\p{N} _-]/gu, "").trim().replace(/ /g, "_");

const GENERATED = /^\d\d_(waypoint|attraction|overview|intro|outro|finale)/;

type NamedFile = Pick<Segment, "label" | "video" | "replacedFrom">;

export function clipStop(seg: NamedFile): { type: "walk" | "stop"; name: string; sub: boolean } | null {
  const file = sourceOf(seg).split(/[\\/]/).pop()!.replace(/\.[^.]+$/, "");
  const match = /(02_waypoint|04_attraction)_\d+_(.+?)(?:_cont\d+|_padded|_burned|_subtitled)*$/.exec(file);
  if (!match) return null;
  return { type: match[1] === "02_waypoint" ? "walk" : "stop", name: match[2], sub: /[\\/]sub_course[\\/]/.test(sourceOf(seg)) };
}

export const stopNameOf = (safe: string, stopNames: string[]) => stopNames.find((n) => safeLabel(n) === safe) ?? safe.replace(/_/g, " ");

export function clipTitle(seg: NamedFile, stopNames: string[], words: ClipWords): string {
  const generated = GENERATED.exec(seg.label);
  if (!generated) return seg.label;
  const stop = clipStop(seg);
  if (stop) {
    const name = stopNameOf(stop.name, stopNames);
    return stop.type === "walk" ? words.walkTo(name) : name;
  }
  const part = generated[1];
  return part === "overview" || part === "intro" || part === "outro" || part === "finale" ? words[part] : seg.label;
}
