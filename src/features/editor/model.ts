import type { ProjectSettings, TextStyle } from "../../types";

export type SegmentKind = "intro" | "overview" | "route" | "attraction" | "outro" | "custom";

export interface Segment {
  id: string;
  label: string;
  kind: SegmentKind;
  // The scene (add-on id) that made the clip, from timeline.json; absent in older timelines (kind then comes from the name).
  scene?: string;
  video: string;
  videoDuration: number;
  trimIn: number;
  trimOut: number;
  audio?: string;
  audioDuration?: number;
  audioOffset: number;
  // Set when the narration is unlinked: it plays at this timeline time, whatever the clips do.
  audioStart?: number;
  // The clip's length when its narration was unlinked, so unlinking doesn't shorten it.
  heldLength?: number;
  subtitleFile?: string;
  extraAudio?: string;
  extraVolume?: number;
  volume: number;
  muted: boolean;
  fadeIntoNext: number;
}

export interface SubtitleCue {
  id: string;
  segmentId: string;
  start: number;
  end: number;
  text: string;
  // Set when the user unlinked it from its clip's narration.
  unlinked?: boolean;
  // Overrides on top of the project's caption_style; absent = the shared style.
  style?: TextStyle;
}

// A title + subtitle pair on the text track (e.g. the intro's), each line styled on its own.
export type LineAnimation = "pop" | "rise" | "fade" | "none";

export interface TextLine {
  text: string;
  style?: TextStyle;
  // How the line comes in and goes out, and how many seconds after the item
  // starts it appears (it leaves as long before the end). Absent = the intro's.
  animation?: LineAnimation;
  delay?: number;
  // Space above this line, px on a 1080p frame (may be negative): added to the automatic stacking. Absent = 0.
  margin_top?: number;
}

// A full-width band behind a text item, at the edge it sits on (top for "top", bottom for "bottom", else centred).
export interface TextBox {
  color: string; // "#RRGGBB"
  opacity: number; // 0..1
  height: number; // px on a 1080p frame
  fade?: number; // px of soft edge under a top box (above a bottom one); absent = 56
  fade_in?: number; // seconds the band takes to appear (the outro's dissolve); absent = at once
  base?: number; // the outro: the height its video was drawn with. The export moves the content down (or up) by height - base
}

export const DEFAULT_TEXT_BOX: TextBox = { color: "#131C2E", opacity: 0.85, height: 190, fade: 56 };

// A themed card drawn for a text item (hudtheme/clip_card.py): shown instead of the words while they are still its
// words. x / y / width / height: px of a 1080-high frame; path: relative to the project.
export interface TextPicture {
  path: string;
  x: number;
  y: number;
  width: number;
  height: number;
  text: string;
}

export const cardOf = (x: { picture?: TextPicture; title: TextLine }): TextPicture | undefined =>
  x.picture && x.picture.text === x.title.text ? x.picture : undefined;

export interface TextClip {
  id: string;
  segmentId: string;
  start: number;
  end: number;
  title: TextLine;
  subtitle: TextLine;
  kicker?: TextLine; // small line above the title (the intro's location)
  // Where the block sits; absent = centred.
  position?: "top" | "middle" | "bottom";
  margin_v?: number; // px from that edge (1080p frame)
  align?: "left" | "center" | "right"; // absent = centred
  box?: TextBox; // the band behind the text; absent = none
  margin_h?: number; // px from the left/right edge
  animation?: TextAnimation; // absent = "pop"
  wipe_out?: number; // seconds at its end in which the block (box + lines) wipes away top -> bottom
  burned_in?: boolean; // already drawn into its clip (scrapbook outro title, under the logo doors): not drawn again
  // What made it: the intro's or outro's title, an attraction's place name, or added by hand.
  kind?: "intro" | "outro" | "place" | "credit";
  picture?: TextPicture;
}

export type TextAnimation = "pop" | "fade" | "none";

// The look a text item can share with others of its kind ("Apply to all").
export const TEXT_LOOK_KEYS = ["position", "margin_v", "align", "margin_h", "animation"] as const;

export interface MusicBed {
  path: string;
  label: string;
  duration?: number;
  volume: number;
  duck?: boolean; // dips under the narration on export
  credit?: string;
}

export interface TimelineData {
  segments: Segment[];
  subtitles: SubtitleCue[];
  texts: TextClip[];
  music: MusicBed | null;
  // Clips were reordered by hand: a rebuild keeps this order instead of the pipeline's.
  manualOrder?: boolean;
}

export const EDITOR_VERSION = 1;
export const MIN_SEGMENT = 0.5;
export const MIN_CUE = 0.3;
export const DEFAULT_EXTRA_VOLUME = 0.5;

export const emptyTimeline = (): TimelineData => ({
  segments: [],
  subtitles: [],
  texts: [],
  music: null,
});

export const newId = () => crypto.randomUUID();

export const trimmedLength = (s: Segment) => Math.max(MIN_SEGMENT, s.trimOut - s.trimIn);

export const isUnlinked = (s: Segment) => !!s.audio && s.audioStart !== undefined;

// Same as Python's tuning.AUDIO_END_HOLD_SECONDS: without it the next clip's voice starts as this one ends.
const AUDIO_END_HOLD = 0.5;

export const segmentLength = (s: Segment) =>
  Math.max(
    trimmedLength(s),
    s.audio && !isUnlinked(s) ? s.audioOffset + (s.audioDuration ?? 0) + AUDIO_END_HOLD : 0,
    s.heldLength ?? 0,
  );

