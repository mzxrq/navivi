import { readDir, stat } from "@tauri-apps/plugin-fs";
import { runStage } from "./sidecar";
import { withNewVoice } from "../features/editor/audio";
import { intoVoice, isUnmoved, isVoice, parseTimedSrt, sourceOf, voiceOf, type Sentence, type Sound } from "../features/editor/model";
import type { Segment, TimedText, TimelineData } from "../features/editor/model";
import { videoStops, type Stop } from "../utils/courses";

export type RegenKind = "voice" | "subtitles" | "photo";

export interface RegenStop {
  hasArrivalVoice: boolean;
  hasAttractionVoice: boolean;
}

// The single-stop CLI modes of main.py, in the order they must run. The stop's index is its place in job_config's waypoints.
// `pieces`: voice only those kept sentences again (VoicePiecesDialog); the others keep their audio.
export function regenModes(kind: RegenKind, index: number, stop: RegenStop, pieces?: number[]): string[] {
  // The attraction narration's subtitles have no single-stop mode; subtitle-all remakes them (all subtitles are cheap).
  if (kind === "subtitles") return [stop.hasArrivalVoice ? `subtitle ${index} --force` : "subtitle-all --force"];
  if (kind === "photo") return [...(stop.hasAttractionVoice ? [`attraction-tts ${index}`] : []), `attraction ${index} --force`];
  const redo = pieces?.length ? `--retake=${pieces.join(",")}` : "--force";
  return [
    ...(stop.hasArrivalVoice ? [`tts ${index} ${redo}`] : []),
    ...(stop.hasAttractionVoice ? [`attraction-tts ${index} ${redo}`] : []),
    ...(stop.hasArrivalVoice ? [`subtitle ${index} --force`] : []),
    ...(stop.hasAttractionVoice ? ["subtitle-all"] : []),
  ];
}

// main.py prints its result indented, so the reply is the block that starts at the last unindented brace.
export function lastJson(stdout: string): { success?: boolean; error?: string; skipped?: string; video_paths?: string[]; sentences?: Record<string, Sentence[]> } {
  const start = stdout.lastIndexOf("\n{");
  try {
    return JSON.parse(start >= 0 ? stdout.slice(start + 1) : stdout.trim());
  } catch {
    return {};
  }
}

const MADE_EXT = /\.(mp4|wav|mp3|srt)$/i;

/** Names of the media files under assets/ written since `since` (ms), for the "ready" toast; music and your own files are skipped. */
export async function filesMadeSince(dir: string, since: number): Promise<string[]> {
  const out: string[] = [];
  const walk = async (path: string) => {
    for (const e of await readDir(path).catch(() => [])) {
      if (e.isDirectory) {
        if (e.name !== "music" && e.name !== "user") await walk(`${path}/${e.name}`);
      } else if (MADE_EXT.test(e.name) && ((await stat(`${path}/${e.name}`).catch(() => null))?.mtime?.getTime() ?? 0) >= since - 1000) out.push(e.name);
    }
  };
  await Promise.all(["audio", "subtitles", "video"].map((d) => walk(`${dir}/assets/${d}`)));
  return out.sort();
}

/** " New file: a.wav" / " New files: a.wav, b.srt, +2 more" (empty when nothing was written). */
export const madeNote = (names: string[]) => (names.length ? ` ${names.length === 1 ? "New file" : "New files"}: ${names.slice(0, 4).join(", ")}${names.length > 4 ? `, +${names.length - 4} more` : ""}` : "");

// One sidecar call at a time (a new call kills the running one), so the modes run in sequence.
// A mode that has nothing to make for this stop answers success with `skipped`; the first such reason is returned.
export async function runRegen(configPath: string, modes: string[], onStep?: (done: number, total: number) => void): Promise<{ skipped?: string; videos?: string[]; sentences?: Record<string, Sentence[]> }> {
  let skipped: string | undefined;
  let videos: string[] | undefined;
  let sentences: Record<string, Sentence[]> | undefined;
  for (let i = 0; i < modes.length; i++) {
    onStep?.(i, modes.length);
    const reply = lastJson(await runStage(configPath, modes[i]));
    if (reply.success === false) throw new Error(reply.error ?? "The media pipeline reported an error");
    if (reply.skipped && !skipped) skipped = String(reply.skipped);
    videos = reply.video_paths ?? videos;
    if (reply.sentences) sentences = { ...sentences, ...reply.sentences };
  }
  return { skipped, videos, sentences };
}

