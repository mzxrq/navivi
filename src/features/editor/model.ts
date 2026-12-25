import type { ProjectSettings, TextStyle } from "../../types";
import { type CardRef, CARD_FRAME, cardOverlay, carryCards } from "./cards";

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
  // Playback speed of the footage (absent = 1). The clip is (trimOut - trimIn) / speed long; the narration keeps its pace.
  speed?: number;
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
  // What the render produced for this clip (narration, subtitles, texts): a different value after a re-render means new ones.
  gen?: string;
  // The generated file this clip stands for after its footage was replaced; a re-render matches on it (sourceOf).
  replacedFrom?: string;
  // Put in from the media panel: never matched to a generated clip, even when it plays the same file.
  own?: boolean;
  // The rest of the clip before it, after a split: that clip's narration runs on over it.
  cont?: boolean;
  // A drafted clip whose file is not there yet: its length is a guess, or its live plan's (a walk plays from that).
  state?: "estimated" | "live";
  // Its narration is not there yet: no `audio`, and the clip's length is a guess.
  voice?: "estimated";
  // Where the render started an unlinked narration; `audioStart` is the same until the user moves it.
  voiceStart?: number;
}

/** No file to play yet. */
export const isPending = (s: Segment) => !!s.state && !s.replacedFrom && !s.own;

// The file that says which clip this is (its stop, its leg): not the footage it plays once that was replaced.
export const sourceOf = <T extends { video?: string; replacedFrom?: string }>(s: T) => s.replacedFrom ?? s.video ?? "";

export interface SubtitleCue {
  id: string;
  segmentId: string;
  start: number;
  end: number;
  text: string;
  track?: number;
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
  anim?: string; // "wipe": uncovered left to right (a stop's name card)
  animOut?: string;
}

// Python's tuning.PLACE_WIPE_SECONDS.
const PLACE_WIPE_SECONDS = 0.7;

/** How much of a card's width shows, from its left, `t` seconds after it appears when it is up for `length`: vdoexporter.wipe_filter. */
export function wipeShown(card: Pick<TextPicture, "anim" | "animOut">, t: number, length: number): number {
  const took = Math.min(PLACE_WIPE_SECONDS, length / 2);
  const open = (since: number) => 1 - (1 - Math.min(1, Math.max(0, since / took))) ** 3;
  return (card.anim === "wipe" ? open(t) : 1) * (card.animOut === "wipe" ? open(length - t) : 1);
}

export const cardOf = (x: { picture?: TextPicture; title: TextLine }): TextPicture | undefined =>
  x.picture && x.picture.text === x.title.text ? x.picture : undefined;