export interface PlacedSegment {
  seg: Segment;
  start: number;
  length: number;
}

export function layout(timeline: TimelineData): { placed: PlacedSegment[]; total: number } {
  let t = 0;
  const placed = timeline.segments.map((seg) => {
    const length = segmentLength(seg);
    const row = { seg, start: t, length };
    t += length;
    return row;
  });
  return { placed, total: t };
}

/** Seconds segment i dissolves in from i-1, as the export's _crossfade_pair applies it:
 * capped at half of segment i, skipped under 0.1s, and a segment joined to the one before
 * by a fade never fades into the next. */
export function fadeIns(placed: PlacedSegment[]): number[] {
  const fades = placed.map(() => 0);
  for (let i = 1; i < placed.length; i++) {
    if (fades[i - 1] > 0) continue;
    const d = Math.min(placed[i - 1].seg.fadeIntoNext, placed[i].length / 2);
    if (d >= 0.1) fades[i] = d;
  }
  return fades;
}

/** Where a clip's narration plays on the timeline. */
export const narrationStart = (p: PlacedSegment) => (isUnlinked(p.seg) ? p.seg.audioStart! : p.start + p.seg.audioOffset);

/** Frees a clip's narration where it is now; the clip keeps its length. */
export function unlinkAudio(timeline: TimelineData, id: string): TimelineData {
  const p = layout(timeline).placed.find((x) => x.seg.id === id);
  if (!p?.seg.audio || isUnlinked(p.seg)) return timeline;
  const patch = { audioStart: narrationStart(p), heldLength: p.length };
  return { ...timeline, segments: timeline.segments.map((s) => (s.id === id ? { ...s, ...patch } : s)) };
}

/** Ties a free narration back to its clip, at the same offset into the clip (never before it). */
export function linkAudio(timeline: TimelineData, id: string): TimelineData {
  const p = layout(timeline).placed.find((x) => x.seg.id === id);
  if (!p || !isUnlinked(p.seg)) return timeline;
  const { audioStart, heldLength: _held, ...rest } = p.seg;
  const linked = { ...rest, audioOffset: Math.max(0, +(audioStart! - p.start).toFixed(2)) };
  return { ...timeline, segments: timeline.segments.map((s) => (s.id === id ? linked : s)) };
}

/** Puts a clip's narration at a timeline time. It stays linked while it fits in its clip; past that it unlinks
 * instead of stretching the clip or stopping at the clip's start. */
export function moveVoice(timeline: TimelineData, id: string, start: number): TimelineData {
  const p = layout(timeline).placed.find((x) => x.seg.id === id);
  if (!p?.seg.audio) return timeline;
  const at = +Math.max(0, start).toFixed(2);
  const offset = +(at - p.start).toFixed(2);
  const room = Math.max(p.seg.audioOffset, p.length - (p.seg.audioDuration ?? 0) - AUDIO_END_HOLD);
  const patch =
    !isUnlinked(p.seg) && offset >= 0 && offset <= room + 0.001
      ? { audioOffset: offset }
      : { audioStart: at, heldLength: p.seg.heldLength ?? p.length };
  return { ...timeline, segments: timeline.segments.map((s) => (s.id === id ? { ...s, ...patch } : s)) };
}

/** Unlinks subtitles from their voice (they stay with the clip under them), or links them to the voice playing under them. */
export function setCuesLinked(timeline: TimelineData, ids: string[], linked: boolean): TimelineData {
  const { placed } = layout(timeline);
  const shown = new Map(placedCues(timeline, placed).map((c) => [c.id, c]));
  const subtitles = timeline.subtitles.map((c) => {
    const at = shown.get(c.id);
    if (!ids.includes(c.id) || !at) return c;
    if (!linked) return { ...anchorCue(timeline, c, at.globalStart, at.globalEnd), unlinked: true };
    const mid = (at.globalStart + at.globalEnd) / 2;
    const voiced = placed.filter((p) => p.seg.audio);
    const p =
      voiced.find((x) => mid >= narrationStart(x) && mid < narrationStart(x) + (x.seg.audioDuration ?? 0)) ??
      voiced.find((x) => x.seg.id === c.segmentId);
    if (!p) return c;
    const { unlinked: _unlinked, ...rest } = c;
    return { ...rest, segmentId: p.seg.id, start: at.globalStart - p.start, end: at.globalEnd - p.start };
  });
  return { ...timeline, subtitles };
}

export interface PlacedCue extends SubtitleCue {
  globalStart: number;
  globalEnd: number;
}

export interface PlacedText extends TextClip {
  globalStart: number;
  globalEnd: number;
}

export function placedTexts(timeline: TimelineData, placed: PlacedSegment[]): PlacedText[] {
  const bySegment = new Map(placed.map((p) => [p.seg.id, p]));
  return (timeline.texts ?? [])
    .map((x) => {
      const p = bySegment.get(x.segmentId);
      if (!p) return null;
      return { ...x, globalStart: p.start + x.start, globalEnd: p.start + Math.min(x.end, p.length) };
    })
    .filter((x): x is PlacedText => !!x)
    .sort((a, b) => a.globalStart - b.globalStart);
}