type ClipFile = Pick<Segment, "video" | "replacedFrom">;
type ClipFiles = ClipFile & { audio?: string };

/** A clip with the file of the narration linked to it. */
export type { ClipFiles };
export const clipFiles = (timeline: TimelineData, seg: Segment): Segment & ClipFiles => ({ ...seg, audio: voiceOf(timeline, seg.id)?.path });

/** What a narration would be the voice of, for the questions below. */
export const voiceFiles = (path: string): ClipFiles => ({
  video: /^00_intro_narration/.test(base(path)) ? "00_intro.mp4" : /^00_overview_narration/.test(base(path)) ? "01_overview.mp4" : "",
  audio: path,
});

const base = (path?: string) => (path ?? "").replace(/\\/g, "/").split("/").pop() ?? "";
const pad = (n: number) => String(n).padStart(2, "0");

// The files the pipeline names after a stop: the arrival narration is 02_waypoint_<index+1>_*, the attraction clip and its narration 04_attraction_<index>_*.
export const arrivalAudioPrefix = (index: number) => `02_waypoint_${pad(index + 1)}_`;
export const attractionPrefix = (index: number) => `04_attraction_${pad(index)}_`;

/** The stop a timeline clip belongs to, from those names (its photo clip or narration); null for other clips. */
export function stopIndexOf(seg: ClipFiles): number | null {
  const attraction = /^04_attraction_(\d+)_/.exec(base(sourceOf(seg))) ?? /^04_attraction_(\d+)_/.exec(base(seg.audio));
  if (attraction) return Number(attraction[1]);
  const arrival = /^02_waypoint_(\d+)_/.exec(base(seg.audio));
  return arrival ? Number(arrival[1]) - 1 : null;
}

/** The intro, overview or outro clip: not a stop, made again through its own modes. */
export type RouteClip = "intro" | "overview" | "outro";

export function routeClipOf(seg: ClipFile): RouteClip | null {
  const name = base(sourceOf(seg));
  return name === "00_intro.mp4" ? "intro" : name.startsWith("01_overview") ? "overview" : name === "99_outro.mp4" ? "outro" : null;
}

/** What a timeline clip is made from: a stop's index, the intro or the overview; null for other clips. */
export const regenTargetOf = (seg: ClipFiles) => stopIndexOf(seg) ?? routeClipOf(seg);

// The overview narration is one script for both clips (the opening plays on the intro), so "voice" redoes both files.
// No --force on the voice: only the edited sentences are voiced again, so the other clip stays as it is.
// --retake: the clicked clip's words are unchanged, so it gets a new take instead of the same one back;
// `pieces`: only those of its sentences (VoicePiecesDialog).
export function routeClipModes(clip: RouteClip, kind: "voice" | "video", pieces?: number[]): string[] {
  if (kind === "voice") return [`overview-tts --retake=${clip}${pieces?.length ? `:${pieces.join(",")}` : ""}`, "subtitle-all"];
  return [clip === "overview" ? "overview --force" : clip];
}

const OVERVIEW_VOICES = ["00_intro_narration", "00_overview_narration"];

/** refreshStopMedia for the intro or overview clip. */
export function refreshRouteClip(timeline: TimelineData, clip: RouteClip, kind: "voice" | "video", io: RefreshIo) {
  return refreshMedia(timeline, kind === "voice" ? "voice" : "photo", {
    audio: (name) => OVERVIEW_VOICES.some((v) => name.startsWith(v)),
    video: (name) => routeClipOf({ video: name }) === clip,
  }, io);
}

/** The NN of a walking clip (02_waypoint_NN_*.mp4, its pieces included); null for other clips. */
export function legOf(seg: ClipFile): number | null {
  const m = /^02_waypoint_(\d+)_/.exec(base(sourceOf(seg)));
  return m ? Number(m[1]) : null;
}

// The other legs are only worked out (street views, the walk going on), so this one matches a full render.
export const legModes = (leg: number) => [`leg ${leg} --force`];
/** Only its live plan: the video stays. */
export const livePlanModes = (leg: number) => [`leg ${leg} --live`];

const pieceNo = (file: string) => Number(/_cont(\d+)/.exec(file)?.[1] ?? 1);
/** After `leg NN`: its clips under their new names (an older project's last walk was called 到着_…, a piece may be _padded now). */
export function withLegFiles(timeline: TimelineData, leg: number, files: string[]): TimelineData {
  let changed = false;
  const segments = timeline.segments.map((seg) => {
    const old = base(sourceOf(seg));
    const made = legOf(seg) === leg ? files.map(base).find((f) => pieceNo(f) === pieceNo(old)) : undefined;
    if (!made || made === old) return seg;
    changed = true;
    const path = sourceOf(seg).slice(0, -old.length) + made;
    return seg.replacedFrom ? { ...seg, replacedFrom: path } : { ...seg, video: path };
  });
  return changed ? { ...timeline, segments } : timeline;
}