export interface TextClip {
  id: string;
  segmentId: string;
  start: number;
  end: number;
  track?: number;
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

export type OverlayAnim = "fade" | "slide";

// Laid over the video by hand: an image, a banner / text drawn to a PNG, or a second video (muted). x / y / width /
// height: px of a 1080-high frame. start / end: seconds into its clip; `end` may lie past the clip's end (hidden until
// it is un-trimmed).
export interface Overlay {
  id: string;
  segmentId: string;
  start: number;
  end: number;
  track?: number;
  kind: "image" | "banner" | "text" | "video" | "card";
  path: string;
  // A leg card (cards.ts): `path` is its first picture; the one that shows comes from the leg's trace.
  card?: CardRef;
  hidden?: boolean;
  // A video's: the second of it that shows at `start`, and its whole length.
  trimIn?: number;
  videoDuration?: number;
  x: number;
  y: number;
  width: number;
  height: number;
  opacity?: number;
  animIn?: OverlayAnim;
  animOut?: OverlayAnim;
  // What a banner or text picture was drawn from, to draw it again after an edit (overlayPicture.ts).
  items?: unknown[];
}

/** An overlay's new `start` when its left edge is dragged there; a video's source is trimmed with it. */
export function overlayStartAt(o: Pick<Overlay, "kind" | "start" | "trimIn">, start: number): Partial<Overlay> {
  if (o.kind !== "video") return { start };
  const trimIn = o.trimIn ?? 0;
  const at = Math.max(start, o.start - trimIn);
  return { start: at, trimIn: trimIn + at - o.start };
}

// Python's tuning.CARD_ANIM_SECONDS.
const OVERLAY_ANIM_SECONDS = 0.5;

/** An overlay's opacity and top `t` seconds after it appears, when it is up for `length`: vdoexporter.banner_anim. */
export function overlayFrame(o: Pick<Overlay, "y" | "height" | "opacity" | "animIn" | "animOut">, t: number, length: number) {
  const took = Math.min(OVERLAY_ANIM_SECONDS, length / 2);
  const beyond = o.y + o.height / 2 < 540 ? -o.height : 1080;
  let opacity = o.opacity ?? 1;
  let y = o.y;
  for (const [how, since] of [[o.animIn, t], [o.animOut, length - t]] as const) {
    if (!how) continue;
    const done = Math.min(1, Math.max(0, since / took));
    opacity *= done;
    if (how === "slide") y += (beyond - o.y) * (1 - done);
  }
  return { opacity, y };
}

/** An audio file on one of the audio layers. Times are on the timeline, not anchored to a clip. */
export interface Sound {
  id: string;
  path: string;
  label: string;
  track: number;
  start: number;
  trimIn: number;
  length: number;
  duration: number; // the file's own length
  volume: number;
}

/** A kind of track the user can add more of. For "video" these are the overlay tracks above the clips, for "audio" the
 * tracks under narration and music. An item with no `track` is on the first one. */
export type LayerKind = "video" | "audio" | "text" | "subtitle";

export function layerCount(t: TimelineData, kind: LayerKind): number {
  const items: { track?: number }[] =
    (kind === "audio" ? t.sounds : kind === "video" ? t.overlays : kind === "text" ? t.texts.filter((x) => x.kind !== "credit") : t.subtitles) ?? [];
  return items.reduce((n, x) => Math.max(n, (x.track ?? 0) + 1), Math.max(kind === "audio" ? 0 : 1, t.layers?.[kind] ?? 0));
}

export const addLayer = (t: TimelineData, kind: LayerKind): TimelineData => ({ ...t, layers: { ...t.layers, [kind]: layerCount(t, kind) + 1 } });

// The tracks a render fills. Deleting one only switches it off (`hidden`), or the next render would bring it back.
const BUILT_IN = ["voice", "music", "credit", "video:0", "text:0", "subtitle:0"];

const isDeleted = (t: TimelineData, key: string) => !!t.hidden?.includes(key);

/** Whether the preview and the export go without this lane: deleted, or hidden or muted by the user. "clips:sound" is the footage's own sound. */
export const laneOff = (t: TimelineData, key: string) => isDeleted(t, key) || !!t.off?.includes(key);

/** The timeline as its lanes are listed: a hidden or muted one with everything on it. */
export const listed = (t: TimelineData): TimelineData => (t.off ? { ...t, off: undefined } : t);

function turnedOn({ off, ...t }: TimelineData, key: string): TimelineData {
  const rest = off?.filter((k) => k !== key);
  return rest?.length ? { ...t, off: rest } : t;
}

export const toggleLane = (t: TimelineData, key: string): TimelineData => (t.off?.includes(key) ? turnedOn(t, key) : { ...t, off: [...(t.off ?? []), key] });

export const soundLane = (s: { track: number }) => (s.track < 0 ? "voice" : `audio:${s.track}`);

export const showTrack = (t: TimelineData, key: string): TimelineData =>
  isDeleted(t, key) ? { ...t, hidden: t.hidden!.filter((k) => k !== key) } : t;

/** How many things deleting the track takes off the video. */
export function trackItemCount(t: TimelineData, key: string): number {
  if (key === "clips") return t.segments.length;
  if (key === "music") return t.music ? 1 : 0;
  if (key === "voice") return t.segments.filter((s) => s.audio).length + (t.sounds ?? []).filter((s) => s.track < 0).length;
  if (key === "credit") return t.texts.filter((x) => x.kind === "credit").length;
  const [kind, n] = key.split(":");
  return layerItemCount(t, kind as LayerKind, +n);
}

/** `t` without the track: the video track loses its clips, another built-in track is switched off, an added one is removed. */
export function removeTrack(t: TimelineData, key: string): TimelineData {
  if (key === "clips") return t.segments.reduce((out, s) => removeClip(out, s.id), t);
  if (BUILT_IN.includes(key)) return isDeleted(t, key) ? t : { ...turnedOn(t, key), hidden: [...(t.hidden ?? []), key] };
  const [kind, n] = key.split(":");
  return removeLayer(t, kind as LayerKind, +n, true) ?? t;
}

/** The timeline's tracks from top to bottom, by key: the user's order, with any track they haven't placed where it
 * would be by default. */
export function orderedRows(t: TimelineData): string[] {
  const of = (kind: LayerKind) => Array.from({ length: layerCount(t, kind) }, (_, i) => `${kind}:${i}`);
  const [firstText, ...moreText] = of("text");
  const all = [...of("subtitle"), firstText, "credit", ...moreText, ...of("video").reverse(), "clips", "voice", "music", ...of("audio")];
  if (!t.rows) return all;
  const out = t.rows.filter((k) => all.includes(k));
  all.forEach((k, i) => {
    if (!out.includes(k)) out.splice(i ? out.indexOf(all[i - 1]) + 1 : 0, 0, k);
  });
  return out;
}

/** `t` with track `key` moved to just above (or below) track `target`. */
export function moveRow(t: TimelineData, key: string, target: string, below: boolean): TimelineData {
  if (key === target) return t;
  const rows = orderedRows(t).filter((k) => k !== key);
  rows.splice(rows.indexOf(target) + (below ? 1 : 0), 0, key);
  return { ...t, rows };
}

function rowsWithout(rows: string[], kind: LayerKind, track: number): string[] {
  return rows.flatMap((k) => {
    const [of, n] = k.split(":");
    if (of !== kind || +n < track) return [k];
    return +n === track ? [] : [`${kind}:${+n - 1}`];
  });
}

const LAYER_ITEMS = { video: "overlays", audio: "sounds", text: "texts", subtitle: "subtitles" } as const;
const onTrack = (kind: LayerKind, x: { track?: number; kind?: string }) => (kind === "text" && x.kind === "credit" ? -1 : (x.track ?? 0));

export const layerItemCount = (t: TimelineData, kind: LayerKind, track: number): number =>
  ((t[LAYER_ITEMS[kind]] ?? []) as { track?: number; kind?: string }[]).filter((x) => onTrack(kind, x) === track).length;

/** `t` without that track, the ones after it moved up; null for a built-in track, and for one with something on it
 * unless `withItems`, which deletes that too. */
export function removeLayer(t: TimelineData, kind: LayerKind, track: number, withItems = false): TimelineData | null {
  if (track < (kind === "audio" ? 0 : 1) || track >= layerCount(t, kind)) return null;
  if (!withItems && layerItemCount(t, kind, track)) return null;
  const key = LAYER_ITEMS[kind];
  const items = ((t[key] ?? []) as { track?: number; kind?: string }[]).filter((x) => onTrack(kind, x) !== track);
  return {
    ...t,
    ...(t[key] ? { [key]: items.map((x) => (onTrack(kind, x) > track ? { ...x, track: onTrack(kind, x) - 1 } : x)) } : {}),
    layers: { ...t.layers, [kind]: layerCount(t, kind) - 1 },
    ...(t.rows ? { rows: rowsWithout(t.rows, kind, track) } : {}),
    ...(t.off ? { off: rowsWithout(t.off, kind, track) } : {}),
  };
}

/** A new sound at `start`, on `track` or else on the first layer with nothing playing then. */
export function addSound(t: TimelineData, file: Footage, start: number, track?: number): { timeline: TimelineData; sound: Sound } {
  const taken = new Set((t.sounds ?? []).filter((s) => s.start < start + file.duration && s.start + s.length > start).map((s) => s.track));
  let free = 0;
  while (taken.has(free)) free++;
  const sound: Sound = { id: newId(), path: file.rel, label: file.name, track: track ?? free, start, trimIn: 0, length: file.duration, duration: file.duration, volume: 1 };
  return { timeline: { ...t, sounds: [...(t.sounds ?? []), sound] }, sound };
}

/** A sound's new timing when its left edge is dragged to `start`: the file is trimmed with it. */
export function soundStartAt(s: Sound, start: number) {
  const at = Math.min(s.start + s.length - MIN_CUE, Math.max(start, s.start - s.trimIn, 0));
  return { start: at, trimIn: s.trimIn + at - s.start, length: s.length + s.start - at };
}

export const patchSound = (t: TimelineData, id: string, patch: Partial<Sound>): TimelineData => ({
  ...t,
  sounds: t.sounds?.map((s) => (s.id === id ? { ...s, ...patch } : s)),
});

/** Cuts a sound in two at timeline `time`; null if the cut is not inside it or leaves a piece under MIN_CUE. */
export function splitSound(t: TimelineData, id: string, time: number): TimelineData | null {
  const s = t.sounds?.find((x) => x.id === id);
  const at = s ? time - s.start : 0;
  if (!s || at < MIN_CUE || at > s.length - MIN_CUE) return null;
  const tail: Sound = { ...s, id: newId(), start: time, trimIn: s.trimIn + at, length: s.length - at };
  return { ...t, sounds: t.sounds!.flatMap((x) => (x.id === id ? [{ ...s, length: at }, tail] : [x])) };
}

// The last part has no end of its own: it plays to the end of the video, however long the clips make it later.
export const musicParts = (m: MusicBed, total: number): MusicPart[] =>
  m.parts?.map((x, i, all) => (i === all.length - 1 ? { ...x, end: Math.max(x.end, total) } : x)) ?? [{ id: "all", start: 0, end: total, volume: m.volume }];

const withParts = (t: TimelineData, parts: MusicPart[]): TimelineData => ({ ...t, music: t.music && { ...t.music, parts } });

/** Cuts the music bed in two at `time`; null if there is no music or the cut is not inside a part with MIN_CUE either side. */
export function splitMusic(t: TimelineData, time: number, total: number): TimelineData | null {
  if (!t.music) return null;
  const parts = musicParts(t.music, total);
  const p = parts.find((x) => time - x.start >= MIN_CUE && x.end - time >= MIN_CUE);
  if (!p) return null;
  return withParts(t, parts.flatMap((x) => (x === p ? [{ ...p, end: time }, { ...p, id: newId(), start: time }] : [x])));
}

export const patchMusicPart = (t: TimelineData, id: string, volume: number, total: number): TimelineData =>
  t.music ? withParts(t, musicParts(t.music, total).map((x) => (x.id === id ? { ...x, volume } : x))) : t;

/** Muting a part (not deleting it, so the last one keeps running to the end of the video). */
export const removeMusicPart = (t: TimelineData, id: string, total: number): TimelineData => patchMusicPart(t, id, 0, total);

/** The volume the bed plays at `time`. */
export const musicVolumeAt = (m: MusicBed, time: number) => m.parts ? (m.parts.find((x, i, all) => time >= x.start && (time < x.end || i === all.length - 1))?.volume ?? 0) : m.volume;

/** A copy of a sound right after the original, on its track or else on the first layer with nothing playing then. */
export function duplicateSound(t: TimelineData, id: string): { timeline: TimelineData; sound: Sound } | null {
  const s = t.sounds?.find((x) => x.id === id);
  if (!s) return null;
  const start = s.start + s.length;
  const busy = (track: number) => t.sounds!.some((x) => x.track === track && x.start < start + s.length && x.start + x.length > start);
  let track = s.track;
  while (busy(track)) track++;
  const sound: Sound = { ...s, id: newId(), start, track };
  return { timeline: { ...t, sounds: [...t.sounds!, sound] }, sound };
}

export const removeSound = (t: TimelineData, id: string): TimelineData => ({ ...t, sounds: t.sounds?.filter((s) => s.id !== id) });

const soundFields = (t: Pick<TimelineData, "sounds" | "layers" | "rows" | "hidden" | "off">) => ({
  ...(t.sounds?.length ? { sounds: t.sounds } : {}),
  ...(t.hidden?.length ? { hidden: t.hidden } : {}),
  ...(t.off?.length ? { off: t.off } : {}),
  ...(t.layers ? { layers: t.layers } : {}),
  ...(t.rows ? { rows: t.rows } : {}),
});

/** A stretch of the music bed with its own volume. The bed keeps playing from the timeline's start, so cutting a piece out mutes it. */
export interface MusicPart {
  id: string;
  start: number;
  end: number;
  volume: number;
}

export interface MusicBed {
  parts?: MusicPart[]; // none: the whole video at `volume`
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
  // In layer order: a later one is drawn over an earlier one.
  overlays?: Overlay[];
  sounds?: Sound[];
  // How many tracks of each kind there are once the user has added some; a track with something on it exists either way.
  layers?: Partial<Record<LayerKind, number>>;
  // The order the user dragged the tracks into, top to bottom (orderedRows).
  rows?: string[];
  // Built-in tracks the user deleted, by the same keys: their content is kept but not shown or exported.
  hidden?: string[];
  // Lanes the user hid or muted, by key; "clips:sound" is the footage's own sound. Still listed, left out of the preview and the export.
  off?: string[];
  // The user has edited this timeline: a re-render merges into it (mergeRender) instead of replacing it.
  customized?: boolean;
  // Generated clips the user deleted (clipKey), so a re-render doesn't bring them back.
  removed?: string[];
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

export const MIN_SPEED = 0.25;
export const MAX_SPEED = 4;
export const speedOf = (s: Pick<Segment, "speed">) => s.speed || 1;
export const clampSpeed = (v: number) => Math.min(MAX_SPEED, Math.max(MIN_SPEED, Math.round(v * 100) / 100));

export const trimmedLength = (s: Segment) => Math.max(MIN_SEGMENT, (s.trimOut - s.trimIn) / speedOf(s));

export const isUnlinked = (s: Segment) => !!s.audio && s.audioStart !== undefined;

// Same as Python's tuning.AUDIO_END_HOLD_SECONDS: without it the next clip's voice starts as this one ends.
const AUDIO_END_HOLD = 0.5;

export const segmentLength = (s: Segment) =>
  Math.max(
    trimmedLength(s),
    s.audio && !isUnlinked(s) ? s.audioOffset + (s.audioDuration ?? 0) + AUDIO_END_HOLD : 0,
    s.heldLength ?? 0,
  );

export interface Footage {
  rel: string;
  duration: number;
  name: string;
}

export function insertFootage(timeline: TimelineData, at: number, footage: Footage): TimelineData {
  const segments = [...timeline.segments];
  segments.splice(at, 0, {
    id: newId(),
    label: footage.name,
    kind: "custom",
    own: true,
    video: footage.rel,
    videoDuration: footage.duration,
    trimIn: 0,
    trimOut: footage.duration,
    audioOffset: 0,
    extraAudio: footage.rel,
    extraVolume: 1,
    volume: 1,
    muted: false,
    fadeIntoNext: 0,
  });
  return { ...timeline, segments };
}

/** Another picture for a clip, which keeps its length, narration, subtitles and texts. */
export function replaceFootage(timeline: TimelineData, id: string, footage: Footage): TimelineData {
  const segments = timeline.segments.map((s) => {
    if (s.id !== id) return s;
    const users = s.own || (!s.gen && !s.replacedFrom && /[\\/]custom[\\/]/.test(s.video));
    // A piece of a split clip is shorter than the narration on it.
    const length = layout(timeline).placed.find((p) => p.seg.id === id)!.length;
    const { extraAudio: _sound, ...rest } = s;
    return {
      ...rest,
      ...(users ? { own: true } : { replacedFrom: sourceOf(s) }),
      video: footage.rel,
      videoDuration: footage.duration,
      trimIn: 0,
      trimOut: Math.min(footage.duration, length),
      heldLength: length,
    };
  });
  // A title drawn into the old picture has to be drawn over the new one.
  const texts = timeline.texts.map((x) => (x.segmentId === id && x.burned_in ? { ...x, burned_in: false } : x));
  return { ...timeline, segments, texts };
}

export type DropTarget = { insert: number } | { replace: string };

/** Where footage dropped at `time` goes: onto the middle of a clip replaces it, near an edge inserts there. */
export function dropTarget(placed: PlacedSegment[], time: number): DropTarget {
  for (let i = 0; i < placed.length; i++) {
    const at = (time - placed[i].start) / placed[i].length;
    if (at >= 1) continue;
    if (at < 0.2) return { insert: i };
    return at > 0.8 ? { insert: i + 1 } : { replace: placed[i].seg.id };
  }
  return { insert: placed.length };
}

export function restoreFootage(timeline: TimelineData, id: string, duration: number): TimelineData {
  const segments = timeline.segments.map((s) => {
    if (s.id !== id || !s.replacedFrom) return s;
    const { replacedFrom, heldLength: _held, ...rest } = s;
    return { ...rest, video: replacedFrom, videoDuration: duration, trimIn: 0, trimOut: duration };
  });
  return { ...timeline, segments };
}

export interface PlacedSegment {
  seg: Segment;
  start: number;
  length: number;
  // Its narration plays outside the clip's own audio: unlinked, or running on over the pieces after a split.
  free: boolean;
}

const isPieceOf = (seg: Segment, owner: Segment) => !!seg.cont && sourceOf(seg) === sourceOf(owner);

/** Index of the last clip the narration of clip `i` runs over: the last piece split off it, with any silent clips
 * put between them; `i` itself for a clip that wasn't split. */
function runEnd(segments: Segment[], i: number): number {
  let last = i;
  for (let j = i + 1; j < segments.length && !segments[j].audio; j++) if (isPieceOf(segments[j], segments[i])) last = j;
  return last;
}

// A subtitle that follows its voice keeps its start on the word, and is cut short where its clip ends.
function followVoice<T extends Anchored>(timeline: TimelineData, cue: T, start: number, end: number): T {
  const p = segmentAt(layout(timeline).placed, start);
  if (!p || p.start + p.length - start < MIN_CUE) return anchorCue(timeline, cue, start, end);
  const from = Math.max(0, start - p.start);
  return { ...cue, segmentId: p.seg.id, start: from, end: Math.min(p.length, Math.max(from + MIN_CUE, end - p.start)) };
}

/** After an edit that didn't touch the subtitles: a clip's subtitles move as far as its voice did, except unlinked ones. */
export function withVoiceInSync(before: TimelineData, after: TimelineData): TimelineData {
  if (after.subtitles !== before.subtitles || after.segments === before.segments) return after;
  const old = layout(before).placed;
  const fresh = layout(after).placed;
  const moves = new Map<string, number>();
  old.forEach((p, i) => {
    if (!p.seg.audio) return;
    const last = runEnd(before.segments, i);
    const now = fresh.find((x) => x.seg.id === p.seg.id);
    if (!now?.seg.audio) return;
    const shift = narrationStart(now) - narrationStart(p);
    // An unsplit clip's subtitles already move with the clip, and re-anchoring them would cut them at its end.
    if (last === i && Math.abs(shift - (now.start - p.start)) < 0.001) return;
    for (let k = i; k <= last; k++) moves.set(old[k].seg.id, old[k].start + shift);
  });
  if (!moves.size) return after;
  const subtitles = after.subtitles.map((c) => {
    const from = moves.get(c.segmentId);
    return from === undefined || c.unlinked ? c : followVoice(after, c, from + c.start, from + c.end);
  });
  return { ...after, subtitles };
}

/** Drags a clip's narration by `dt`. An unsplit clip's voice unlinks once it no longer fits in the clip. */
export function moveVoice(timeline: TimelineData, id: string, dt: number): TimelineData {
  const { placed, total } = layout(timeline);
  const i = placed.findIndex((x) => x.seg.id === id);
  const p = placed[i];
  if (!p?.seg.audio) return timeline;
  const s = p.seg;
  const dur = s.audioDuration ?? 0;
  const at = +Math.min(Math.max(0, narrationStart(p) + dt), Math.max(0, total - dur)).toFixed(2);
  const offset = +(s.audioOffset + dt).toFixed(2);
  const room = Math.max(s.audioOffset, p.length - dur - AUDIO_END_HOLD);
  const patch = isUnlinked(s)
    ? { audioStart: at }
    : runEnd(timeline.segments, i) > i
      ? { audioOffset: Math.max(0, offset) }
      : offset >= 0 && offset <= room + 0.001
        ? { audioOffset: offset }
        : { audioStart: at, heldLength: p.length };
  return { ...timeline, segments: timeline.segments.map((x) => (x.id === id ? { ...x, ...patch } : x)) };
}

/** Unlinked subtitles stay put when their voice moves; linking one again ties it to the voice playing under it. */
export function setCuesLinked(timeline: TimelineData, ids: string[], linked: boolean): TimelineData {
  const { placed } = layout(timeline);
  const subtitles = timeline.subtitles.map((c) => {
    if (!ids.includes(c.id)) return c;
    if (!linked) return { ...c, unlinked: true };
    const { unlinked: _unlinked, ...rest } = c;
    const own = placed.find((p) => p.seg.id === c.segmentId);
    if (!own) return rest;
    const g0 = own.start + c.start;
    const mid = own.start + (c.start + c.end) / 2;
    const p = placed.find((x) => x.seg.audio && mid >= narrationStart(x) && mid < narrationStart(x) + (x.seg.audioDuration ?? 0));
    return p ? { ...rest, segmentId: p.seg.id, start: g0 - p.start, end: own.start + c.end - p.start } : rest;
  });
  return { ...timeline, subtitles };
}

export function layout(timeline: TimelineData): { placed: PlacedSegment[]; total: number } {
  const segs = timeline.segments;
  const lengths = segs.map(segmentLength);
  const free = segs.map(isUnlinked);
  segs.forEach((s, i) => {
    if (!s.audio || isUnlinked(s)) return;
    const last = runEnd(segs, i);
    if (last === i) return;
    lengths[i] = segmentLength({ ...s, audio: undefined });
    free[i] = s.audioOffset + (s.audioDuration ?? 0) > lengths[i] + 0.01;
    let run = 0;
    for (let k = i; k <= last; k++) run += lengths[k];
    // Pieces too short for the voice: the last one holds its frame until the voice ends.
    lengths[last] += Math.max(0, s.audioOffset + (s.audioDuration ?? 0) + AUDIO_END_HOLD - run);
  });
  let t = 0;
  const placed = segs.map((seg, i) => {
    const row = { seg, start: t, length: lengths[i], free: free[i] };
    t += lengths[i];
    return row;
  });
  return { placed, total: t };
}

type Anchored = { segmentId: string; start: number; end: number };

/** Cut in two at a timeline time; null where there is no picture to cut (too near an edge, or a held frame). */
export function splitAt(timeline: TimelineData, time: number): TimelineData | null {
  const { placed } = layout(timeline);
  const i = placed.findIndex((p) => time >= p.start && time < p.start + p.length);
  if (i < 0) return null;
  const { seg, start } = placed[i];
  const at = time - start;
  if (at < MIN_SEGMENT || at > trimmedLength(seg) - MIN_SEGMENT) return null;

  const { heldLength, ...whole } = seg;
  const { audio: _a, audioDuration: _d, audioStart: _s, subtitleFile: _f, ...picture } = whole;
  const cut = seg.trimIn + at * speedOf(seg);
  const segments = [...timeline.segments];
  segments.splice(
    i,
    1,
    { ...whole, trimOut: cut, fadeIntoNext: 0 },
    { ...picture, id: newId(), audioOffset: 0, trimIn: cut, cont: true, ...(heldLength !== undefined ? { heldLength: Math.max(0, heldLength - at) } : {}) },
  );
  const next = { ...timeline, segments };
  const place = <T extends Anchored>(x: T) => (x.segmentId === seg.id ? anchorCue(next, x, start + x.start, start + x.end) : x);
  const rest = segments[i + 1].id;
  const overlays = timeline.overlays?.flatMap((o) => {
    if (o.segmentId !== seg.id || o.end <= at) return [o];
    if (o.start >= at) return [{ ...o, segmentId: rest, start: o.start - at, end: o.end - at }];
    const further = o.kind === "video" ? { trimIn: (o.trimIn ?? 0) + at - o.start } : {};
    return [{ ...o, end: at, animOut: undefined }, { ...o, ...further, id: newId(), segmentId: rest, start: 0, end: o.end - at, animIn: undefined }];
  });
  return { ...next, subtitles: timeline.subtitles.map(place), texts: timeline.texts.map(place), ...(overlays ? { overlays } : {}) };
}

/** Removes a clip. A piece of a split clip leaves its narration and subtitles with the pieces that stay. */
export function removeClip(timeline: TimelineData, id: string): TimelineData {
  const segs = timeline.segments;
  const i = segs.findIndex((s) => s.id === id);
  if (i < 0) return timeline;
  if (timeline.overlays) timeline = { ...timeline, overlays: timeline.overlays.filter((o) => o.segmentId !== id) };
  const { placed } = layout(timeline);
  let first = i;
  while (first > 0 && !segs[first].audio) first--;
  if (!segs[first].audio || runEnd(segs, first) < i) first = i;
  const owner = segs[first];
  const last = runEnd(segs, first);
  const segments = segs.filter((s) => s.id !== id);
  const texts = timeline.texts.filter((x) => x.segmentId !== id);
  if (!owner.audio || first === last) return { ...timeline, segments, texts, subtitles: timeline.subtitles.filter((c) => c.segmentId !== id) };

  let speaker = owner.id;
  if (first === i) {
    const { audio, audioDuration, audioStart, subtitleFile, volume, muted } = owner;
    const next = segs.findIndex((s, j) => j > i && isPieceOf(s, owner));
    const heir = segs[next];
    speaker = heir.id;
    segments[next - 1] = {
      ...heir,
      cont: owner.cont,
      audio,
      audioDuration,
      ...(audioStart !== undefined ? { audioStart } : {}),
      audioOffset: Math.max(0, +(owner.audioOffset - (placed[next].start - placed[i].start)).toFixed(3)),
      subtitleFile,
      volume,
      muted,
    };
  }
  const next = { ...timeline, segments, texts };
  const shift = narrationStart(layout(next).placed.find((p) => p.seg.id === speaker)!) - narrationStart(placed[first]);
  const run = new Map(placed.slice(first, last + 1).map((p) => [p.seg.id, p.start]));
  const subtitles = timeline.subtitles.map((c) => {
    const from = run.get(c.segmentId);
    return from === undefined ? c : followVoice(next, c, from + c.start + shift, from + c.end + shift);
  });
  return { ...next, subtitles };
}

/** The subtitles of a clip's narration, read again from its file, over the pieces it plays on. */
export function withVoiceCues(timeline: TimelineData, id: string, timed: TimedText[]): TimelineData {
  const i = timeline.segments.findIndex((s) => s.id === id);
  if (i < 0) return timeline;
  const last = runEnd(timeline.segments, i);
  const ids = new Set(timeline.segments.slice(i, last + 1).map((s) => s.id));
  const start = layout(timeline).placed[i].start;
  let cues = cuesFromSegmentFile(timeline.segments[i], timed);
  if (last > i) cues = cues.map((c) => anchorCue(timeline, c, start + c.start, start + c.end));
  return { ...timeline, subtitles: [...timeline.subtitles.filter((c) => c.track || !ids.has(c.segmentId)), ...cues] };
}

/** `time`, or the nearest target within `tolerance` of it. */
export function snapTime(time: number, targets: number[], tolerance: number): number {
  let best = time;
  let reach = tolerance;
  for (const x of targets) {
    if (Math.abs(x - time) <= reach) {
      reach = Math.abs(x - time);
      best = x;
    }
  }
  return best;
}

const EDGE_ZONE = 48;
const EDGE_MAX_STEP = 24;

/** Pixels to scroll this frame while dragging at `x`: faster the closer to the `left` or `right` edge, 0 away from them. */
export function edgeScrollStep(x: number, left: number, right: number): number {
  const near = (depth: number) => Math.ceil(EDGE_MAX_STEP * Math.min(1, depth / EDGE_ZONE));
  if (x < left + EDGE_ZONE) return -near(left + EDGE_ZONE - x);
  if (x > right - EDGE_ZONE) return near(x - right + EDGE_ZONE);
  return 0;
}

/** A drag distance adjusted so that whichever of the item's `edges` comes closest to a target lands on it. */
export function snapShift(dt: number, edges: number[], targets: number[], tolerance: number): number {
  let best = dt;
  let reach = tolerance;
  for (const edge of edges) {
    for (const x of targets) {
      const off = Math.abs(x - edge - dt);
      if (off <= reach) {
        reach = off;
        best = x - edge;
      }
    }
  }
  return best;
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
      if (!p || laneOff(timeline, x.kind === "credit" ? "credit" : `text:${x.track ?? 0}`)) return null;
      return { ...x, globalStart: p.start + x.start, globalEnd: p.start + Math.min(x.end, p.length) };
    })
    .filter((x): x is PlacedText => !!x)
    .sort((a, b) => a.globalStart - b.globalStart);
}