export function placedCues(timeline: TimelineData, placed: PlacedSegment[]): PlacedCue[] {
  const bySegment = new Map(placed.map((p) => [p.seg.id, p]));
  const last = placed[placed.length - 1];
  const total = last ? last.start + last.length : 0;
  return timeline.subtitles
    .map((c) => {
      const p = bySegment.get(c.segmentId);
      if (!p) return null;
      // A subtitle of a voice goes where its voice goes, outside its clip too.
      if (p.seg.audio && !c.unlinked) return { ...c, globalStart: Math.max(0, p.start + c.start), globalEnd: Math.min(total, p.start + c.end) };
      return { ...c, globalStart: p.start + c.start, globalEnd: p.start + Math.min(c.end, p.length) };
    })
    .filter((c): c is PlacedCue => !!c && c.globalEnd > c.globalStart)
    .sort((a, b) => a.globalStart - b.globalStart);
}

/** `next` with each clip's subtitles shifted by as much as its narration moved against the clip.
 * A subtitle that `next` already changed is left alone, so applying it twice is safe. */
export function followVoice(prev: TimelineData, next: TimelineData): TimelineData {
  const offsets = (t: TimelineData) =>
    new Map(layout(t).placed.filter((p) => p.seg.audio).map((p) => [p.seg.id, narrationStart(p) - p.start]));
  const before = offsets(prev);
  const after = offsets(next);
  const untouched = new Set(prev.subtitles);
  let changed = false;
  const subtitles = next.subtitles.map((c) => {
    const shift = untouched.has(c) && !c.unlinked ? (after.get(c.segmentId) ?? NaN) - (before.get(c.segmentId) ?? NaN) : NaN;
    if (!(Math.abs(shift) > 0.001)) return c;
    changed = true;
    return { ...c, start: +(c.start + shift).toFixed(2), end: +(c.end + shift).toFixed(2) };
  });
  return changed ? { ...next, subtitles } : next;
}

export function segmentAt(placed: PlacedSegment[], t: number): PlacedSegment | null {
  if (!placed.length) return null;
  for (const p of placed) if (t < p.start + p.length) return p;
  return placed[placed.length - 1];
}

/** Cuts the clip under `time` in two; null when there is no room for a cut there. */
export function splitAt(timeline: TimelineData, time: number): { timeline: TimelineData; id: string } | null {
  const p = segmentAt(layout(timeline).placed, time);
  if (!p) return null;
  const local = +(time - p.start).toFixed(2);
  if (local < MIN_SEGMENT || trimmedLength(p.seg) - local < MIN_SEGMENT) return null;
  const cut = p.seg.trimIn + local;
  const id = newId();
  // The voice is unlinked first: linked, it would stretch the first piece to its own length.
  const first: Segment = {
    ...p.seg,
    ...(p.seg.audio ? { audioStart: narrationStart(p) } : {}),
    heldLength: undefined,
    trimOut: cut,
    fadeIntoNext: 0,
  };
  const second: Segment = {
    ...p.seg,
    id,
    trimIn: cut,
    audio: undefined,
    audioDuration: undefined,
    audioStart: undefined,
    audioOffset: 0,
    subtitleFile: undefined,
    heldLength: p.length > trimmedLength(p.seg) + 0.01 ? p.length - local : undefined,
  };
  const move = <T extends { segmentId: string; start: number; end: number }>(x: T): T =>
    x.segmentId === p.seg.id && (x.start + x.end) / 2 >= local ? { ...x, segmentId: id, start: x.start - local, end: x.end - local } : x;
  return {
    id,
    timeline: {
      ...timeline,
      segments: timeline.segments.flatMap((s) => (s.id === p.seg.id ? [first, second] : [s])),
      // Subtitles of a voice stay with it, on the first piece.
      subtitles: timeline.subtitles.map((c) => (p.seg.audio && !c.unlinked ? c : move(c))),
      texts: (timeline.texts ?? []).map(move),
    },
  };
}

/** `dt` adjusted so the dragged edge nearest to a snap point lands on it, if one is within `tolerance`. */
export function snapDelta(edges: number[], dt: number, points: number[], tolerance: number): number {
  let best = dt;
  let dist = tolerance;
  for (const edge of edges)
    for (const point of points) {
      const d = Math.abs(edge + dt - point);
      if (d <= dist) {
        dist = d;
        best = point - edge;
      }
    }
  return best;
}

const SCENE_KINDS: Record<string, SegmentKind> = { "navivi.intro": "intro", "navivi.overview": "overview", "navivi.outro": "outro" };

// The legs / finale / sub-course scenes hold several kinds (route, attraction), so those still go by the name.
export function kindFromScene(scene: string | undefined, name: string): SegmentKind {
  return (scene && SCENE_KINDS[scene]) || kindFromName(name);
}

export function kindFromName(name: string): SegmentKind {
  const n = name.toLowerCase();
  if (n.includes("intro")) return "intro";
  if (n.includes("outro")) return "outro";
  if (n.includes("overview")) return "overview";
  if (n.includes("attraction")) return "attraction";
  if (n.includes("waypoint")) return "route";
  return "custom";
}

const baseName = (p: string) => p.split(/[\\/]/).pop() ?? p;
const stem = (p: string) => baseName(p).replace(/\.[^.]+$/, "");

