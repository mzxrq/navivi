// timeline.json: saving the editor state, and reading it (or what the pipeline wrote) back.
import { convertFileSrc } from "@tauri-apps/api/core";
import { join } from "@tauri-apps/api/path";
import { exists, readTextFile } from "@tauri-apps/plugin-fs";
import { clearCardTraces, resolveCardPaths } from "../../features/editor/cards";
import { afterRender, emptyTimeline, type ExportOptions, timelineFromEditorState, timelineFromPipeline, toManifest } from "../../features/editor/model";
import type { TextStyle, TimelineData } from "../../types";
import { toAbsoluteProjectPath, toRelativeProjectPath, writeFileSafely } from "./paths";

export async function saveTimelineManifest(
  projectDir: string,
  projectName: string,
  timeline: TimelineData,
  captionStyle?: TextStyle,
  exportOptions?: ExportOptions,
): Promise<boolean> {
  try {
    const manifestPath = await join(projectDir, "timeline.json");
    // An empty timeline (editor never opened) must not wipe what the pipeline wrote.
    if (timeline.segments.length === 0 && (await exists(manifestPath))) return true;
    await writeFileSafely(manifestPath, JSON.stringify(toManifest(projectName, timeline, captionStyle, exportOptions), null, 2));
    return true;
  } catch (error) {
    console.error("Failed to save timeline.json:", error);
    return false;
  }
}

export function probeDuration(url: string, kind: "video" | "audio", fallback: number): Promise<number> {
  return new Promise((resolve) => {
    const media = document.createElement(kind);
    const done = (value: number) => {
      media.removeAttribute("src");
      media.load();
      resolve(Number.isFinite(value) && value > 0 ? value : fallback);
    };
    const timer = setTimeout(() => done(fallback), 8000);
    media.preload = "metadata";
    media.onloadedmetadata = () => {
      clearTimeout(timer);
      done(media.duration);
    };
    media.onerror = () => {
      clearTimeout(timer);
      done(fallback);
    };
    media.src = url;
  });
}

// The editor's own state if timeline.json has one, otherwise built from what the pipeline wrote,
// keeping the looks set on `previous` (the same project's timeline before the pipeline rewrote it).
export async function loadTimelineData(projectDir: string, previous?: TimelineData): Promise<TimelineData> {
  const loaded = await readTimelineData(projectDir);
  // What is in memory is newer than the copy the render kept in the file, unless only the file knows it was edited.
  const before = previous?.customized ? previous : (loaded.saved ?? previous);
  return before && loaded.fromPipeline ? afterRender(before, loaded.timeline) : loaded.timeline;
}

async function readTimelineData(projectDir: string): Promise<{ timeline: TimelineData; fromPipeline: boolean; saved?: TimelineData }> {
  const manifestPath = await join(projectDir, "timeline.json");
  if (!(await exists(manifestPath))) return { timeline: emptyTimeline(), fromPipeline: false };
  const raw = JSON.parse(await readTextFile(manifestPath));
  clearCardTraces();
  // Card pictures and traces are absolute in the file: resolved like the other paths, for a moved project or an import.
  const abs = (p: string) => toAbsoluteProjectPath(p, projectDir);
  const saved = timelineFromEditorState(raw);
  // editor_stale: a render rewrote the tracks and kept the editor state beside them.
  if (saved && !raw.editor_stale) return { timeline: await resolveCardPaths(saved, abs), fromPipeline: false };
  return { timeline: await fromTracks(projectDir, raw), fromPipeline: true, saved: saved ? await resolveCardPaths(saved, abs) : undefined };
}

/** The clips of a draft (services/draft_timeline.py), for `mergeDraft`. */
export function timelineFromDraft(projectDir: string, parts: unknown[]): Promise<TimelineData> {
  clearCardTraces();
  return fromTracks(projectDir, { video_tracks: parts });
}

async function fromTracks(projectDir: string, raw: any): Promise<TimelineData> {
  const rel = (p: string) => toRelativeProjectPath(p, projectDir);
  for (const track of raw.video_tracks ?? []) {
    if (track.file_path) track.file_path = rel(track.file_path);
    if (track.audio_path) track.audio_path = rel(track.audio_path);
    if (track.subtitle_path) track.subtitle_path = rel(track.subtitle_path);
    if (track.extra_audio_path) track.extra_audio_path = rel(track.extra_audio_path);
  }
  for (const clip of raw.ui_state?.clips ?? []) if (clip.source) clip.source = rel(clip.source);

  const durations = new Map<string, number>();
  const timeline = await timelineFromPipeline(raw, async (relPath, kind) => {
    const key = `${kind}:${relPath}`;
    if (!durations.has(key)) {
      const abs = await toAbsoluteProjectPath(relPath, projectDir);
      durations.set(key, await probeDuration(convertFileSrc(abs), kind, kind === "video" ? 5 : 0));
    }
    return durations.get(key) ?? 0;
  });
  return resolveCardPaths(timeline, (p) => toAbsoluteProjectPath(p, projectDir));
}

export async function loadTimelineManifest(projectDir: string): Promise<any | null> {
  try {
    // construct absolute path to manifest file
    const manifestPath = await join(projectDir, "timeline.json");
    // check if file exist
    const fileExists = await exists(manifestPath);
    if (!fileExists) {
      console.warn(`Manifest not found at: ${manifestPath}`);
      return null;
    }
    // read and parse json
    const fileContents = await readTextFile(manifestPath);
    const manifest = JSON.parse(fileContents);

    if (manifest.video_tracks) {
      for (const track of manifest.video_tracks) {
        if (track.file_path) {
          track.file_path = await toAbsoluteProjectPath(track.file_path, projectDir);
        }
        if (track.audio_path) {
          track.audio_path = await toAbsoluteProjectPath(track.audio_path, projectDir);
        }
        if (track.subtitle_path) {
          track.subtitle_path = await toAbsoluteProjectPath(track.subtitle_path, projectDir);
        }
      }
    }

    if (manifest.audio_track) {
      manifest.audio_track = await toAbsoluteProjectPath(manifest.audio_track, projectDir);
    }

    if (manifest.ui_state?.clips) {
      for (const clip of manifest.ui_state.clips) {
        if (clip.source) {
          clip.source = await toAbsoluteProjectPath(clip.source, projectDir);
        }
      }
    }

    if (manifest.clips) {
      for (const clip of manifest.clips) {
        if (clip.source) {
          clip.source = await toAbsoluteProjectPath(clip.source, projectDir);
        }
      }
    }

    return manifest;
  } catch (error) {
    console.error("Failed to load or parse timeline manifest:", error);
    return null;
  }
};

