import type { Waypoint } from "../types";
import type { PhotoCredit } from "../services/placePhotos";

export const MAX_PHOTOS_PER_STOP = 3;

// The short form for under a photo; the file name goes in the tooltip.
export const shortCredit = (c: PhotoCredit) => [c.author || undefined, c.license].filter(Boolean).join(" · ");

// What the video shows over the photo: the typed credit, else the found photo's author and license (photo_credit.py).
export const videoCredit = (c: PhotoCredit | undefined) => (c ? c.text?.trim() || shortCredit(c) : "");

/** `credits` with photo `path`'s credit changed; a hand-typed one (no source page) that ends up empty is dropped. */
export function withCredit(credits: Record<string, PhotoCredit> | undefined, path: string, patch: Partial<PhotoCredit>): Record<string, PhotoCredit> | undefined {
  const next = { title: "", author: "", license: "", url: "", ...credits?.[path], ...patch };
  const out = { ...credits, [path]: next };
  if (!next.url && !next.text?.trim()) delete out[path];
  return Object.keys(out).length > 0 ? out : undefined;
}

// Sites a photo passes through without coming from: a chat or mail, a file converter, an AI image tool.
const RELAY_HOSTS = /(^|\.)((chat|mail|drive)\.google\.com|(chat\.)?usercontent\.google\.com|googleusercontent\.com|convertio\.(co|me)|iloveimg\.com|firefly\.adobe\.com|discord(app)?\.com|line\.me|whatsapp\.com)$/i;

/** The page a downloaded photo came from, from Rust `photo_origin` ([page, file] as Windows noted them): the page,
 *  else the file's own address, skipping relays; null when neither tells. */
export function photoSource([page, file]: [string | null, string | null]): string | null {
  for (const url of [page, file]) {
    try {
      if (url && !RELAY_HOSTS.test(new URL(url).hostname)) return url;
    } catch {
      // not a URL
    }
  }
  return null;
}

export const sourceHost = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
};

export const creditLine = (c: PhotoCredit) => [c.author || undefined, c.license, c.title.replace(/^File:/i, "")].filter(Boolean).join(" · ");

/** One move per photo; a photo with none saved gets what the renderer assumes for it (attraction_step.py). */
export function photoPans(wp: { images?: string[]; imagePans?: string[]; isStopBy?: boolean } | undefined): string[] {
  return (wp?.images ?? []).map((_, i) => wp?.imagePans?.[i] || (wp?.isStopBy ? "none" : "pan-right"));
}

// Photos found online go into the empty slots of a stop and never replace one the user chose. `null` when the stop is full.
export function withFoundPhotos(
  wp: Pick<Waypoint, "images" | "imagePans" | "imageCredits" | "isStopBy">,
  found: { path: string; credit: PhotoCredit }[],
  max = MAX_PHOTOS_PER_STOP,
): Pick<Waypoint, "images" | "imagePans" | "imageCredits"> | null {
  const images = wp.images ?? [];
  const room = Math.max(0, max - images.length);
  const take = found.filter((f) => !images.includes(f.path)).slice(0, room);
  if (take.length === 0) return null;
  return {
    images: [...images, ...take.map((f) => f.path)],
    imagePans: [...photoPans(wp), ...take.map(() => "none")],
    imageCredits: { ...(wp.imageCredits ?? {}), ...Object.fromEntries(take.map((f) => [f.path, f.credit])) },
  };
}

// The same credits under other keys: a saved project names its photos differently from the files they were picked from.
export function renameCredits(credits: Record<string, PhotoCredit> | undefined, renames: Map<string, string>): Record<string, PhotoCredit> | undefined {
  if (!credits) return undefined;
  const out: Record<string, PhotoCredit> = {};
  for (const [key, credit] of Object.entries(credits)) {
    const to = renames.get(key);
    if (to) out[to] = credit;
  }
  return Object.keys(out).length > 0 ? out : undefined;
}

// What the finished video has to credit: the online photos still in use on stops that are in it (one line per photo).
export function collectCredits(waypoints: Waypoint[]): string[] {
  const lines = new Set<string>();
  for (const wp of waypoints) {
    if (wp.skipAssetGeneration) continue;
    // Each of the stop's own videos takes the place of one photo, from the first: those are not in the video.
    for (const image of (wp.images ?? []).slice(wp.videos?.length ?? 0)) {
      const credit = wp.imageCredits?.[image];
      const line = credit && (credit.text?.trim() || creditLine(credit) || credit.url);
      if (line) lines.add(line);
    }
  }
  return [...lines];
}