export function autoOrderKey(seg: Segment): [number, number] {
  const name = baseName(seg.video).replace(/^\d+_/, "");
  // The sub course's clips (in .navivi/sub_course/) come after the whole main course, in their own order.
  const n = Number(/_(\d+)(?:_|\.)/.exec(name)?.[1] ?? 0) + (/[\\/]sub_course[\\/]/.test(seg.video ?? "") ? 1e4 : 0);
  switch (seg.kind) {
    case "intro":
      return [-2, 0];
    case "overview":
      return [-1, 0];
    case "attraction":
      return [n, 0];
    case "route":
      return [n - 1, 1];
    case "outro":
      return [1e6, 0];
    default:
      return [1e5, 0];
  }
}

// Intro, overview, then each stop's attraction followed by the leg to the next stop, outro last.
export function autoArrange(timeline: TimelineData): TimelineData {
  const sorted = timeline.segments
    .map((s, i) => ({ s, i, k: autoOrderKey(s) }))
    .sort((a, b) => a.k[0] - b.k[0] || a.k[1] - b.k[1] || a.i - b.i)
    .map(({ s }) => ({ ...s, fadeIntoNext: 0 })); // a leg ends on its stop clip's first frame: no dissolve
  return { ...timeline, segments: sorted };
}

// ── SRT ──────────────────────────────────────────────────────────────────────

const TIME = /(\d+):(\d{2}):(\d{2})[,.](\d{1,3})/;

const toSeconds = (m: RegExpExecArray) =>
  Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3]) + Number(m[4].padEnd(3, "0")) / 1000;

export interface TimedText {
  start: number;
  end: number;
  text: string;
}

export function parseTimedSrt(raw: string): TimedText[] {
  const blocks = raw.replace(/^﻿/, "").replace(/\r/g, "").split(/\n{2,}/);
  const out: TimedText[] = [];
  for (const block of blocks) {
    const lines = block.split("\n").filter((l) => l.trim());
    const at = lines.findIndex((l) => l.includes("-->"));
    if (at < 0) continue;
    const [a, b] = lines[at].split("-->");
    const s = TIME.exec(a);
    const e = TIME.exec(b);
    const text = lines.slice(at + 1).join("\n").trim();
    if (s && e && text) out.push({ start: toSeconds(s), end: toSeconds(e), text });
  }
  return out;
}

// An SRT without timestamps (or any plain text): one block per entry/paragraph, else per line.
export function parsePlainBlocks(raw: string): string[] {
  const text = raw.replace(/^﻿/, "").replace(/\r/g, "").trim();
  if (!text) return [];
  const paragraphs = text
    .split(/\n{2,}/)
    .map((p) => p.split("\n").filter((l) => !/^\d+$/.test(l.trim())).join(" ").trim())
    .filter(Boolean);
  if (paragraphs.length > 1) return paragraphs;
  return text.split("\n").map((l) => l.trim()).filter((l) => l && !/^\d+$/.test(l));
}

export function formatSrtTime(seconds: number): string {
  const ms = Math.round(Math.max(0, seconds) * 1000);
  const h = Math.floor(ms / 3600000);
  const m = Math.floor((ms % 3600000) / 60000);
  const s = Math.floor((ms % 60000) / 1000);
  const pad = (n: number, w = 2) => String(n).padStart(w, "0");
  return `${pad(h)}:${pad(m)}:${pad(s)},${pad(ms % 1000, 3)}`;
}

export function cuesToSrt(cues: TimedText[]): string {
  return [...cues]
    .sort((a, b) => a.start - b.start)
    .map((c, i) => `${i + 1}\n${formatSrtTime(c.start)} --> ${formatSrtTime(c.end)}\n${c.text.trim()}\n`)
    .join("\n");
}

// ── Placing subtitles ────────────────────────────────────────────────────────

function clampToSegment(p: PlacedSegment, globalStart: number, globalEnd: number): { start: number; end: number } {
  const start = Math.min(Math.max(0, globalStart - p.start), Math.max(0, p.length - MIN_CUE));
  const end = Math.min(p.length, Math.max(start + MIN_CUE, globalEnd - p.start));
  return { start, end };
}

// Places a cue (or text clip) at global times; it belongs to the clip under its middle unless `keepSegment` pins it.
export function anchorCue<T extends { segmentId: string; start: number; end: number }>(
  timeline: TimelineData,
  cue: T,
  globalStart: number,
  globalEnd: number,
  keepSegment = false,
): T {
  const { placed } = layout(timeline);
  const p = (keepSegment ? placed.find((x) => x.seg.id === cue.segmentId) : null) ?? segmentAt(placed, (globalStart + globalEnd) / 2);
  if (!p) return cue;
  if (keepSegment) return { ...cue, segmentId: p.seg.id, ...clampToSegment(p, globalStart, globalEnd) };
  // A move keeps its length: at a cut it shifts into the clip instead of being cut short.
  const length = Math.min(globalEnd - globalStart, p.length);
  const start = Math.min(Math.max(0, globalStart - p.start), p.length - length);
  return { ...cue, segmentId: p.seg.id, start, end: start + length };
}

/** anchorCue for a subtitle: one that belongs to a narrated clip stays with that voice, wherever it is put. */
export function anchorSubtitle(timeline: TimelineData, cue: SubtitleCue, globalStart: number, globalEnd: number, resize = false): SubtitleCue {
  const own = layout(timeline).placed.find((x) => x.seg.id === cue.segmentId);
  if (own?.seg.audio && !cue.unlinked) return { ...cue, start: globalStart - own.start, end: globalEnd - own.start };
  return anchorCue(timeline, cue, globalStart, globalEnd, resize);
}