export interface PlacedOverlay extends Overlay {
  globalStart: number;
  globalEnd: number;
}

/** The overlays that show, in layer order, at their times on the timeline; one trimmed away entirely is left out. `withHidden`: the timeline lane and the panel also list a hidden one, so it can be shown again. */
export function placedOverlays(timeline: TimelineData, placed: PlacedSegment[], withHidden = false): PlacedOverlay[] {
  const bySegment = new Map(placed.map((p) => [p.seg.id, p]));
  const rows = orderedRows(timeline);
  const height = (o: Overlay) => -rows.indexOf(`video:${o.track ?? 0}`);
  return (timeline.overlays ?? []).flatMap((o) => {
    const p = bySegment.get(o.segmentId);
    if (!p || (o.hidden && !withHidden) || p.length - o.start < 0.05 || laneOff(timeline, `video:${o.track ?? 0}`)) return [];
    const runsOut = o.kind === "video" && o.videoDuration ? o.start + o.videoDuration - (o.trimIn ?? 0) : Infinity;
    // A trimmed or split-off clip begins later in the leg's trace.
    const card = o.card ? { card: { ...o.card, clipStart: o.card.clipStart + p.seg.trimIn, speed: speedOf(p.seg) } } : {};
    return [{ ...o, ...card, globalStart: p.start + o.start, globalEnd: p.start + Math.min(o.end, p.length, runsOut) }];
  }).sort((a, b) => height(a) - height(b)); // a track higher up the timeline is drawn over a lower one
}

