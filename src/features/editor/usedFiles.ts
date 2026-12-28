import { isPhoto } from "../../services/imageImport";
import type { Waypoint } from "../../types";
import { copiesOf } from "../../utils/fileNames";
import type { TimelineData } from "./model";

// Under video/user: the one video folder "Export for sharing" keeps.
export const FOOTAGE_DIR = "assets/video/user/timeline";
export const MUSIC_DIR = "assets/audio/music";
const OVERLAY_DIR = "assets/image/overlays";

/** The path from the project's folder on, for comparing: stops keep whole paths, the timeline short ones. */
function key(path: string): string {
  const p = path.replace(/\\/g, "/").toLowerCase();
  return p.slice(Math.max(0, p.lastIndexOf("assets/")));
}

/** Files in clips, sounds, songs, banners and stops, and the logo. */
export function usedFiles(t: TimelineData, waypoints: Waypoint[], logo?: string): Set<string> {
  // A stop keeps a photo's outside path until the project is opened again.
  const stops = waypoints.flatMap((w) => [...(w.images ?? []), ...(w.videos ?? []), w.customMarker]).filter((p) => p !== undefined);
  const paths = [
    ...t.segments.map((s) => s.video),
    ...(t.sounds ?? []).map((s) => s.path),
    ...(t.overlays ?? []).map((o) => o.path),
    ...stops.flatMap((p) => [p, ...copiesOf(p)]),
    logo,
  ];
  return new Set(paths.filter((p) => !!p).map((p) => key(p!)));
}

/** Also when the timeline plays a copy of it (footageFrom, copy_asset_file).
 * shortcut: copies are known by their name, so another file of the same name counts too; store the source if that bites. */
export function isUsed(rel: string, used: Set<string>): boolean {
  const file = key(rel);
  if (used.has(file)) return true;
  const [, name, ext] = /([^/]*)(\.[^./]*)$/.exec(file) ?? [];
  if (!name) return false;
  const copied = (dir: string, end: string, number: RegExp) =>
    !file.startsWith(`${dir}/`) &&
    [...used].some((u) => u.startsWith(`${dir}/${name}`) && u.endsWith(end) && number.test(u.slice(dir.length + 1 + name.length, -end.length)));
  const again = /^( \(\d+\))?$/;
  if (isPhoto(file)) return copied(FOOTAGE_DIR, ".mp4", /^(_\d+)?$/) || copied(OVERLAY_DIR, ext, again);
  return copied(FOOTAGE_DIR, ext, again) || copied(MUSIC_DIR, ext, again);
}