export function cuesFromTimed(timeline: TimelineData, timed: TimedText[]): SubtitleCue[] {
  const { placed } = layout(timeline);
  const out: SubtitleCue[] = [];
  for (const t of timed) {
    const p = segmentAt(placed, (t.start + t.end) / 2);
    if (!p) continue;
    out.push({ id: newId(), segmentId: p.seg.id, text: t.text, ...clampToSegment(p, t.start, t.end) });
  }
  return out;
}

// Spreads text blocks over the time the narration is speaking (else over the whole video), by length of text.
export function autoTimeBlocks(timeline: TimelineData, blocks: string[]): SubtitleCue[] {
  const { placed, total } = layout(timeline);
  if (!blocks.length || !placed.length || total <= 0) return [];

  const speaking = placed.filter((p) => p.seg.audio && !p.seg.muted);
  const spans = (speaking.length ? speaking : placed).map((p) => {
    const from = speaking.length ? narrationStart(p) : p.start;
    const to = speaking.length ? from + (p.seg.audioDuration ?? p.length) : p.start + p.length;
    return { p, from, to };
  });
  const spanTotal = spans.reduce((a, s) => a + (s.to - s.from), 0);
  const weights = blocks.map((b) => Math.max(1, b.replace(/\s/g, "").length));
  const weightTotal = weights.reduce((a, b) => a + b, 0);

  const out: SubtitleCue[] = [];
  let acc = 0;
  blocks.forEach((text, i) => {
    const v0 = (acc / weightTotal) * spanTotal;
    acc += weights[i];
    const v1 = (acc / weightTotal) * spanTotal;
    const mid = (v0 + v1) / 2;
    let offset = 0;
    for (let k = 0; k < spans.length; k++) {
      const span = spans[k];
      const len = span.to - span.from;
      if (mid <= offset + len || k === spans.length - 1) {
        const g0 = span.from + Math.max(0, v0 - offset);
        const g1 = span.from + Math.min(len, v1 - offset);
        out.push({
          id: newId(),
          segmentId: span.p.seg.id,
          text,
          ...clampToSegment(span.p, g0, Math.max(g1, g0 + MIN_CUE)),
        });
        break;
      }
      offset += len;
    }
  });
  return out;
}

// The pipeline's own per-narration .srt files (times are relative to the audio).
export function cuesFromSegmentFile(seg: Segment, timed: TimedText[]): SubtitleCue[] {
  const limit = segmentLength(seg);
  return timed
    .map((t) => ({
      id: newId(),
      segmentId: seg.id,
      text: t.text,
      start: Math.min(t.start + seg.audioOffset, Math.max(0, limit - MIN_CUE)),
      end: Math.min(limit, t.end + seg.audioOffset),
    }))
    .filter((c) => c.end - c.start >= 0.05);
}

// ── Timeline manifest (timeline.json) ────────────────────────────────────────

export interface ExportOptions {
  /** Output height in px. Unset (or 1080) keeps the size the clips already have. */
  height?: number;
  fps?: number;
  /** Burn the subtitles into the picture; unset burns them. */
  burnSubtitles?: boolean;
  saveSrt?: boolean;
  /** null = no logo; absent = the export reads the project's setting. */
  logo?: ProjectSettings["logo"] | null;
}

export const EXPORT_HEIGHTS: Record<NonNullable<ProjectSettings["default_export_resolution"]>, number> = {
  "720p": 720,
  "1080p": 1080,
  "1440p": 1440,
  "4k": 2160,
};

export function exportOptionsFrom(settings: Partial<ProjectSettings>): ExportOptions {
  const fps = settings.export_fps ?? settings.fps;
  return {
    height: EXPORT_HEIGHTS[settings.default_export_resolution ?? "1080p"],
    fps: fps && fps >= 1 && fps <= 120 ? fps : undefined,
    burnSubtitles: settings.export_burn_subtitles,
    saveSrt: settings.export_save_srt,
    logo: settings.logo ?? null,
  };
}

function contentShift(timeline: TimelineData, seg: Segment): { content_shift?: number } {
  const box = timeline.texts.find((x) => x.segmentId === seg.id && x.kind === "outro")?.box;
  return box && typeof box.base === "number" && box.height !== box.base ? { content_shift: box.height - box.base } : {};
}