export function placedCues(timeline: TimelineData, placed: PlacedSegment[]): PlacedCue[] {
  const bySegment = new Map(placed.map((p) => [p.seg.id, p]));
  return timeline.subtitles
    .map((c) => {
      const p = bySegment.get(c.segmentId);
      if (!p || laneOff(timeline, `subtitle:${c.track ?? 0}`)) return null;
      return { ...c, globalStart: p.start + c.start, globalEnd: p.start + Math.min(c.end, p.length) };
    })
    .filter((c): c is PlacedCue => !!c)
    .sort((a, b) => a.globalStart - b.globalStart);
}

export function segmentAt(placed: PlacedSegment[], t: number): PlacedSegment | null {
  if (!placed.length) return null;
  for (const p of placed) if (t < p.start + p.length) return p;
  return placed[placed.length - 1];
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
  const name = baseName(sourceOf(seg)).replace(/^\d+_/, "");
  // The sub course's clips (in .navivi/sub_course/) come after the whole main course, in their own order.
  const n = Number(/_(\d+)(?:_|\.)/.exec(name)?.[1] ?? 0) + (/[\\/]sub_course[\\/]/.test(sourceOf(seg)) ? 1e4 : 0);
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
  return { ...cue, segmentId: p.seg.id, ...clampToSegment(p, globalStart, globalEnd) };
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
  const voiceOff = laneOff(timeline, "voice");
  const footageOff = laneOff(timeline, "clips:sound");
  const sounds = (timeline.sounds ?? []).filter((s) => s.start < total && !laneOff(timeline, soundLane(s)));
  return {
    project_name: projectName,
    ...(sounds.length ? { sounds: sounds.map((s) => ({ path: s.path, start: s.start, trimIn: s.trimIn, length: s.length, volume: s.volume })) } : {}),
    total_duration_seconds: total,
    video_tracks: timeline.segments.map((s, i) => ({
      order: i,
      clip_name: s.label,
      ...(s.scene ? { scene: s.scene } : {}),
      file_path: s.video,
      ...(laneOff(timeline, "clips") ? { blank: true } : {}),
      // A free narration goes in unlinked_audio instead, at its own time.
      audio_path: placed[i].free ? null : (s.audio ?? null),
      audio_offset: placed[i].free ? 0 : s.audioOffset,
      subtitle_path: s.subtitleFile ?? null,
      extra_audio_path: (!footageOff && s.extraAudio) || null,
      extra_audio_volume: !footageOff && s.extraAudio ? (s.extraVolume ?? DEFAULT_EXTRA_VOLUME) : null,
      trim_in: s.trimIn,
      trim_out: s.trimOut < s.videoDuration - 0.01 ? s.trimOut : null,
      ...(speedOf(s) !== 1 ? { speed: speedOf(s) } : {}),
      // The export makes each clip exactly as long as the preview plays it.
      duration: placed[i].length,
      // The outro's content starts below its title box: a taller (shorter) box pushes it down (up) at export.
      ...contentShift(timeline, s),
      volume: s.volume,
      muted: s.muted || (voiceOff && !!s.audio),
      fade_into_next_seconds: s.fadeIntoNext,
    })),
    unlinked_audio: placed
      .filter((p) => p.free && !p.seg.muted && !voiceOff)
      .map((p) => ({ path: p.seg.audio!, start: +narrationStart(p).toFixed(3), volume: p.seg.volume })),
    subtitles: cues,
    ...(timeline.overlays?.length
      ? {
          overlays: placedOverlays(timeline, placed).map((o) => ({
            ...(o.kind === "video" ? { kind: o.kind, trimIn: o.trimIn ?? 0 } : {}),
            ...(o.kind === "card" ? { kind: o.kind, card: o.card, frame: CARD_FRAME } : {}),
            path: o.path,
            start: o.globalStart,
            end: o.globalEnd,
            x: o.x,
            y: o.y,
            width: o.width,
            height: o.height,
            ...(o.opacity !== undefined && o.opacity < 1 ? { opacity: o.opacity } : {}),
            ...(o.animIn ? { animIn: o.animIn } : {}),
            ...(o.animOut ? { animOut: o.animOut } : {}),
          })),
        }
      : {}),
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
    music: timeline.music && !laneOff(timeline, "music") ? { path: timeline.music.path, volume: timeline.music.volume, ...(timeline.music.parts ? { parts: timeline.music.parts.map(({ start, end, volume }) => ({ start, end, volume })) } : {}), ...(timeline.music.duck ? { duck: true } : {}) } : null,
    // Written even when false: a saved timeline without the flag is from before it existed (timelineFromEditorState).
    editor: { version: EDITOR_VERSION, ...timeline, customized: !!timeline.customized },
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
    ...(Array.isArray(e.overlays) && e.overlays.length ? { overlays: e.overlays } : {}),
    ...soundFields({ sounds: Array.isArray(e.sounds) ? e.sounds : undefined, layers: e.layers && typeof e.layers === "object" ? e.layers : undefined, rows: Array.isArray(e.rows) ? e.rows : undefined, hidden: Array.isArray(e.hidden) ? e.hidden : undefined, off: Array.isArray(e.off) ? e.off : undefined }),
    // A timeline saved before the flag existed is the user's if they had trimmed something.
    ...((e.customized ?? e.segments.some((s: Segment) => s.trimIn > 0.01 || s.trimOut < s.videoDuration - 0.01 || speedOf(s) !== 1)) ? { customized: true } : {}),
    ...(Array.isArray(e.removed) && e.removed.length ? { removed: e.removed } : {}),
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

/** After the pipeline rebuilt timeline.json, keeps what the user set in the editor: subtitle and
 * text looks, hand-added text items, clip volume/mute and the music bed. Clips match by file, then name. */
export function carryOverLooks(prev: TimelineData, next: TimelineData): TimelineData {
  if (!prev.segments.length || !next.segments.length) return next;
  const oldFor = new Map<string, Segment>();
  const rendered = prev.segments.filter((o) => !o.own);
  for (const s of next.segments) {
    const old = rendered.find((o) => sourceOf(o) === s.video) ?? rendered.find((o) => o.label === s.label);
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

  const newFor = new Map([...oldFor].map(([id, old]) => [old.id, id]));
  // The new render's cards, with the team's look; the old cards of a leg are the render's to make again.
  const hand = prev.overlays?.flatMap((o) => (!o.card && newFor.has(o.segmentId) ? [{ ...o, segmentId: newFor.get(o.segmentId)! }] : []));
  const overlays = [...(hand ?? []), ...carryCards(prev.overlays, next.overlays?.filter((o) => o.card) ?? [])];

  return { ...next, segments, subtitles, texts, music: next.music ?? prev.music, ...soundFields(prev), ...(overlays?.length ? { overlays } : {}) };
}

// ── Edits across a re-render ─────────────────────────────────────────────────

// shortcut: a generated clip is known by its file name without the stop number (numbers shift when stops are added),
// so renaming a stop makes its clips new ones. Have Python write the waypoint id per track if that matters.
export const clipKey = (video: string) =>
  (/[\\/]sub_course[\\/]/.test(video) ? "sub:" : "") + stem(video).replace(/(_subtitled|_padded)+$/, "").replace(/^(0[24]_[a-z]+)_\d+/, "$1");

// clipKey, except for clips of same-named stops, which only their numbered file name tells apart.
export function keyer(clips: Pick<Segment, "video" | "replacedFrom">[]): (video: string) => string {
  const files = new Map<string, Set<string>>();
  for (const s of clips) files.set(clipKey(sourceOf(s)), (files.get(clipKey(sourceOf(s))) ?? new Set()).add(stem(sourceOf(s))));
  return (video) => ((files.get(clipKey(video))?.size ?? 0) > 1 ? stem(video) : clipKey(video));
}

/** Marks a change made in the editor: from now on a render merges into this timeline instead of replacing it. */
export function userEdit(before: TimelineData, after: TimelineData): TimelineData {
  const rendered = before.segments.filter((s) => !s.own);
  const key = keyer(rendered);
  const kept = new Set(after.segments.filter((s) => !s.own).map((s) => key(sourceOf(s))));
  const gone = rendered.map((s) => key(sourceOf(s))).filter((k) => !kept.has(k));
  const removed = [...new Set([...(after.removed ?? []), ...gone])].filter((k) => !kept.has(k));
  return { ...after, customized: true, removed };
}

/** The user's timeline with a new render's files put into it. Order, trims, deletions and added clips stay theirs;
 * a clip's subtitles and texts stay theirs until the render makes different ones for it. */
export function mergeRender(prev: TimelineData, next: TimelineData): TimelineData {
  const fresh = new Map<string, Segment>();
  const key = keyer(next.segments);
  for (const s of next.segments) fresh.set(key(s.video), s);
  const own = (s: Segment) => s.own || (!s.gen && !s.replacedFrom && !fresh.has(key(s.video)) && /[\\/]custom[\\/]/.test(s.video));
  const known = new Set(prev.segments.filter((s) => !s.own).map((s) => key(sourceOf(s))));
  const removed = new Set(prev.removed ?? []);

  const segments: Segment[] = [];
  const subtitles: SubtitleCue[] = [];
  const texts: TextClip[] = [];
  const looks = carryOverLooks(prev, next);
  // A split or duplicated clip is several clips of one file: only the one that had the narration gets the new one.
  const voiced = new Set(prev.segments.filter((s) => !s.own && s.audio).map((s) => key(sourceOf(s))));
  const revoiced: string[] = [];
  const take =(from: TimelineData, fromId: string, toId: string) => {
    for (const c of from.subtitles) if (c.segmentId === fromId) subtitles.push({ ...c, segmentId: toId });
    for (const x of from.texts) if (x.segmentId === fromId) texts.push({ ...x, segmentId: toId });
  };

  for (const old of prev.segments) {
    const made = old.own ? undefined : fresh.get(key(sourceOf(old)));
    if (!made) {
      if (!own(old)) continue; // its stop is gone from the map
      segments.push(old);
      take(prev, old.id, old.id);
      continue;
    }
    // A timeline saved before `gen` existed has nothing to compare: its subtitles count as the user's.
    const same = old.gen === undefined || old.gen === made.gen;
    const k = key(sourceOf(old));
    const speaks = !!old.audio || !voiced.has(k);
    voiced.add(k);
    const pending = { state: made.state, voice: made.voice };
    const narration = speaks
      ? {
          ...pending,
          audio: made.audio,
          audioDuration: made.audioDuration,
          audioOffset: same ? old.audioOffset : made.audioOffset,
          subtitleFile: made.subtitleFile,
          scene: made.scene,
          gen: made.gen,
        }
      : { ...pending, scene: made.scene, gen: made.gen };
    if (old.replacedFrom) segments.push({ ...old, ...narration, replacedFrom: made.video });
    else {
      const untrimmed = old.trimOut >= old.videoDuration - 0.01;
      const trimOut = untrimmed ? made.videoDuration : Math.min(old.trimOut, made.videoDuration);
      segments.push({
        ...old,
        ...narration,
        video: made.video,
        videoDuration: made.videoDuration,
        trimIn: Math.min(old.trimIn, Math.max(0, trimOut - MIN_SEGMENT)),
        trimOut,
        extraAudio: made.extraAudio,
      });
    }
    if (same) take(prev, old.id, old.id);
    else if (speaks) {
      take(looks, made.id, old.id);
      revoiced.push(old.id);
    } else texts.push(...prev.texts.filter((x) => x.segmentId === old.id && !x.kind));
    // Only the first subtitle track is the narration's.
    if (!same) subtitles.push(...prev.subtitles.filter((c) => c.segmentId === old.id && c.track));
    if (old.replacedFrom) for (const x of texts) if (x.segmentId === old.id) x.burned_in = false;
  }

  let after: string | undefined;
  for (const made of next.segments) {
    const k = key(made.video);
    if (!known.has(k) && !removed.has(k)) {
      const at = after === undefined ? 0 : segments.map((s) => (s.own ? null : key(sourceOf(s)))).lastIndexOf(after) + 1;
      segments.splice(at, 0, made);
      take(next, made.id, made.id);
    }
    if (!removed.has(k)) after = k;
  }

  const kept = new Set(segments.map((s) => s.id));
  const mine = new Map<string, string>(); // the render's clip id -> the user's clip of it
  for (const old of prev.segments) {
    const made = old.own ? undefined : fresh.get(key(sourceOf(old)));
    if (made && !mine.has(made.id)) mine.set(made.id, old.id);
  }
  const cards = (looks.overlays ?? []).filter((o) => o.card).map((o) => ({ ...o, segmentId: mine.get(o.segmentId) ?? o.segmentId }));
  const overlays = [...(prev.overlays ?? []).filter((o) => !o.card), ...cards].filter((o) => kept.has(o.segmentId));
  const merged = { segments, subtitles, texts, music: prev.music, ...soundFields(prev), customized: true, removed: [...removed], ...(overlays?.length ? { overlays } : {}) };
  if (!revoiced.length) return merged;
  // The render times a clip's subtitles and texts over the whole clip; a split one shows them on the piece they fall in.
  const { placed } = layout(merged);
  const starts = new Map(placed.flatMap((p, i) => (revoiced.includes(p.seg.id) && runEnd(segments, i) > i ? [[p.seg.id, p.start] as const] : [])));
  const place = <T extends Anchored>(x: T) => {
    const from = starts.get(x.segmentId);
    return from === undefined ? x : anchorCue(merged, x, from + x.start, from + x.end);
  };
  return { ...merged, subtitles: subtitles.map((c) => (c.track ? c : place(c))), texts: texts.map(place) };
}

type Timed = { start: number; end: number };
const near = (a: Timed, b: Timed) => Math.abs(a.start - b.start) < 0.05 && Math.abs(a.end - b.end) < 0.05;

/** A clip's own subtitles at the times of its real voice; null when the new ones are to be taken as they are. */
function retimedCues(mine: SubtitleCue[], was: TimedText[], now: SubtitleCue[]): SubtitleCue[] | null {
  const words = (cues: { text: string }[]) => cues.map((c) => c.text).join("").replace(/\s/g, "");
  if (words(was) !== words(now)) return null;
  const paired = was.length === now.length;
  if (!paired && mine.length === was.length && mine.every((c, i) => near(c, was[i]) && c.text === was[i].text)) return null;
  const scale = was.length && now.length ? now[now.length - 1].end / was[was.length - 1].end : 1;
  return mine.map((c) => {
    const i = paired ? was.findIndex((w) => near(w, c)) : -1;
    return i >= 0 ? { ...c, start: now[i].start, end: now[i].end } : { ...c, start: c.start * scale, end: c.end * scale };
  });
}

/** The same for the titles the render makes: the user's words and look, the new times. */
function retimedTitles(mine: TextClip[], was: any[], now: TextClip[], length: number): TextClip[] | null {
  const words = (x: any) => JSON.stringify([x.kind, x.title?.text ?? "", x.subtitle?.text ?? "", x.kicker?.text ?? ""]);
  if (was.length !== now.length || was.some((x, i) => words(x) !== words(now[i]))) return null;
  return mine.map((x) => {
    const i = was.findIndex((w) => w.kind === x.kind && near({ start: Number(w.start) || 0, end: Math.min(length, Number(w.end) || length) }, x));
    return i < 0 ? x : { ...x, start: now[i].start, end: now[i].end, picture: now[i].picture };
  });
}

/** Puts a draft (services/draft_timeline.py) into the timeline while its parts are being made. Not an edit: nothing is
 * marked as the user's, and what they changed on a clip outlives the change from a guessed length to the real one. */
export function mergeDraft(prev: TimelineData, next: TimelineData): TimelineData {
  if (!next.segments.length) return prev;
  const key = keyer(next.segments);
  // A walk is one clip until its plan cuts it at a stop-by: deleted before, its later pieces are not new clips.
  const walkOf = (k: string) => k.replace(/_cont\d+$/, "");
  const shown = new Set(prev.segments.filter((s) => !s.own).map((s) => walkOf(key(sourceOf(s)))));
  const gone = next.segments.map((s) => key(s.video)).filter((k) => walkOf(k) !== k && !shown.has(walkOf(k)) && prev.removed?.includes(walkOf(k)) && !prev.removed.includes(k));
  const removed = gone.length ? [...prev.removed!, ...gone] : prev.removed;
  const order = next.segments.map((s) => key(s.video));
  const placeOf = (s: Segment) => (s.own ? -1 : order.indexOf(key(sourceOf(s))));
  const merged = mergeRender({ ...prev, removed }, next);
  let { segments, subtitles, texts } = merged;
  if (!prev.customized) segments = [...segments].sort((a, b) => placeOf(a) - placeOf(b));

  for (const old of prev.segments) {
    const made = next.segments[placeOf(old)];
    if (!made) continue;
    const whole = prev.segments.filter((s) => placeOf(s) === placeOf(old)).length === 1;
    if (whole && (old.state || old.voice) && old.replacedFrom && old.heldLength) {
      const length = segmentLength(made);
      const filled = old.trimOut - old.trimIn >= old.heldLength - 0.01;
      const trimOut = filled ? Math.min(old.videoDuration, old.trimIn + length) : old.trimOut;
      segments = segments.map((s) => (s.id === old.id ? { ...s, heldLength: length, trimOut } : s));
    }
    if (!old.gen || old.gen === made.gen) continue;
    const [wasOffset, wasCues, wasTexts] = JSON.parse(old.gen);
    const mineOf = <T extends { segmentId: string }>(list: T[], id: string, generated: (x: T) => boolean) => list.filter((x) => x.segmentId === id && generated(x));
    const spoken = (c: SubtitleCue) => !c.track;
    const drawn = (x: TextClip) => !!x.kind;
    const own = mineOf(prev.subtitles, old.id, spoken);
    const unchanged = JSON.stringify(wasCues ?? []) === JSON.stringify(JSON.parse(made.gen ?? "[]")[1] ?? []);
    const cues = whole ? retimedCues(own, wasCues ?? [], mineOf(next.subtitles, made.id, spoken)) : unchanged ? own : null;
    if (cues) subtitles = [...subtitles.filter((c) => c.segmentId !== old.id || !spoken(c)), ...cues];
    // The user's own place for the voice, which those subtitles are at.
    if (cues && (wasOffset ?? 0) === (JSON.parse(made.gen ?? "[]")[0] ?? 0)) segments = segments.map((s) => (s.id === old.id ? { ...s, audioOffset: old.audioOffset } : s));
    const titles = whole && retimedTitles(mineOf(prev.texts, old.id, drawn), (wasTexts ?? []).filter((x: any) => x.kind), mineOf(next.texts, made.id, drawn), segmentLength(old));
    if (titles) texts = [...texts.filter((x) => x.segmentId !== old.id || !drawn(x)), ...titles];
  }

  // What has a time of its own goes along with the clip under it.
  const before = layout(prev).placed;
  const now = new Map(layout({ ...merged, segments }).placed.map((p) => [p.seg.id, p.start]));
  const moved = (p?: PlacedSegment | null) => (p && now.has(p.seg.id) ? now.get(p.seg.id)! - p.start : 0);
  segments = segments.map((s) => {
    const made = next.segments[placeOf(s)];
    const p = before.find((x) => x.seg.id === s.id);
    if (!made || !p) return s;
    const { audioStart, voiceStart } = p.seg;
    // Saved before `voiceStart` was kept: whether the user linked the voice to its clip is not known, so it stays.
    const unknown = prev.customized && !!p.seg.audio && voiceStart === undefined;
    const at = audioStart === voiceStart && !unknown ? made.audioStart : audioStart === undefined ? undefined : +(audioStart + moved(p)).toFixed(3);
    return { ...s, audioStart: s.audio ? at : undefined, voiceStart: made.voiceStart };
  });
  const sounds = prev.sounds?.map((s) => ({ ...s, start: +(s.start + moved(segmentAt(before, s.start))).toFixed(3) }));
  const out: TimelineData = { ...merged, segments, subtitles, texts, ...(sounds ? { sounds } : {}), customized: prev.customized, removed };
  const same = (k: keyof TimelineData) => {
    const text = (t: TimelineData) => JSON.stringify(t[k], (name, value) => (name === "id" ? undefined : value));
    return text(out) === text(prev);
  };
  return (Object.keys({ ...prev, ...out }) as (keyof TimelineData)[]).every(same) ? prev : out;
}

/** What the editor shows after the pipeline rebuilt timeline.json. */
export const afterRender = (prev: TimelineData, next: TimelineData): TimelineData =>
  prev.customized ? mergeRender(prev, next) : carryOverLooks(prev, next);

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
  const overlays: Overlay[] = [];
  for (const t of tracks) {
    if (!t.file_path || t.type === "static_popup") continue;
    let audio: string | undefined = t.audio_path || undefined;
    if (!audio && t.clip_id && startOf.has(t.clip_id)) {
      audio = voices.find((v) => Math.abs((v.startTime ?? 0) - startOf.get(t.clip_id)) < 0.05)?.source;
    }
    const state = t.state === "estimated" || t.state === "live" ? t.state : undefined;
    const videoDuration = state ? Number(t.video_duration) : await probe(t.file_path, "video");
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
      ...(Number(t.speed) > 0 && Number(t.speed) !== 1 ? { speed: Number(t.speed) } : {}),
      audio,
      audioDuration,
      audioOffset: Number(t.audio_offset) || 0,
      // The overview voice that starts on the intro: a free narration at its own time.
      ...(audio && typeof t.audio_start === "number" ? { audioStart: t.audio_start, voiceStart: t.audio_start } : {}),
      ...(state ? { state } : {}),
      ...(t.voice === "estimated" ? { voice: "estimated" as const } : {}),
      subtitleFile: t.subtitle_path || undefined,
      extraAudio: t.extra_audio_path || undefined,
      extraVolume: typeof t.extra_audio_volume === "number" ? t.extra_audio_volume : undefined,
      volume: typeof t.volume === "number" ? t.volume : 1,
      muted: !!t.muted,
      fadeIntoNext: Number(t.fade_into_next_seconds) || 0,
      gen: JSON.stringify([t.audio_offset, t.subtitles, t.texts, audioDuration]),
    });
    // The pipeline's cues, already relative to the clip.
    const seg = segments[segments.length - 1];
    const limit = segmentLength(seg);
    for (const c of Array.isArray(t.subtitles) ? t.subtitles : []) {
      const start = Math.min(Number(c.start) || 0, Math.max(0, limit - MIN_CUE));
      const end = Math.min(limit, Number(c.end) || 0);
      if (c.text && end - start >= 0.05) subtitles.push({ id: newId(), segmentId: seg.id, start, end, text: String(c.text) });
    }
    // A clean leg's cards: one overlay each on this entry, timed in the leg's trace from `clip_start`.
    for (const c of Array.isArray(t.cards) ? t.cards : []) overlays.push(cardOverlay(c, seg.id, Number(t.clip_start) || 0, limit, newId()));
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
  return { ...emptyTimeline(), segments, subtitles, texts, ...(overlays.length ? { overlays } : {}) };
}
