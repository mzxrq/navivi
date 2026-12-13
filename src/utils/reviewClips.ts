// Which stop each rendered clip in timeline.json shows, and whose narration it plays.
import { fileIsStop, narrationOf, stopIndexOf, type StopNarration } from "../services/stopRegen";
import type { Waypoint } from "../types";
import { mainStops } from "./courses";

export interface ReviewClip {
  id: string;
  kind: "overview" | "leg" | "attraction" | "intro" | "outro" | "other";
  fileName: string;
  filePath: string;
  legNumber?: number;
  /** 1, 2, … when the walk was cut into pieces at stops passed on the way. */
  part?: number;
  from?: Waypoint;
  to?: Waypoint;
  /** The stop a redo of this video works from: a walk's departure, or an attraction's own stop. */
  wp?: Waypoint;
  wpIndex?: number;
  voiceFile?: string;
  /** The stop whose script `voiceFile` speaks: for a walk, the one walked to. */
  voiceStop?: Waypoint;
  narration?: StopNarration;
}

const nameOf = (path: string) => path.split(/[\\/]/).pop() || "clip";

export function reviewClips(tracks: { file_path: string; audio_path?: string | null }[], waypoints: Waypoint[]): ReviewClip[] {
  const clips = new Map<string, ReviewClip>();
  const pieces = new Map<string, number>();
  for (const { file_path: filePath, audio_path } of tracks) {
    const fileName = nameOf(filePath);
    const lower = fileName.toLowerCase();
    const base = { fileName, filePath };
    // The sub course numbers its stops from the start again, so nothing here may be looked up in the main list.
    if (/[\\/]sub_course[\\/]/.test(filePath)) {
      clips.set(`sub-${fileName}`, { ...base, id: `sub-${fileName}`, kind: "other" });
      continue;
    }
    const voiceFile = audio_path || undefined;
    const seg = { video: filePath, audio: voiceFile };
    const index = voiceFile ? stopIndexOf(seg) : null;
    const owner = index !== null && fileIsStop(nameOf(voiceFile!).replace(/\.[^.]+$/, ""), waypoints[index]) ? waypoints[index] : undefined;
    const voice = { voiceFile, voiceStop: owner, narration: narrationOf(seg) ?? undefined };
    const leg = fileName.match(/^02_waypoint_(\d+)_/);
    const attraction = fileName.match(/^04_attraction_(\d+)_/);
    const id = fileName;

    if (lower.includes("overview")) clips.set(id, { ...base, id: "overview", kind: "overview" });
    else if (leg) {
      const n = Number(leg[1]);
      const label = fileName.replace(/(_cont\d+|_padded|_burned|_subtitled)*\.[^.]+$/, "");
      const key = leg[1];
      pieces.set(key, (pieces.get(key) ?? 0) + 1);
      clips.set(id, {
        ...base, ...voice, id, kind: "leg", legNumber: n, part: pieces.get(key), from: waypoints[n - 1],
        to: mainStops(waypoints).find((w) => fileIsStop(label, w)) ?? waypoints[n], wp: waypoints[n - 1], wpIndex: n - 1,
      });
    } else if (attraction) {
      const n = Number(attraction[1]);
      clips.set(id, { ...base, ...voice, id, kind: "attraction", wp: waypoints[n], wpIndex: n, voiceStop: owner ?? waypoints[n], narration: "attraction" });
    } else {
      const kind = lower.includes("intro") ? "intro" : lower.includes("outro") ? "outro" : "other";
      clips.set(id, { ...base, id: kind === "intro" ? "intro" : `other-${fileName}`, kind });
    }
  }
  return [...clips.values()];
}