export function toManifest(projectName: string, timeline: TimelineData, captionStyle?: TextStyle, options: ExportOptions = {}) {
  const { placed, total } = layout(timeline);
  const cues = placedCues(timeline, placed).map((c) => ({
    start: c.globalStart,
    end: c.globalEnd,
    text: c.text,
    ...(c.style ? { style: c.style } : {}),
  }));
  return {
    project_name: projectName,
    total_duration_seconds: total,
    video_tracks: timeline.segments.map((s, i) => ({
      order: i,
      clip_name: s.label,
      ...(s.scene ? { scene: s.scene } : {}),
      file_path: s.video,
      // A free narration goes in unlinked_audio instead, at its own time.
      audio_path: isUnlinked(s) ? null : (s.audio ?? null),
      audio_offset: isUnlinked(s) ? 0 : s.audioOffset,
      subtitle_path: s.subtitleFile ?? null,
      extra_audio_path: s.extraAudio ?? null,
      extra_audio_volume: s.extraAudio ? (s.extraVolume ?? DEFAULT_EXTRA_VOLUME) : null,
      trim_in: s.trimIn,
      trim_out: s.trimOut < s.videoDuration - 0.01 ? s.trimOut : null,
      // The export makes each clip exactly as long as the preview plays it.
      duration: segmentLength(s),
      // The outro's content starts below its title box: a taller (shorter) box pushes it down (up) at export.
      ...contentShift(timeline, s),
      volume: s.volume,
      muted: s.muted,
      fade_into_next_seconds: s.fadeIntoNext,
    })),
    unlinked_audio: placed
      .filter((p) => isUnlinked(p.seg) && !p.seg.muted)
      .map((p) => ({ path: p.seg.audio!, start: p.seg.audioStart!, volume: p.seg.volume })),
    subtitles: cues,
    texts: placedTexts(timeline, placed).map((x) => ({
      start: x.globalStart,
      end: x.globalEnd,
      title: x.title,
      subtitle: x.subtitle,
      ...(x.kicker?.text ? { kicker: x.kicker } : {}),
      ...(x.position ? { position: x.position } : {}),
      ...(x.margin_v !== undefined ? { margin_v: x.margin_v } : {}),
      ...(x.align ? { align: x.align } : {}),
      ...(x.margin_h !== undefined ? { margin_h: x.margin_h } : {}),
      ...(x.box ? { box: x.box } : {}),
      ...(x.animation ? { animation: x.animation } : {}),
      ...(x.wipe_out ? { wipe_out: x.wipe_out } : {}),
      ...(x.burned_in ? { burned_in: true } : {}),
      ...(x.kind ? { kind: x.kind } : {}),
      ...(x.picture ? { picture: x.picture } : {}),
    })),
    burn_subtitles: options.burnSubtitles ?? true,
    // Absent keys keep the export as it was: the clips' own size and 30 fps.
    ...(options.height && options.height !== 1080 ? { export_height: options.height } : {}),
    ...(options.fps ? { fps: options.fps } : {}),
    ...(options.saveSrt ? { save_srt: true } : {}),
    ...(options.logo !== undefined ? { logo: options.logo } : {}),
    // Omitted: the export falls back to the project's saved settings.
    ...(captionStyle ? { caption_style: captionStyle } : {}),
    music: timeline.music ? { path: timeline.music.path, volume: timeline.music.volume, ...(timeline.music.duck ? { duck: true } : {}) } : null,
    editor: { version: EDITOR_VERSION, ...timeline },
  };
}

export function timelineFromEditorState(raw: any): TimelineData | null {
  const e = raw?.editor;
  if (!e || e.version !== EDITOR_VERSION || !Array.isArray(e.segments)) return null;
  return {
    segments: e.segments,
    subtitles: Array.isArray(e.subtitles) ? e.subtitles : [],
    texts: Array.isArray(e.texts) ? e.texts : [],
    music: e.music ?? null,
    ...(e.manualOrder === true ? { manualOrder: true } : {}),
  };
}

const isAddedFootage = (s: Segment) => s.kind === "custom" && s.video.includes("assets/video/custom/");

/** Lays the user's structural edits from `prev` over a rebuilt timeline: added footage, splits, trims, hand order.
 * Surviving clips keep their id from `prev`, which is how carryOverLooks pairs them up. */