/** After `leg NN`: its clips get their new length and voice start (from <clip>.timing.json); their cues move with the voice. */
export function refreshLeg(timeline: TimelineData, leg: number, io: RefreshIo) {
  return refreshMedia(timeline, "photo", { audio: () => false, video: (name) => name.startsWith(`02_waypoint_${pad(leg)}_`), timing: true }, io);
}

/** Whether a timeline clip is being remade by this queue job: a walking clip job only its leg, a photo clip job only the attraction clip. */
export function isBusyClip(seg: ClipFiles, job: { index: number | RouteClip; kind: string; leg?: number }): boolean {
  if (job.leg !== undefined) return legOf(seg) === job.leg;
  if (job.kind === "photo" && legOf(seg) !== null) return false;
  return regenTargetOf(seg) === job.index;
}

const letters = (s: string) => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
/** Whether a narration file (02_waypoint_NN_<label> / 04_attraction_NN_<label>, label = the stop's name) was made for
 *  this stop: after a stop is added or removed, an old timeline's file numbers point at its neighbour. */
export const fileIsStop = (file: string, wp: { name?: string } | undefined) =>
  !!wp?.name && letters(file.replace(/^0[24]_(?:waypoint|attraction)_\d+_?/, "").replace(/(_cont\d+)?(_padded)?$/, "")) === letters(wp.name);

/** Whether a walking clip's number still means the same stops. Its file is named after the stop the walk ends at, past any stop-bys. */
export function legIsCurrent(seg: ClipFile, waypoints: Stop[]): boolean {
  const leg = legOf(seg);
  if (leg === null || /[\\/]sub_course[\\/]/.test(sourceOf(seg))) return false;
  const file = base(sourceOf(seg)).replace(/\.[^.]+$/, "");
  const names = [file, file.replace(/^(02_waypoint_\d+_)(?:到着|Arrival)_+/, "$1")]; // how older versions named the last walk
  const ahead = videoStops(waypoints).slice(leg);
  const end = ahead.findIndex((w) => !w.isStopBy);
  return ahead.slice(0, end < 0 ? undefined : end + 1).some((w) => names.some((name) => fileIsStop(name, w)));
}

/** The walk a clip plays, while it is current; null for other footage. */
export const walkLegOf = (seg: Segment, waypoints: Stop[]): number | null =>
  !seg.own && !seg.replacedFrom && legIsCurrent(seg, waypoints) ? legOf(seg) : null;

export type StopNarration = "arrival" | "attraction";

/** Which of its stop's narrations a timeline clip plays: the walk's arrival one or the place clip's attraction one. */
export function narrationOf(seg: ClipFiles): StopNarration | null {
  if (base(seg.audio).startsWith("02_waypoint_")) return "arrival";
  return /^04_attraction_/.test(base(sourceOf(seg))) || /^04_attraction_/.test(base(seg.audio)) ? "attraction" : null;
}

/** The stop limited to one narration, so "Make again" from a clip redoes only what that clip plays. */
export function onlyNarration<T extends RegenStop>(stop: T, which: StopNarration | null): T {
  if (!which) return stop;
  return { ...stop, hasArrivalVoice: which === "arrival" && stop.hasArrivalVoice, hasAttractionVoice: which === "attraction" && stop.hasAttractionVoice };
}

export interface RefreshIo {
  probe: (relPath: string, kind: "video" | "audio") => Promise<number>;
  readText: (relPath: string) => Promise<string>;
  sentences?: Record<string, Sentence[]>; // of the voices just made, by file name
}

// The timeline keeps what it read from timeline.json, so after a stop's files were remade the clips that play them are read again:
// narration length, the subtitle cues made from the new .srt, and the photo clip's length. Edits elsewhere stay. Null = nothing to change.
export function refreshStopMedia(timeline: TimelineData, index: number, kind: RegenKind, io: RefreshIo): Promise<TimelineData | null> {
  const voicePrefixes = [arrivalAudioPrefix(index), attractionPrefix(index)];
  return refreshMedia(timeline, kind, {
    audio: (name) => voicePrefixes.some((p) => name.startsWith(p)),
    video: (name) => name.startsWith(attractionPrefix(index)),
  }, io);
}