function keepEdits(prev: TimelineData, next: TimelineData): TimelineData {
  const generated = prev.segments.filter((s) => !isAddedFootage(s));
  const nextVideos = new Set(next.segments.map((s) => s.video));
  const groups = next.segments.map((s) => {
    let olds = generated.filter((o) => o.video === s.video);
    if (!olds.length) olds = generated.filter((o) => o.label === s.label && !nextVideos.has(o.video)).slice(0, 1);
    if (!olds.length) return { from: s, pieces: [s] };
    const dur = s.videoDuration;
    olds = olds.filter((o, k) => k === 0 || o.trimIn < dur - MIN_SEGMENT);
    const pieces = olds.map((o, k): Segment => {
      const trimIn = o.trimIn ? Math.min(o.trimIn, Math.max(0, dur - MIN_SEGMENT)) : s.trimIn;
      const trimOut = o.trimOut >= o.videoDuration - 0.01 ? s.trimOut : Math.min(o.trimOut, dur);
      const base: Segment = { ...s, id: o.id, trimIn, trimOut, fadeIntoNext: k === olds.length - 1 ? s.fadeIntoNext : 0 };
      if (k === 0) return olds.length === 1 && o.heldLength ? { ...base, heldLength: o.heldLength } : base;
      return { ...base, audio: undefined, audioDuration: undefined, audioStart: undefined, audioOffset: 0, subtitleFile: undefined };
    });
    return { from: s, pieces };
  });

  const byId = new Map(groups.flatMap((g) => g.pieces.map((s) => [s.id, s] as const)));
  let segments: Segment[];
  if (prev.manualOrder) {
    segments = prev.segments.flatMap((o) => (isAddedFootage(o) ? [o] : byId.has(o.id) ? [byId.get(o.id)!] : []));
    groups.forEach((g, i) => {
      if (segments.some((s) => s.id === g.pieces[0].id)) return;
      const before = i ? groups[i - 1].pieces[groups[i - 1].pieces.length - 1].id : null;
      segments.splice(segments.findIndex((s) => s.id === before) + 1, 0, ...g.pieces);
    });
  } else {
    segments = groups.flatMap((g) => g.pieces);
    prev.segments.forEach((o, i) => {
      if (!isAddedFootage(o)) return;
      const ids = new Set(prev.segments.slice(0, i).map((x) => x.id));
      let at = segments.length;
      while (at > 0 && !ids.has(segments[at - 1].id)) at--;
      segments.splice(at, 0, o);
    });
  }

  // A voice the user unlinked (splitting does) stays unlinked, at the same place in its clip.
  const oldStart = new Map(layout(prev).placed.map((p) => [p.seg.id, p.start]));
  const voiceShift = new Map<string, number>();
  for (const g of groups) {
    const s = g.pieces[0];
    const o = generated.find((x) => x.id === s.id);
    if (!o || !isUnlinked(o) || !s.audio || s.audioStart !== undefined) continue;
    const start = layout({ ...next, segments }).placed.find((p) => p.seg.id === s.id)!.start;
    const freed = { ...s, audioStart: Math.max(0, +(start + o.audioStart! - oldStart.get(o.id)!).toFixed(2)) };
    segments = segments.map((x) => (x.id === s.id ? freed : x));
    voiceShift.set(s.id, freed.audioStart - start - s.audioOffset);
  }

  // The rebuild times subtitles and titles against the whole clip; a split clip shares them out.
  const groupOf = new Map(groups.map((g) => [g.from.id, g.pieces]));
  const place = <T extends { segmentId: string; start: number; end: number }>(x: T): T => {
    const pieces = groupOf.get(x.segmentId);
    if (!pieces) return x;
    let off = 0;
    let k = 0;
    while (k < pieces.length - 1 && x.start >= off + trimmedLength(pieces[k])) off += trimmedLength(pieces[k++]);
    return { ...x, segmentId: pieces[k].id, start: x.start - off, end: x.end - off };
  };
  const placeCue = (c: SubtitleCue): SubtitleCue => {
    const first = groupOf.get(c.segmentId)?.[0];
    if (!first?.audio) return place(c);
    const shift = voiceShift.get(first.id) ?? 0;
    return { ...c, segmentId: first.id, start: c.start + shift, end: c.end + shift };
  };
  const added = new Set(prev.segments.filter(isAddedFootage).map((s) => s.id));
  return {
    ...next,
    segments,
    subtitles: [...next.subtitles.map(placeCue), ...prev.subtitles.filter((c) => added.has(c.segmentId))],
    texts: next.texts.map(place),
    ...(prev.manualOrder ? { manualOrder: true } : {}),
  };
}

const sameStyle = (a?: TextStyle, b?: TextStyle) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

// One style every cue in the list shares, if any.
function sharedStyle(cues: SubtitleCue[]): TextStyle | undefined {
  const first = cues[0]?.style;
  return first && cues.every((c) => sameStyle(c.style, first)) ? first : undefined;
}

const carryLine = (fresh: TextLine, old?: TextLine): TextLine =>
  old
    ? {
        ...fresh,
        ...(old.style ? { style: old.style } : {}),
        ...(old.animation ? { animation: old.animation } : {}),
        ...(old.delay !== undefined ? { delay: old.delay } : {}),
        ...(old.margin_top !== undefined ? { margin_top: old.margin_top } : {}),
      }
    : fresh;

/** After the pipeline rebuilt timeline.json, keeps what the user set in the editor: added footage, splits, trims,
 * hand order, subtitle and text looks, hand-added text items, clip volume/mute and the music bed. */
export function carryOverLooks(prev: TimelineData, rebuilt: TimelineData): TimelineData {
  if (!prev.segments.length || !rebuilt.segments.length) return rebuilt;
  const next = keepEdits(prev, rebuilt);
  const oldFor = new Map<string, Segment>();
  for (const s of next.segments) {
    const old =
      prev.segments.find((o) => o.id === s.id) ??
      prev.segments.find((o) => o.video === s.video) ??
      prev.segments.find((o) => o.label === s.label);
    if (old) oldFor.set(s.id, old);
  }

  const segments = next.segments.map((s) => {
    const old = oldFor.get(s.id);
    return old ? { ...s, volume: old.volume, muted: old.muted } : s;
  });

  const wholeStyle = sharedStyle(prev.subtitles);
  const subtitles = next.subtitles.map((c) => {
    if (c.style) return c;
    const old = oldFor.get(c.segmentId);
    const oldCues = old ? prev.subtitles.filter((o) => o.segmentId === old.id) : [];
    const style = oldCues.find((o) => o.text === c.text)?.style ?? sharedStyle(oldCues) ?? wholeStyle;
    return style ? { ...c, style } : c;
  });

  const texts = next.texts.map((x) => {
    const old = oldFor.get(x.segmentId);
    if (!old) return x;
    const siblings = next.texts.filter((y) => y.segmentId === x.segmentId && y.kind === x.kind);
    const match = prev.texts.filter((y) => y.segmentId === old.id && y.kind === x.kind)[siblings.indexOf(x)];
    if (!match) return x;
    // The card's picture is the new render's (or none, the theme gone), never carried over.
    const { id: _id, segmentId: _seg, start: _s, end: _e, title, subtitle, kicker, kind: _k, picture: _p, ...look } = match;
    return {
      ...x,
      ...look,
      title: carryLine(x.title, title),
      subtitle: carryLine(x.subtitle, subtitle),
      ...(x.kicker ? { kicker: carryLine(x.kicker, kicker) } : {}),
    };
  });

  // Text items added by hand stay on their clip.
  const lengths = new Map(segments.map((s) => [s.id, segmentLength(s)]));
  for (const s of segments) {
    const old = oldFor.get(s.id);
    if (!old) continue;
    const limit = lengths.get(s.id)!;
    for (const x of prev.texts.filter((y) => y.segmentId === old.id && !y.kind)) {
      const start = Math.min(x.start, Math.max(0, limit - MIN_CUE));
      texts.push({ ...x, id: newId(), segmentId: s.id, start, end: Math.min(limit, Math.max(x.end, start + MIN_CUE)) });
    }
  }

  return { ...next, segments, subtitles, texts, music: next.music ?? prev.music };
}

// Reads the pipeline's (or the older editor's) timeline.json. `probe` returns a media file's length in seconds.
export async function timelineFromPipeline(
  raw: any,
  probe: (relPath: string, kind: "video" | "audio") => Promise<number>,
): Promise<TimelineData> {
  const tracks: any[] = Array.isArray(raw?.video_tracks) ? raw.video_tracks : [];
  const legacy: any[] = raw?.ui_state?.clips ?? [];
  const voices = legacy.filter((c) => c.type === "audio" && c.source);
  const startOf = new Map(legacy.map((c) => [c.id, c.startTime ?? 0]));

  const segments: Segment[] = [];
  const subtitles: SubtitleCue[] = [];
  const texts: TextClip[] = [];
  for (const t of tracks) {
    if (!t.file_path || t.type === "static_popup") continue;
    let audio: string | undefined = t.audio_path || undefined;
    if (!audio && t.clip_id && startOf.has(t.clip_id)) {
      audio = voices.find((v) => Math.abs((v.startTime ?? 0) - startOf.get(t.clip_id)) < 0.05)?.source;
    }
    const videoDuration = await probe(t.file_path, "video");
    const audioDuration = audio ? await probe(audio, "audio") : undefined;
    const label = t.clip_name || stem(t.file_path);
    segments.push({
      id: newId(),
      label,
      kind: kindFromScene(typeof t.scene === "string" ? t.scene : undefined, label),
      ...(typeof t.scene === "string" ? { scene: t.scene } : {}),
      video: t.file_path,
      videoDuration,
      trimIn: Number(t.trim_in) || 0,
      trimOut: Number(t.trim_out) || videoDuration,
      audio,
      audioDuration,
      audioOffset: Number(t.audio_offset) || 0,
      // The overview voice that starts on the intro: a free narration at its own time.
      ...(audio && typeof t.audio_start === "number" ? { audioStart: t.audio_start } : {}),
      subtitleFile: t.subtitle_path || undefined,
      extraAudio: t.extra_audio_path || undefined,
      extraVolume: typeof t.extra_audio_volume === "number" ? t.extra_audio_volume : undefined,
      volume: typeof t.volume === "number" ? t.volume : 1,
      muted: !!t.muted,
      fadeIntoNext: Number(t.fade_into_next_seconds) || 0,
    });
    // The pipeline's cues, already relative to the clip.
    const seg = segments[segments.length - 1];
    const limit = segmentLength(seg);
    for (const c of Array.isArray(t.subtitles) ? t.subtitles : []) {
      const start = Math.min(Number(c.start) || 0, Math.max(0, limit - MIN_CUE));
      const end = Math.min(limit, Number(c.end) || 0);
      if (c.text && end - start >= 0.05) subtitles.push({ id: newId(), segmentId: seg.id, start, end, text: String(c.text) });
    }
    // Text-track items (the intro's title + subtitle), relative to the clip like the cues.
    const line = (l: any): TextLine => ({
      text: String(l?.text ?? ""),
      ...(l?.style ? { style: l.style } : {}),
      ...(l?.animation ? { animation: l.animation } : {}),
      ...(typeof l?.delay === "number" ? { delay: l.delay } : {}),
      ...(typeof l?.margin_top === "number" && l.margin_top !== 0 ? { margin_top: l.margin_top } : {}),
    });
    for (const x of Array.isArray(t.texts) ? t.texts : []) {
      const start = Math.min(Number(x.start) || 0, Math.max(0, limit - MIN_CUE));
      const end = Math.min(limit, Number(x.end) || limit);
      if (end - start >= 0.05)
        texts.push({
          id: newId(),
          segmentId: seg.id,
          start,
          end,
          title: line(x.title),
          subtitle: line(x.subtitle),
          ...(x.kicker?.text ? { kicker: line(x.kicker) } : {}),
          ...(x.position ? { position: x.position } : {}),
          ...(typeof x.margin_v === "number" ? { margin_v: x.margin_v } : {}),
          ...(x.align ? { align: x.align } : {}),
          ...(typeof x.margin_h === "number" ? { margin_h: x.margin_h } : {}),
          ...(x.box && typeof x.box.height === "number" ? { box: x.box } : {}),
          ...(x.animation ? { animation: x.animation } : {}),
          ...(typeof x.wipe_out === "number" ? { wipe_out: x.wipe_out } : {}),
          ...(x.burned_in === true ? { burned_in: true } : {}),
          ...(x.kind ? { kind: x.kind } : {}),
          ...(x.picture ? { picture: x.picture } : {}),
        });
    }
  }
  return { ...emptyTimeline(), segments, subtitles, texts };
}