async function refreshMedia(
  timeline: TimelineData, kind: RegenKind,
  match: { audio: (name: string) => boolean; video: (name: string) => boolean; timing?: boolean }, io: RefreshIo,
): Promise<TimelineData | null> {
  let out = timeline;

  const voices = kind === "photo" ? [] : (timeline.sounds ?? []).filter((s) => isVoice(s) && match.audio(base(s.path)));
  for (const path of new Set(voices.map((s) => s.path))) {
    const parts = voices.filter((s) => s.path === path);
    const duration = kind === "voice" ? await io.probe(path, "audio") : 0;
    let lines: TimedText[] | undefined;
    const { subtitleFile } = parts[0];
    try {
      if (subtitleFile) lines = parseTimedSrt(await io.readText(subtitleFile));
    } catch {
      // a narration without a readable subtitle file keeps the cues it has
    }
    const sentences = kind === "voice" ? io.sentences?.[base(path)] : parts[0].sentences;
    if (lines || (duration > 0 && Math.abs(duration - parts[0].duration) > 0.01)) out = withNewVoice(out, parts.map((s) => s.id), { path, duration, sentences }, lines);
  }

  for (const seg of timeline.segments) {
    let next = seg;
    if (kind === "photo" && match.video(base(seg.video))) {
      const length = await io.probe(seg.video, "video");
      if (length > 0 && Math.abs(length - seg.videoDuration) > 0.01) {
        const untrimmed = seg.trimOut >= seg.videoDuration - 0.01;
        next = { ...next, videoDuration: length, trimOut: untrimmed ? length : Math.min(seg.trimOut, length) };
      }
      const voice = voiceOf(timeline, seg.id);
      if (match.timing && voice && isUnmoved(voice, seg)) {
        try {
          const sidecar = seg.video.replace(/(_subtitled|_padded)*\.[^./\\]+$/, ".timing.json");
          const offset = Math.max(0, Number(JSON.parse(await io.readText(sidecar)).audio_offset_seconds) || 0);
          const at = offset + intoVoice(voice);
          const unmoved = (s: Sound) => isVoice(s) && s.link?.clip === seg.id && isUnmoved(s, seg);
          if (Math.abs(at - voice.link!.at) > 0.01) out = { ...out, sounds: out.sounds!.map((s) => (unmoved(s) ? { ...s, link: { clip: seg.id, at: offset + intoVoice(s) } } : s)) };
        } catch {
          // no readable timing.json: the voice start stays
        }
      }
    }
    if (next !== seg) out = { ...out, segments: out.segments.map((s) => (s.id === seg.id ? next : s)) };
  }
  return out === timeline ? null : out;
}

// outrocard's end card: its doors and the logo's hold (tuning.OUTRO_LOGO_FADE_SECONDS + OUTRO_LOGO_HOLD_SECONDS).
const OUTRO_END_CARD_SECONDS = 3.8;

/** A scrapbook outro's title after its clip was made again: it is drawn into the clip now (under the logo doors),
 *  so the text track only keeps it for editing, up to where the end card starts. Null when nothing changes. */
export function withOutroBurnedIn(timeline: TimelineData): TimelineData | null {
  let changed = false;
  const texts = timeline.texts.map((x) => {
    const seg = x.kind === "outro" ? timeline.segments.find((s) => s.id === x.segmentId) : undefined;
    if (!seg || seg.replacedFrom) return x;
    const end = Math.max(x.start + 0.5, seg.videoDuration - OUTRO_END_CARD_SECONDS);
    if (x.burned_in && x.wipe_out === undefined && Math.abs(x.end - end) < 0.01) return x;
    changed = true;
    const { wipe_out: _w, ...rest } = x;
    return { ...rest, burned_in: true, end };
  });
  return changed ? { ...timeline, texts } : null;
}

/** A themed outro draws its own title (Python leaves <clip>.themed.json beside it), so the old title leaves the
 *  text track. Null when nothing changes. */
export async function withoutThemedOutroTitle(timeline: TimelineData, readText: (rel: string) => Promise<string>): Promise<TimelineData | null> {
  const seg = timeline.segments.find((s) => routeClipOf(s) === "outro");
  if (!seg?.video) return null;
  try {
    await readText(seg.video.replace(/\.mp4$/i, ".themed.json"));
  } catch {
    return null; // today's outro
  }
  const texts = timeline.texts.filter((x) => !(x.kind === "outro" && x.segmentId === seg.id));
  return texts.length === timeline.texts.length ? null : { ...timeline, texts };
}
