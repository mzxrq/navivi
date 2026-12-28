import type { ProjectSettings, TextStyle } from "../../types";
import { type CardRef, CARD_FRAME, cardOverlay, carryCards } from "./cards";
import { removeClips, removeSound, withNewVoice } from "./audio";
import { fromOldTimeline } from "./oldTimeline";
import type { Transition } from "./transitions";
import { type Keys, type Prop, shifted } from "./keyframes";
import { textAnchor, volumeKeys } from "./keyed";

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
  // At least this long: the last picture is held until then.
  heldLength?: number;
  // The user set its length: a linked voice no longer makes it longer.
  ownLength?: true;
  // The length of the transition into the next clip, 0 = none, and its kind: absent = a fade.
  fadeIntoNext: number;
  transition?: Transition;
  // What the render produced for this clip (narration, subtitles, texts): a different value after a re-render means new ones.
  gen?: string;
  // The name of the voice file the render made for it, wherever that voice is now.
  voiceFile?: string;
  // The generated file this clip stands for after its footage was replaced; a re-render matches on it (sourceOf).
  replacedFrom?: string;
  // Put in from the media panel: never matched to a generated clip, even when it plays the same file.
  own?: boolean;
  // The rest of the clip before it, after a split.
  cont?: boolean;
  // A drafted clip whose file is not there yet: its length is a guess, or its live plan's (a walk plays from that).
  state?: "estimated" | "live";
  // Its narration is not there yet: no sound for it, and the clip's length is a guess.
  voice?: "estimated";
}

/** No file to play yet. */
export const isPending = (s: Segment) => !!s.state && !s.replacedFrom && !s.own;

// The file that says which clip this is (its stop, its leg): not the footage it plays once that was replaced.
export const sourceOf = <T extends { video?: string; replacedFrom?: string }>(s: T) => s.replacedFrom ?? s.video ?? "";

export interface SubtitleCue {
  id: string;
  // On a clip (seconds from its start), or on a voice (a sound's id; seconds of its file, so cutting it never retimes them).
  segmentId?: string;
  voice?: string;
  start: number;
  end: number;
  text: string;
  track?: number;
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
  // Position is the distance from where the settings above put it (keyed.ts); `rest`: without keyframes.
  keys?: Keys;
  rest?: Partial<Record<Prop, number[]>>;
}

export type TextAnimation = "pop" | "fade" | "none";

// The look a text item can share with others of its kind ("Apply to all").
export const TEXT_LOOK_KEYS = ["position", "margin_v", "align", "margin_h", "animation"] as const;

export type OverlayAnim = "fade" | "slide" | "pop";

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
  rotation?: number; // degrees, about its middle
  fullWidth?: number; // the width that is 100%, once it was resized; a card's is `card.drawn`
  keys?: Keys;
  // What a banner or text picture was drawn from, to draw it again after an edit (overlayPicture.ts).
  items?: unknown[];
}

/** An overlay's new `start` when its left edge is dragged there; a video's source is trimmed with it. */
export function overlayStartAt(o: Pick<Overlay, "kind" | "start" | "trimIn" | "keys">, start: number): Partial<Overlay> {
  const trimIn = o.trimIn ?? 0;
  const at = o.kind === "video" ? Math.max(start, o.start - trimIn) : start;
  return { start: at, ...(o.kind === "video" ? { trimIn: trimIn + at - o.start } : {}), ...(o.keys ? { keys: shifted(o.keys, o.start - at) } : {}) };
}

// Python's tuning.CARD_ANIM_SECONDS.
export const OVERLAY_ANIM_SECONDS = 0.5;

/** An overlay's opacity and top (Pop is in `overlayLook`) `t` seconds after it appears, when it is up for `length`: vdoexporter.banner_anim. */
export function overlayFrame(o: Pick<Overlay, "y" | "height" | "opacity" | "animIn" | "animOut">, t: number, length: number) {
  const took = Math.min(OVERLAY_ANIM_SECONDS, length / 2);
  const beyond = o.y + o.height / 2 < 540 ? -o.height : 1080;
  let opacity = o.opacity ?? 1;
  let y = o.y;
  for (const [how, since] of [[o.animIn, t], [o.animOut, length - t]] as const) {
    if (!how || how === "pop") continue;
    const done = Math.min(1, Math.max(0, since / took));
    opacity *= done;
    if (how === "slide") y += (beyond - o.y) * (1 - done);
  }
  return { opacity, y };
}

/** An audio object: a narration, a video's own sound, a song or a file the user added. */
/** One sentence of a voice, at its seconds of the file. `pieces`: which of its recorded pieces it is in (voice_pieces.py). */
export interface Sentence {
  text: string;
  start: number;
  end: number;
  pieces?: number[];
}

export interface Sound {
  id: string;
  path: string;
  label: string;
  track: number; // below 0: the voice lane, or the songs' own
  start?: number; // on the timeline; absent while it is linked
  link?: { clip: string; at: number }; // `at`: seconds from the clip's start, may be negative
  trimIn: number;
  length: number;
  duration: number; // the file's own length
  volume: number;
  muted?: boolean;
  fadeIn?: number; // seconds; on every part of a voice, heard at its very start and end (`fadesOf`)
  fadeOut?: number;
  clean?: true; // with noise reduction: its cleaned copy plays (`cleanAudio.ts`)
  speed?: number;
  role?: "voice" | "clip" | "music"; // absent: added by the user
  toEnd?: true; // a song that plays to the end of the video, however long that gets
  keys?: Keys; // only `volume`; their time is seconds of the file (of a song, on past its end), so a cut or a move leaves them on what is heard
  duck?: boolean; // a song that dips under the narration on export
  credit?: string;
  follows?: true; // a clip's own sound: trimIn, length and speed are its picture's
  subtitleFile?: string;
  voiceStart?: number; // where the render started an unlinked voice's file, until the user links it
  sentences?: Sentence[]; // all of its file's, on every part of a voice
  group?: string; // of a part cut out of a voice to move it: that voice's `id`
  shift?: number; // seconds from its own place in the voice
  only?: true; // one sentence copied out of a voice: it does not get the script's new ones
}

/** A sound where it plays, a following one with its clip's cut. */
export interface PlacedSound extends Sound {
  globalStart: number;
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

export const soundLane = (s: Pick<Sound, "track" | "role">) => (isSong(s) ? "music" : s.track < 0 ? "voice" : `audio:${s.track}`);

export const showTrack = (t: TimelineData, key: string): TimelineData =>
  isDeleted(t, key) ? { ...t, hidden: t.hidden!.filter((k) => k !== key) } : t;

/** How many things deleting the track takes off the video. */
export function trackItemCount(t: TimelineData, key: string): number {
  if (key === "clips") return t.segments.length;
  if (key === "music" || key === "voice") return (t.sounds ?? []).filter((s) => soundLane(s) === key).length;
  if (key === "credit") return t.texts.filter((x) => x.kind === "credit").length;
  const [kind, n] = key.split(":");
  return layerItemCount(t, kind as LayerKind, +n);
}

/** `t` without the track: the video track loses its clips and the audio linked to them, another built-in track is switched off, an added one is removed. */
export function removeTrack(t: TimelineData, key: string): TimelineData {
  if (key === "clips") return removeClips(t, t.segments.map((s) => s.id), "delete");
  if (BUILT_IN.includes(key)) return isDeleted(t, key) ? t : { ...turnedOn(t, key), hidden: [...(t.hidden ?? []), key] };
  const [kind, n] = key.split(":");
  const voices = kind === "audio" ? (t.sounds ?? []).filter((s) => isVoice(s) && s.track === +n) : [];
  return removeLayer(voices.reduce((x, s) => removeSound(x, s.id), t), kind as LayerKind, +n, true) ?? t;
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

/** The first audio layer, from `track` on (-1: the voice lane), with nothing playing then. */
export function freeTrack(t: TimelineData, start: number, length: number, track = 0): number {
  const taken = new Set(placedSounds(t, layout(t).placed).filter((s) => !isSong(s) && s.globalStart < start + length - 0.001 && s.globalStart + s.length > start + 0.001).map((s) => Math.max(-1, s.track)));
  while (taken.has(track)) track++;
  return track;
}

/** The songs of a project from before 2026-12-25, which had one, cut into parts with a volume each. */
export function songsFromBed({ parts, volume, duration = 0, ...bed }: MusicBed): Sound[] {
  const whole = { start: 0, end: duration, volume };
  return (parts ?? [whole]).map((x, i, all) => ({
    ...bed, id: newId(), track: -2, role: "music" as const, start: x.start, trimIn: +(duration ? x.start % duration : x.start).toFixed(3), length: +(x.end - x.start).toFixed(3), duration,
    volume: x.volume || volume, ...(x.volume ? {} : { muted: true }), ...(i === all.length - 1 ? { toEnd: true as const } : {}),
  }));
}

/** `t` with its old music as songs. */
export function withSongs<T extends { sounds?: Sound[]; music?: MusicBed | null }>({ music, ...t }: T): Omit<T, "music"> {
  return music?.path ? { ...t, sounds: [...(t.sounds ?? []), ...songsFromBed(music)] } : t;
}

const soundFields = (t: Pick<TimelineData, "sounds" | "layers" | "rows" | "hidden" | "off">) => ({
  ...(t.sounds?.length ? { sounds: t.sounds } : {}),
  ...(t.hidden?.length ? { hidden: t.hidden } : {}),
  ...(t.off?.length ? { off: t.off } : {}),
  ...(t.layers ? { layers: t.layers } : {}),
  ...(t.rows ? { rows: t.rows } : {}),
});

/** The music of a project from before 2026-12-25. */
export interface MusicBed {
  parts?: { id?: string; start: number; end: number; volume: number }[]; // none: the whole video at `volume`
  path: string;
  label: string;
  duration?: number;
  volume: number;
  duck?: boolean;
  credit?: string;
}

export interface TimelineData {
  segments: Segment[];
  subtitles: SubtitleCue[];
  texts: TextClip[];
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

export const EDITOR_VERSION = 2;
export const MIN_SEGMENT = 0.5;
export const MIN_CUE = 0.3;
export const DEFAULT_EXTRA_VOLUME = 0.5;

export const emptyTimeline = (): TimelineData => ({
  segments: [],
  subtitles: [],
  texts: [],
});

export const newId = () => crypto.randomUUID();

export const MIN_SPEED = 0.25;
export const MAX_SPEED = 4;
export const speedOf = (s: Pick<Segment, "speed">) => s.speed || 1;
export const clampSpeed = (v: number) => Math.min(MAX_SPEED, Math.max(MIN_SPEED, Math.round(v * 100) / 100));

export const trimmedLength = (s: Pick<Segment, "trimIn" | "trimOut" | "speed">) => Math.max(MIN_SEGMENT, (s.trimOut - s.trimIn) / speedOf(s));

// Same as Python's tuning.AUDIO_END_HOLD_SECONDS: without it the next clip's voice starts as this one ends.
const AUDIO_END_HOLD = 0.5;

export const isVoice = (s: Pick<Sound, "role">) => s.role === "voice";
/** The same for every part of one voice. */
export const voiceKey = (s: Pick<Sound, "id" | "group">) => s.group ?? s.id;
export const isSong = (s: Pick<Sound, "role">) => s.role === "music";
/** Whether the render made it, not the user. */
export const isMade = (s: Pick<Sound, "role">) => !!s.role && !isSong(s);

/** The narration linked to a clip. */
export const voiceOf = (t: TimelineData, clipId: string): Sound | undefined => t.sounds?.find((s) => isVoice(s) && s.link?.clip === clipId);

export function clipLength(t: TimelineData, seg: Segment): number {
  let length = Math.max(trimmedLength(seg), seg.heldLength ?? 0);
  if (!seg.ownLength) for (const s of t.sounds ?? []) if (isVoice(s) && s.link?.clip === seg.id) length = Math.max(length, s.link.at + s.length + AUDIO_END_HOLD);
  return length;
}

export interface Footage {
  rel: string;
  duration: number;
  name: string;
  sound?: boolean; // it has sound of its own
}

/** `t` with the footage's own sound on its clip, on an audio layer that is free then. */
function withFootageSound(t: TimelineData, clip: string, footage: Footage, volume: number): TimelineData {
  if (!footage.sound) return t;
  const p = layout(t).placed.find((x) => x.seg.id === clip)!;
  const length = trimmedLength(p.seg);
  const sound: Sound = {
    id: newId(), path: footage.rel, label: footage.name, track: freeTrack(t, p.start, length), role: "clip", follows: true, link: { clip, at: 0 },
    trimIn: p.seg.trimIn, length, duration: footage.duration, volume,
  };
  return { ...t, sounds: [...(t.sounds ?? []), sound] };
}

export function insertFootage(timeline: TimelineData, at: number, footage: Footage): TimelineData {
  const id = newId();
  const segments = [...timeline.segments];
  segments.splice(at, 0, {
    id,
    label: footage.name,
    kind: "custom",
    own: true,
    video: footage.rel,
    videoDuration: footage.duration,
    trimIn: 0,
    trimOut: footage.duration,
    fadeIntoNext: 0,
  });
  return withFootageSound({ ...timeline, segments }, id, footage, 1);
}

/** Another picture for a clip, which keeps its length, narration, subtitles and texts. */
export function replaceFootage(timeline: TimelineData, id: string, footage: Footage): TimelineData {
  const segments = timeline.segments.map((s) => {
    if (s.id !== id) return s;
    const users = s.own || (!s.gen && !s.replacedFrom && /[\\/]custom[\\/]/.test(s.video));
    // A piece of a split clip is shorter than the narration on it.
    const length = layout(timeline).placed.find((p) => p.seg.id === id)!.length;
    return {
      ...s,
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
  const sounds = timeline.sounds?.filter((s) => !(s.follows && s.link?.clip === id));
  return withFootageSound({ ...timeline, segments, texts, ...(sounds ? { sounds } : {}) }, id, footage, voiceOf(timeline, id) ? DEFAULT_EXTRA_VOLUME : 1);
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
    const { replacedFrom, heldLength: _held, ownLength: _own, ...rest } = s;
    return { ...rest, video: replacedFrom, videoDuration: duration, trimIn: 0, trimOut: duration };
  });
  const sounds = timeline.sounds?.filter((s) => !(s.follows && s.link?.clip === id));
  return { ...timeline, segments, ...(sounds ? { sounds } : {}) };
}

export interface PlacedSegment {
  seg: Segment;
  start: number;
  length: number;
}

export function layout(timeline: TimelineData): { placed: PlacedSegment[]; total: number } {
  let total = 0;
  const placed = timeline.segments.map((seg) => {
    const row = { seg, start: total, length: clipLength(timeline, seg) };
    total += row.length;
    return row;
  });
  return { placed, total };
}

/** Both parts of an overlay cut `at` seconds into its clip: it comes in once and goes out once. */
function cutOverlay(o: Overlay, at: number): [Overlay, Overlay] {
  const further = { ...(o.kind === "video" ? { trimIn: (o.trimIn ?? 0) + at - o.start } : {}), ...(o.keys ? { keys: shifted(o.keys, o.start - at) } : {}) };
  return [{ ...o, end: at, animOut: undefined }, { ...o, ...further, id: newId(), start: at, animIn: undefined }];
}

/** Null near its edges, and for a walk's card, which follows the walk. */
export function splitOverlay(t: TimelineData, id: string, time: number): TimelineData | null {
  const { placed } = layout(t);
  const o = placedOverlays(listed(t), placed, true).find((x) => x.id === id);
  if (!o || o.card || time - o.globalStart < MIN_CUE || o.globalEnd - time < MIN_CUE) return null;
  const at = +(time - placed.find((p) => p.seg.id === o.segmentId)!.start).toFixed(3);
  return { ...t, overlays: t.overlays!.flatMap((x) => (x.id === id ? cutOverlay(x, at) : [x])) };
}

type Anchored = { segmentId?: string; start: number; end: number };

/** Cut in two at a timeline time; null where there is no picture to cut (too near an edge, or a held frame). */
export function splitAt(timeline: TimelineData, time: number): TimelineData | null {
  const { placed } = layout(timeline);
  const i = placed.findIndex((p) => time >= p.start && time < p.start + p.length);
  if (i < 0) return null;
  const { seg, start, length } = placed[i];
  const at = time - start;
  if (at < MIN_SEGMENT || at > trimmedLength(seg) - MIN_SEGMENT) return null;

  const { heldLength: _held, ...whole } = seg;
  const cut = seg.trimIn + at * speedOf(seg);
  const rest = newId();
  const held = length > trimmedLength(seg) + 0.001 ? { heldLength: length - at } : {};
  const segments = [...timeline.segments];
  segments.splice(i, 1, { ...whole, ownLength: true, trimOut: cut, fadeIntoNext: 0, transition: undefined }, { ...whole, ownLength: true, ...held, id: rest, trimIn: cut, cont: true });
  // Audio stays on the first part, unless it starts after the cut; each part has its own part of the clip's own sound.
  const sounds = timeline.sounds?.flatMap((s) => {
    if (s.link?.clip !== seg.id) return [s];
    if (s.follows) return [{ ...s, fadeOut: undefined }, { ...s, id: newId(), link: { clip: rest, at: 0 }, fadeIn: undefined }];
    return [s.link.at < at ? s : { ...s, link: { clip: rest, at: s.link.at - at } }];
  });
  const next = { ...timeline, segments, ...(sounds ? { sounds } : {}) };
  const place = <T extends Anchored>(x: T) => (x.segmentId === seg.id ? anchorCue(next, x, start + x.start, start + x.end) : x);
  const overlays = timeline.overlays?.flatMap((o) => {
    if (o.segmentId !== seg.id || o.end <= at) return [o];
    if (o.start >= at) return [{ ...o, segmentId: rest, start: o.start - at, end: o.end - at }];
    const [first, second] = cutOverlay(o, at);
    return [first, { ...second, segmentId: rest, start: 0, end: o.end - at }];
  });
  const texts = timeline.texts.map((x) => {
    const put = place(x);
    // One that goes to the second part begins at the cut: what it does stays at its time.
    return put.segmentId === rest && x.keys ? { ...put, keys: shifted(x.keys, x.start - at - put.start) } : put;
  });
  return { ...next, subtitles: timeline.subtitles.map(place), texts, ...(overlays ? { overlays } : {}) };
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

/** Seconds the transition from segment i-1 takes of segment i, as the export's _transition_into applies it:
 * capped at half of segment i, skipped under 0.1s. */
export function fadeIns(placed: PlacedSegment[]): number[] {
  const fades = placed.map(() => 0);
  for (let i = 1; i < placed.length; i++) {
    const d = Math.min(placed[i - 1].seg.fadeIntoNext, placed[i].length / 2);
    if (d >= 0.1) fades[i] = d;
  }
  return fades;
}

/** Where every sound plays. One whose clip is gone is left out; muted ones and those on a lane that is off are not (`isHeard`). */
export function placedSounds(timeline: TimelineData, placed: PlacedSegment[]): PlacedSound[] {
  const bySegment = new Map(placed.map((p) => [p.seg.id, p]));
  const last = placed[placed.length - 1];
  return (timeline.sounds ?? []).flatMap((s) => {
    const start = s.start ?? 0;
    if (s.toEnd && last) return [{ ...s, globalStart: start, length: Math.max(MIN_CUE, last.start + last.length - start) }];
    if (!s.link) return [{ ...s, globalStart: start }];
    const p = bySegment.get(s.link.clip);
    if (!p) return [];
    const cut = s.follows ? { trimIn: p.seg.trimIn, length: trimmedLength(p.seg), speed: p.seg.speed } : {};
    return [{ ...s, ...cut, globalStart: Math.max(0, p.start + s.link.at) }];
  });
}

type Fade = [start: number, seconds: number]; // on the timeline

/** When a sound gets louder and quieter: a voice in parts from its first one to its last. `all`: every sound where it plays, in a video of `total` seconds. */
function fadesOf(s: PlacedSound, all: PlacedSound[], total: number): { in?: Fade; out?: Fade } {
  const [fadeIn, fadeOut] = [s.fadeIn ?? 0, s.fadeOut ?? 0];
  if (!fadeIn && !fadeOut) return {};
  const parts = all.filter((x) => voiceKey(x) === voiceKey(s));
  const from = Math.min(...parts.map((x) => x.globalStart));
  const to = Math.min(total, Math.max(...parts.map((x) => x.globalStart + x.length)));
  const fit = Math.min(1, (to - from) / (fadeIn + fadeOut)); // longer than the sound: they meet inside it
  if (fit <= 0) return {};
  const at = (start: number, seconds: number): Fade => [+start.toFixed(3), +(seconds * fit).toFixed(3)];
  return { ...(fadeIn ? { in: at(from, fadeIn) } : {}), ...(fadeOut ? { out: at(to - fadeOut * fit, fadeOut) } : {}) };
}

export interface HeardSound extends PlacedSound {
  fades?: { in?: Fade; out?: Fade };
}

/** How loud its fades leave a sound at `time`, 0 to 1. */
export function fadeAt({ fades }: HeardSound, time: number): number {
  const part = (f?: Fade) => (f ? Math.min(1, Math.max(0, (time - f[0]) / f[1])) : undefined);
  return Math.min(part(fades?.in) ?? 1, 1 - (part(fades?.out) ?? 0));
}

/** What the preview and the export play. */
export function heardSounds(t: TimelineData, placed: PlacedSegment[]): HeardSound[] {
  const all = placedSounds(t, placed);
  const last = placed[placed.length - 1];
  return all.filter((s) => isHeard(t, s)).map((s) => ({ ...s, fades: fadesOf(s, all, last ? last.start + last.length : Infinity) }));
}

/** Whether the preview and the export play it. */
export const isHeard = (t: TimelineData, s: Sound) => !s.muted && !laneOff(t, soundLane(s)) && !(s.role === "clip" && laneOff(t, "clips:sound"));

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

// The seconds of its file a voice says; open where it is not cut, so a subtitle may start before the first word.
const said = (s: Sound) => [s.trimIn > 0.01 ? s.trimIn : -Infinity, s.trimIn + s.length < s.duration - 0.01 ? s.trimIn + s.length : Infinity];
export const says = (s: Sound, time: number) => time >= said(s)[0] && time < said(s)[1];

export function placedCues(timeline: TimelineData, placed: PlacedSegment[]): PlacedCue[] {
  const bySegment = new Map(placed.map((p) => [p.seg.id, p]));
  const voices = new Map(placedSounds(timeline, placed).map((s) => [s.id, s]));
  const end = placed.reduce((_, p) => p.start + p.length, 0);
  return timeline.subtitles
    .flatMap((c): PlacedCue[] => {
      if (laneOff(timeline, `subtitle:${c.track ?? 0}`)) return [];
      const v = c.voice && voices.get(c.voice);
      if (v) {
        const zero = v.globalStart - v.trimIn;
        const [from, to] = said(v);
        const globalStart = Math.max(0, zero + Math.max(c.start, from));
        if (!says(v, (c.start + c.end) / 2) || globalStart >= end) return [];
        return [{ ...c, globalStart, globalEnd: Math.min(end, zero + Math.min(c.end, to)) }];
      }
      const p = c.segmentId && bySegment.get(c.segmentId);
      return p ? [{ ...c, globalStart: p.start + c.start, globalEnd: p.start + Math.min(c.end, p.length) }] : [];
    })
    .sort((a, b) => a.globalStart - b.globalStart)
    .map((c, i, all) => {
      // A sentence moved into the pause before the next one takes its subtitle's end along.
      const next = c.voice && all.slice(i + 1).find((x) => x.voice && (x.track ?? 0) === (c.track ?? 0));
      const apart = next && next.voice !== c.voice && voiceKey(voices.get(next.voice!)!) === voiceKey(voices.get(c.voice!)!);
      return apart && next.globalStart < c.globalEnd ? { ...c, globalEnd: next.globalStart } : c;
    });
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
export const stem = (p: string) => baseName(p).replace(/\.[^.]+$/, "");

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
    .map(({ s }) => ({ ...s, fadeIntoNext: 0, transition: undefined })); // a leg ends on its stop clip's first frame: no dissolve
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
export function anchorCue<T extends { segmentId?: string; start: number; end: number }>(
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

const onVoice = (cue: SubtitleCue, v: PlacedSound, globalStart: number, globalEnd: number): SubtitleCue => {
  const { segmentId: _clip, ...rest } = cue;
  const inFile = (time: number) => +(time - v.globalStart + v.trimIn).toFixed(3);
  return { ...rest, voice: v.id, start: inFile(globalStart), end: inFile(globalEnd) };
};
export const speakingAt = (voices: PlacedSound[], time: number) => voices.find((v) => time >= v.globalStart && time < v.globalStart + v.length);

/** Places a subtitle at global times. One on a clip stays on clips; any other goes on the voice that speaks then (its own
 * while that still does, or always with `keep`), else on the clip under it. */
export function placeCue(timeline: TimelineData, cue: SubtitleCue, globalStart: number, globalEnd: number, keep = false): SubtitleCue {
  if (cue.segmentId) return anchorCue(timeline, cue, globalStart, globalEnd, keep);
  const voices = placedSounds(timeline, layout(timeline).placed).filter(isVoice);
  const mid = (globalStart + globalEnd) / 2;
  const own = voices.find((v) => v.id === cue.voice);
  const v = own && (keep || says(own, mid - own.globalStart + own.trimIn)) ? own : speakingAt(voices, mid);
  if (v) return onVoice(cue, v, globalStart, globalEnd);
  const { voice: _voice, ...rest } = cue;
  return anchorCue(timeline, rest, globalStart, globalEnd);
}

/** Moves the subtitles that are on clips, but those in `stay`, onto the clip's voice or else the one that speaks then. */
export function cuesOntoVoices(timeline: TimelineData, stay = new Set<string>()): TimelineData {
  const { placed } = layout(timeline);
  const voices = placedSounds(timeline, placed).filter(isVoice);
  const subtitles = timeline.subtitles.map((c) => {
    const p = placed.find((x) => x.seg.id === c.segmentId);
    if (!p || stay.has(c.id) || c.start >= p.length) return c;
    const from = p.start + c.start;
    const to = p.start + Math.min(c.end, p.length);
    const v = voices.find((x) => x.link?.clip === p.seg.id) ?? speakingAt(voices, (from + to) / 2);
    return v ? onVoice(c, v, from, to) : c;
  });
  return { ...timeline, subtitles };
}

export const cuesFromTimed = (timeline: TimelineData, timed: TimedText[]): SubtitleCue[] =>
  timeline.segments.length ? timed.map((t) => placeCue(timeline, { id: newId(), ...t }, t.start, t.end)) : [];

// Spreads text blocks over the time the narration is speaking (else over the whole video), by length of text.
export function autoTimeBlocks(timeline: TimelineData, blocks: string[]): SubtitleCue[] {
  const { placed, total } = layout(timeline);
  if (!blocks.length || !placed.length || total <= 0) return [];

  const speaking = placedSounds(timeline, placed).filter((s) => isVoice(s) && !s.muted && s.globalStart < total);
  const spans = speaking.length
    ? speaking.map((s) => ({ from: s.globalStart, to: s.globalStart + s.length })).sort((a, b) => a.from - b.from)
    : placed.map((p) => ({ from: p.start, to: p.start + p.length }));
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
        out.push(placeCue(timeline, { id: newId(), text, start: 0, end: 0 }, g0, Math.max(g1, g0 + MIN_CUE)));
        break;
      }
      offset += len;
    }
  });
  return out;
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
  const heard = heardSounds(timeline, placed).filter((s) => s.globalStart < total);
  const fades = ({ fades: f }: HeardSound) => ({ ...(f?.in ? { fadeIn: f.in } : {}), ...(f?.out ? { fadeOut: f.out } : {}) });
  const sounds = heard.filter((s) => !isSong(s));
  const songs = heard.filter(isSong);
  return {
    project_name: projectName,
    ...(sounds.length
      ? {
          sounds: sounds.map((s) => ({
            path: s.path,
            start: +s.globalStart.toFixed(3),
            ...(s.length > 0 ? { trimIn: s.trimIn, length: s.length } : {}), // a length that could not be read: the whole file
            volume: s.volume,
            ...(s.keys?.volume?.length ? { volumeKeys: volumeKeys(s) } : {}),
            ...((s.speed || 1) !== 1 ? { speed: s.speed } : {}),
            ...(s.role ? { role: s.role } : {}),
            ...fades(s),
            ...(s.clean ? { clean: true } : {}),
          })),
        }
      : {}),
    total_duration_seconds: total,
    video_tracks: timeline.segments.map((s, i) => ({
      order: i,
      clip_name: s.label,
      ...(s.scene ? { scene: s.scene } : {}),
      file_path: s.video,
      ...(laneOff(timeline, "clips") ? { blank: true } : {}),
      trim_in: s.trimIn,
      trim_out: s.trimOut < s.videoDuration - 0.01 ? s.trimOut : null,
      ...(speedOf(s) !== 1 ? { speed: speedOf(s) } : {}),
      // The export makes each clip exactly as long as the preview plays it.
      duration: placed[i].length,
      // The outro's content starts below its title box: a taller (shorter) box pushes it down (up) at export.
      ...contentShift(timeline, s),
      fade_into_next_seconds: s.fadeIntoNext,
      ...(s.transition ? { transition: s.transition } : {}),
    })),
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
            ...(o.rotation ? { rotation: o.rotation } : {}),
            ...(o.keys ? { keys: o.keys } : {}),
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
      ...(x.keys || x.rest ? { anchor: textAnchor(x), ...(x.keys ? { keys: x.keys } : {}), ...(x.rest ? { rest: x.rest } : {}) } : {}),
    })),
    burn_subtitles: options.burnSubtitles ?? true,
    // Absent keys keep the export as it was: the clips' own size and 30 fps.
    ...(options.height && options.height !== 1080 ? { export_height: options.height } : {}),
    ...(options.fps ? { fps: options.fps } : {}),
    ...(options.saveSrt ? { save_srt: true } : {}),
    ...(options.logo !== undefined ? { logo: options.logo } : {}),
    // Omitted: the export falls back to the project's saved settings.
    ...(captionStyle ? { caption_style: captionStyle } : {}),
    music: songs.length
      ? songs.map((s) => ({ path: s.path, start: +s.globalStart.toFixed(3), trimIn: s.trimIn, ...(s.toEnd ? {} : { length: s.length }), volume: s.volume, ...(s.keys?.volume?.length ? { volumeKeys: volumeKeys(s) } : {}), ...(s.duck ? { duck: true } : {}), ...fades(s) }))
      : null,
    // Written even when false: a saved timeline without the flag is from before it existed (timelineFromEditorState).
    editor: { version: EDITOR_VERSION, ...timeline, customized: !!timeline.customized },
  };
}

export function timelineFromEditorState(raw: any): TimelineData | null {
  const read = savedEditor(raw);
  return read && (read.old ? fromOldTimeline(read.saved as any) : read.saved);
}

/** The editor state in timeline.json as it was saved; `old`: from before audio was its own object. */
export function savedEditor(raw: any): { saved: TimelineData; old: boolean } | null {
  const e = raw?.editor;
  if (!e || ![1, EDITOR_VERSION].includes(e.version) || !Array.isArray(e.segments)) return null;
  const saved: TimelineData = {
    segments: e.segments,
    subtitles: Array.isArray(e.subtitles) ? e.subtitles : [],
    texts: Array.isArray(e.texts) ? e.texts : [],
    ...(Array.isArray(e.overlays) && e.overlays.length ? { overlays: e.overlays } : {}),
    ...soundFields({ sounds: withSongs({ sounds: Array.isArray(e.sounds) ? e.sounds : undefined, music: e.music }).sounds, layers: e.layers && typeof e.layers === "object" ? e.layers : undefined, rows: Array.isArray(e.rows) ? e.rows : undefined, hidden: Array.isArray(e.hidden) ? e.hidden : undefined, off: Array.isArray(e.off) ? e.off : undefined }),
    // A timeline saved before the flag existed is the user's if they had trimmed something.
    ...((e.customized ?? e.segments.some((s: Segment) => s.trimIn > 0.01 || s.trimOut < s.videoDuration - 0.01 || speedOf(s) !== 1)) ? { customized: true } : {}),
    ...(Array.isArray(e.removed) && e.removed.length ? { removed: e.removed } : {}),
  };
  return { saved, old: e.version === 1 };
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
 * text looks, hand-added text items, clip volume/mute and the user's own sounds. Clips match by file, then name. */
export function carryOverLooks(prev: TimelineData, next: TimelineData): TimelineData {
  if (!prev.segments.length || !next.segments.length) return next;
  const oldFor = new Map<string, Segment>();
  const rendered = prev.segments.filter((o) => !o.own);
  for (const s of next.segments) {
    const old = rendered.find((o) => sourceOf(o) === s.video) ?? rendered.find((o) => o.label === s.label);
    if (old) oldFor.set(s.id, old);
  }

  const segments = next.segments;
  const newFor = new Map([...oldFor].map(([id, old]) => [old.id, id]));

  const fileKey = soundKeyer(next);
  const oldSound = new Map(
    (next.sounds ?? []).flatMap((s) => {
      const same = prev.sounds?.filter((o) => o.role === s.role) ?? [];
      const old = same.find((o) => o.link && o.link.clip === oldFor.get(s.link?.clip ?? "")?.id) ?? same.find((o) => isVoice(s) && fileKey(o.path) === fileKey(s.path));
      return old ? [[s.id, old] as const] : [];
    }),
  );
  const sounds = [
    ...(next.sounds ?? []).map((s) => {
      const old = oldSound.get(s.id);
      return old ? { ...s, volume: old.volume, muted: old.muted, fadeIn: old.fadeIn, fadeOut: old.fadeOut, clean: old.clean, ...(old.keys ? { keys: old.keys } : {}) } : s;
    }),
    ...(prev.sounds ?? []).flatMap((s) => {
      if (isMade(s)) return [];
      const clip = s.link && newFor.get(s.link.clip);
      return !s.link ? [s] : clip ? [{ ...s, link: { ...s.link, clip } }] : [];
    }),
  ];

  const wholeStyle = sharedStyle(prev.subtitles);
  const subtitles = next.subtitles.map((c) => {
    if (c.style) return c;
    const old = c.voice ? oldSound.get(c.voice) : oldFor.get(c.segmentId!);
    const oldCues = old ? prev.subtitles.filter((o) => (c.voice ? o.voice : o.segmentId) === old.id) : [];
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
  for (const s of segments) {
    const old = oldFor.get(s.id);
    if (!old) continue;
    const limit = clipLength(next, s);
    for (const x of prev.texts.filter((y) => y.segmentId === old.id && !y.kind)) {
      const start = Math.min(x.start, Math.max(0, limit - MIN_CUE));
      texts.push({ ...x, id: newId(), segmentId: s.id, start, end: Math.min(limit, Math.max(x.end, start + MIN_CUE)) });
    }
  }

  // The new render's cards, with the team's look; the old cards of a leg are the render's to make again.
  const hand = prev.overlays?.flatMap((o) => (!o.card && newFor.has(o.segmentId) ? [{ ...o, segmentId: newFor.get(o.segmentId)! }] : []));
  const overlays = [...(hand ?? []), ...carryCards(prev.overlays, next.overlays?.filter((o) => o.card) ?? [])];

  return { ...next, segments, subtitles, texts, ...soundFields({ ...prev, sounds }), ...(overlays?.length ? { overlays } : {}) };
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

/** The same for sound files. */
const soundKeyer = (t: TimelineData) => keyer((t.sounds ?? []).map((s) => ({ video: s.path })));

/** Marks a change made in the editor: from now on a render merges into this timeline instead of replacing it. */
export function userEdit(before: TimelineData, after: TimelineData): TimelineData {
  const rendered = before.segments.filter((s) => !s.own);
  const key = keyer(rendered);
  const soundKey = soundKeyer(before);
  const made = (t: TimelineData) => (t.sounds ?? []).filter(isMade);
  const kept = new Set([...after.segments.filter((s) => !s.own).map((s) => key(sourceOf(s))), ...made(after).map((s) => `sound:${soundKey(s.path)}`)]);
  // A clip's own sound goes with the picture it belongs to, and comes back with it.
  const swapped = new Set(after.segments.filter((s) => s.replacedFrom).map((s) => s.id));
  const gone = [
    ...rendered.map((s) => key(sourceOf(s))),
    ...made(before).filter((s) => !(s.follows && swapped.has(s.link!.clip))).map((s) => `sound:${soundKey(s.path)}`),
  ].filter((k) => !kept.has(k));
  const removed = [...new Set([...(after.removed ?? []), ...gone])].filter((k) => !kept.has(k));
  return { ...after, customized: true, removed };
}

/** What the render made for a clip: [the voice's start, its subtitles, its texts, the voice's length]. */
export const genOf = (s?: Segment): any[] => JSON.parse(s?.gen ?? "[]");

/** Where in its voice a part starts: also what `trimIn` leaves out, and how far its sentence was moved. */
export const intoVoice = (s: Sound) => s.trimIn + (s.shift ?? 0);

/** How many seconds a voice is from where the render put it, on `clip` or at its own time; undefined when that is not known. */
export function movedBy(s: Sound, clip?: Segment): number | undefined {
  const made = s.link ? clip?.gen && (genOf(clip)[0] ?? 0) : s.voiceStart;
  return typeof made === "number" ? (s.link?.at ?? s.start!) - intoVoice(s) - made : undefined;
}
export const isUnmoved = (s: Sound, clip?: Segment) => Math.abs(movedBy(s, clip) ?? 1) < 0.01;

/** The same for sounds that play the same recording: a copy may be from before the last one. */
const recordingOf = (s: Sound) => JSON.stringify([s.duration, s.sentences ?? null]);

/** Which clip and sound of a render each of the user's is. */
function pairUp(prev: TimelineData, next: TimelineData) {
  const key = keyer(next.segments);
  const fresh = new Map(next.segments.map((s) => [key(s.video), s]));
  const madeClip = (s: Segment) => (s.own ? undefined : fresh.get(key(sourceOf(s))));
  const mine = new Map<string, string>(); // the render's clip id -> the user's (first) clip of it
  const theirs = new Map<string, string>(); // the user's clip id -> the render's
  for (const s of prev.segments) {
    const made = madeClip(s);
    if (!made) continue;
    theirs.set(s.id, made.id);
    if (!mine.has(made.id)) mine.set(made.id, s.id);
  }
  const soundKey = soundKeyer(next);
  // The clip a render's sound is for. One with a time of its own is the narration of the clip that has none linked.
  const clipOf = (m: Sound) => m.link?.clip ?? next.segments.find((s) => !voiceOf(next, s.id) && genOf(s)[3] != null)?.id;
  // A voice is its own clip's, also when the user linked it to another one.
  const homes = new Map(prev.segments.flatMap((s) => (s.voiceFile && theirs.has(s.id) ? [[s.voiceFile, theirs.get(s.id)!] as const] : [])));
  const homeOf = (s: Sound) => homes.get(stem(s.path)) ?? (s.link && theirs.get(s.link.clip));
  const isGuest = (s: Sound) => {
    const clip = !homes.has(stem(s.path)) && s.link && prev.segments.find((x) => x.id === s.link!.clip);
    return !!clip && !!(clip.own || clip.voiceFile || clip.voice);
  };
  const madeSound = (s: Sound) => {
    const made = next.sounds?.filter((m) => m.role && m.role === s.role) ?? [];
    const here = made.find((m) => clipOf(m) === homeOf(s));
    if (isVoice(s) && homes.has(stem(s.path))) return here;
    const named = made.find((m) => soundKey(m.path) === soundKey(s.path) && (!s.follows || clipOf(m) === homeOf(s)));
    return named ?? (isVoice(s) && s.link && !isGuest(s) ? here : undefined);
  };
  // The file of a clip's voice is gone and not there again yet: until then the clip keeps what it has.
  const waits = (made?: Segment) => made?.voice === "estimated" && !!prev.sounds?.some((s) => isVoice(s) && homeOf(s) === made.id);
  return { key, fresh, madeClip, mine, theirs, soundKey, madeSound, clipOf, homeOf, isGuest, waits };
}

/** The user's timeline with a new render's files put into it. Order, trims, deletions and added clips stay theirs;
 * a clip's subtitles and texts stay theirs until the render makes different ones for it. */
export function mergeRender(prev: TimelineData, next: TimelineData): TimelineData {
  const { key, fresh, madeClip, mine, theirs, soundKey, madeSound, clipOf, homeOf, isGuest, waits } = pairUp(prev, next);
  const own = (s: Segment) => s.own || (!s.gen && !s.replacedFrom && !fresh.has(key(s.video)) && /[\\/]custom[\\/]/.test(s.video));
  const known = new Set(prev.segments.filter((s) => !s.own).map((s) => key(sourceOf(s))));
  const removed = new Set(prev.removed ?? []);
  const looks = carryOverLooks(prev, next);

  const segments: Segment[] = [];
  const texts: TextClip[] = [];
  // The user's clips with another narration or other texts than before. A copy pasted from before may be behind the original.
  const changed = new Set<string>();
  const take = (from: TimelineData, fromId: string, toId: string) => {
    for (const x of from.texts) if (x.segmentId === fromId) texts.push({ ...x, segmentId: toId });
  };

  for (const old of prev.segments) {
    const made = madeClip(old);
    if (!made) {
      if (!own(old)) continue; // its stop is gone from the map
      segments.push(old);
      take(prev, old.id, old.id);
      continue;
    }
    // A timeline saved before `gen` existed has nothing to compare: its subtitles count as the user's.
    const same = old.gen === undefined || old.gen === made.gen || waits(made);
    const news = { state: made.state, voice: made.voice, scene: made.scene, ...(waits(made) ? {} : { gen: made.gen, voiceFile: made.voiceFile }) };
    if (old.replacedFrom) segments.push({ ...old, ...news, replacedFrom: made.video });
    else {
      const untrimmed = old.trimOut >= old.videoDuration - 0.01;
      const trimOut = untrimmed ? made.videoDuration : Math.min(old.trimOut, made.videoDuration);
      segments.push({
        ...old,
        ...news,
        video: made.video,
        videoDuration: made.videoDuration,
        trimIn: Math.min(old.trimIn, Math.max(0, trimOut - MIN_SEGMENT)),
        trimOut,
      });
    }
    if (same) take(prev, old.id, old.id);
    else {
      changed.add(old.id);
      // A split or duplicated clip is several clips of one file: only the first gets the new texts.
      if (mine.get(made.id) === old.id) take(looks, made.id, old.id);
      else {
        const its = prev.texts.filter((x) => x.segmentId === old.id);
        // A whole copy that has the render's titles gets the new ones too.
        const drawn = !old.cont && its.some((x) => x.kind) ? looks.texts.filter((x) => x.segmentId === made.id && x.kind) : [];
        texts.push(...drawn.map((x) => ({ ...x, id: newId(), segmentId: old.id })), ...its.filter((x) => !x.kind));
      }
    }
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
  const kept = new Map(segments.map((s) => [s.id, s]));

  const wasClip = new Map(prev.segments.map((s) => [s.id, s]));
  const sounds = (prev.sounds ?? []).flatMap((s): Sound[] => {
    const clip = s.link && kept.get(s.link.clip);
    if (s.link && !clip) return [];
    const made = madeSound(s);
    if (!made) {
      if (isVoice(s)) return waits(next.segments.find((x) => x.id === homeOf(s))) || isGuest(s) || !(clip || isUnmoved(s)) ? [s] : [];
      return s.role && s.follows && !clip?.own && !clip?.replacedFrom ? [] : [s];
    }
    const home = clipOf(made);
    if (!isVoice(s) || !isUnmoved(s, wasClip.get(s.link?.clip ?? "")) || (s.link && theirs.get(s.link.clip) !== home)) return [s];
    const { link, start: _start, voiceStart: _render, ...voice } = s;
    if (!made.link) return link && prev.customized ? [s] : [{ ...voice, start: made.start! + intoVoice(s), voiceStart: made.voiceStart }];
    const to = link?.clip ?? mine.get(home!);
    return to && kept.has(to) ? [{ ...s, start: undefined, voiceStart: undefined, link: { clip: to, at: +(made.link.at + intoVoice(s)).toFixed(3) } }] : [s];
  });

  // What the render has and the timeline has not, unless the user deleted it or its clip.
  const parts = new Map((next.sounds ?? []).map((m) => [m.id, sounds.filter((s) => madeSound(s) === m).map((s) => s.id)]));
  for (const m of next.sounds ?? []) {
    const home = clipOf(m);
    const clip = home && kept.get(mine.get(home) ?? home);
    if (parts.get(m.id)!.length || !clip || [soundKey, stem].some((name) => removed.has(`sound:${name(m.path)}`)) || (m.role === "clip" && clip.replacedFrom)) continue;
    sounds.push(m.link ? { ...m, link: { ...m.link, clip: clip.id } } : m);
    parts.set(m.id, [m.id]);
  }

  // Only the first subtitle track is the narration's. A narration the user deleted leaves what they made of its subtitles.
  const heard = new Set(sounds.map((s) => s.id));
  const deaf = new Set((next.sounds ?? []).filter((m) => isVoice(m) && !parts.get(m.id)!.length).map(clipOf));
  const renewed = (clip?: string) => !!clip && changed.has(mine.get(clip)!) && !deaf.has(clip);
  const added = new Set(next.segments.filter((s) => kept.has(s.id)).map((s) => s.id));
  const subtitles = [
    ...prev.subtitles.filter((c) => (c.voice ? heard.has(c.voice) : kept.has(c.segmentId!) && (c.track || !changed.has(c.segmentId!) || !renewed(theirs.get(c.segmentId!))))),
    ...looks.subtitles.flatMap((c) => {
      if (c.voice || !(added.has(c.segmentId!) || renewed(c.segmentId))) return [];
      return [{ ...c, segmentId: mine.get(c.segmentId!) ?? c.segmentId }];
    }),
  ];

  // Every part and copy of a walk has the walk's cards, where the user put them on it.
  const cards = segments.flatMap((s) => {
    const home = theirs.get(s.id) ?? s.id;
    const made = next.overlays?.filter((o) => o.card && o.segmentId === home) ?? [];
    const own = prev.overlays?.filter((o) => o.segmentId === s.id) ?? [];
    return carryCards([...(prev.overlays ?? []), ...own], made).map((o) => ({ ...o, segmentId: s.id, ...(mine.get(home) === s.id || home === s.id ? {} : { id: newId() }) }));
  });
  const overlays = [...(prev.overlays ?? []).filter((o) => !o.card), ...cards].filter((o) => kept.has(o.segmentId));
  let merged: TimelineData = {
    segments, subtitles, texts, ...soundFields({ ...prev, sounds: sounds.length || prev.sounds ? sounds : undefined }),
    customized: true, removed: [...removed], ...(overlays.length ? { overlays } : {}),
  };
  for (const m of next.sounds ?? []) {
    const takes = new Map<string, Sound[]>();
    for (const s of sounds) if (parts.get(m.id)!.includes(s.id)) takes.set(recordingOf(s), [...(takes.get(recordingOf(s)) ?? []), s]);
    const home = clipOf(m)!;
    for (const [take, all] of takes) {
      const ids = all.map((s) => s.id);
      const was = prev.sounds?.find((s) => ids.includes(s.id));
      const clip = all.map((s) => s.link?.clip).find((id) => id && theirs.get(id) === home);
      const behind = clip ? changed.has(clip) && !deaf.has(home) : takes.size > 1 ? take !== recordingOf(m) : renewed(home);
      // A voice whose clip was deleted is another one when its length is.
      const other = added.has(home) || behind || (!mine.has(home) && !!was && Math.abs(was.duration - m.duration) > 0.01);
      merged = withNewVoice(merged, ids, m, isVoice(m) && other ? looks.subtitles.filter((c) => c.voice === m.id) : undefined);
    }
  }

  // The render times a clip's subtitles and texts over the whole clip; a split one shows them on the piece they fall in.
  const split = new Map(
    layout(merged).placed.flatMap((p) => {
      const made = theirs.get(p.seg.id);
      const first = made && changed.has(p.seg.id) && mine.get(made) === p.seg.id;
      return first && segments.some((s) => s.cont && sourceOf(s) === sourceOf(p.seg)) ? [[p.seg.id, p.start] as const] : [];
    }),
  );
  if (!split.size) return merged;
  const place = <T extends Anchored>(x: T) => {
    const from = split.get(x.segmentId ?? "");
    return from === undefined ? x : anchorCue(merged, x, from + x.start, from + x.end);
  };
  return { ...merged, subtitles: merged.subtitles.map((c) => (c.track ? c : place(c))), texts: texts.map(place) };
}

type Timed = { start: number; end: number };
const near = (a: Timed, b: Timed) => Math.abs(a.start - b.start) < 0.05 && Math.abs(a.end - b.end) < 0.05;

/** The subtitles of a voice's parts, those of a copy of it left out. */
function saidOnce(t: TimelineData, parts: string[]): SubtitleCue[] {
  const cues = t.subtitles.filter((c) => !c.track && parts.includes(c.voice!));
  const voices = t.sounds!.filter((s) => cues.some((c) => c.voice === s.id));
  return cues.filter((c) => (voices.find((s) => says(s, (c.start + c.end) / 2))?.id ?? c.voice) === c.voice);
}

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
  const { mine, madeSound, clipOf, waits } = pairUp(prev, next);
  let merged = mergeRender({ ...prev, removed }, next);
  let { segments, texts } = merged;
  if (!prev.customized) segments = [...segments].sort((a, b) => placeOf(a) - placeOf(b));

  for (const old of prev.segments) {
    const made = next.segments[placeOf(old)];
    if (!made) continue;
    const whole = prev.segments.filter((s) => placeOf(s) === placeOf(old)).length === 1;
    if (whole && (old.state || old.voice) && old.replacedFrom && old.heldLength && !old.ownLength) {
      const length = clipLength(next, made);
      const filled = old.trimOut - old.trimIn >= old.heldLength - 0.01;
      const trimOut = filled ? Math.min(old.videoDuration, old.trimIn + length) : old.trimOut;
      segments = segments.map((s) => (s.id === old.id ? { ...s, heldLength: length, trimOut } : s));
    }
    if (!old.gen || old.gen === made.gen || waits(made)) continue;
    const [wasOffset, wasCues, wasTexts] = genOf(old);
    const [nowOffset, nowCues] = genOf(made);
    const shifted = <T extends Timed>(cues: T[], by: number) => cues.map((c) => ({ ...c, start: c.start + by, end: c.end + by }));
    const voice = next.sounds?.find((s) => isVoice(s) && clipOf(s) === made.id);
    const all = (prev.sounds ?? []).filter((s) => voice && madeSound(s) === voice);
    const take = all.find((s) => s.link?.clip === old.id) ?? all[0];
    const parts = all.filter((s) => recordingOf(s) === recordingOf(take)).map((s) => s.id);
    const now = next.subtitles.filter((c) => (voice ? c.voice === voice.id : c.segmentId === made.id));
    const onClip = prev.subtitles.filter((c) => c.segmentId === old.id && !c.track);
    if (voice && parts.length) {
      // Subtitles on a voice are timed in its file; those the user put on the clip stay there.
      const cues = mine.get(made.id) === old.id && retimedCues(saidOnce(prev, parts), shifted(wasCues ?? [], -(wasOffset ?? 0)), now);
      const keys = new Set(prev.sounds!.filter((s) => parts.includes(s.id)).map(voiceKey));
      const left = merged.sounds!.filter((s) => keys.has(voiceKey(s))).map((s) => s.id);
      if (cues) merged = withNewVoice(merged, left, voice, cues);
      merged = { ...merged, subtitles: [...merged.subtitles, ...onClip.filter((c) => !merged.subtitles.some((x) => x.id === c.id))] };
    } else if (voice && merged.sounds?.some((s) => s.id === voice.id)) {
      const cues = whole && retimedCues(onClip, wasCues ?? [], shifted(now, nowOffset ?? 0));
      if (cues) merged = withNewVoice(merged, [voice.id], voice, shifted(cues, -(nowOffset ?? 0)));
    } else if (!voice) {
      const cues = whole ? retimedCues(onClip, wasCues ?? [], now) : JSON.stringify(wasCues ?? []) === JSON.stringify(nowCues ?? []) ? onClip : null;
      if (cues) merged = { ...merged, subtitles: [...merged.subtitles.filter((c) => c.segmentId !== old.id || c.track), ...cues] };
    }
    const drawn = (x: TextClip) => !!x.kind;
    const titles = whole && retimedTitles(prev.texts.filter((x) => x.segmentId === old.id && drawn(x)), (wasTexts ?? []).filter((x: any) => x.kind), next.texts.filter((x) => x.segmentId === made.id && drawn(x)), clipLength(prev, old));
    if (titles) texts = [...texts.filter((x) => x.segmentId !== old.id || !drawn(x)), ...titles];
  }

  // What has a time of its own goes along with the clip under its start, except songs, which follow each other.
  const before = layout(prev).placed;
  const now = new Map(layout({ ...merged, segments }).placed.map((p) => [p.seg.id, p.start]));
  const sounds = merged.sounds?.map((s) => {
    const was = prev.sounds?.filter((x) => voiceKey(x) === voiceKey(s)).sort((a, b) => a.trimIn - b.trimIn)[0];
    if (was?.start === undefined || s.link || isSong(s) || (isVoice(was) && isUnmoved(was))) return s;
    const p = segmentAt(before, was.start);
    const by = p && now.has(p.seg.id) ? now.get(p.seg.id)! - p.start : 0;
    return by ? { ...s, start: +(s.start! + by).toFixed(3) } : s;
  });
  const out: TimelineData = { ...merged, segments, texts, ...(sounds ? { sounds } : {}), customized: prev.customized, removed };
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
  const sounds: Sound[] = [];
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
      ...(state ? { state } : {}),
      ...(t.voice === "estimated" ? { voice: "estimated" as const } : {}),
      fadeIntoNext: Number(t.fade_into_next_seconds) || 0,
      gen: JSON.stringify([t.audio_offset, t.subtitles, t.texts, audioDuration]),
      ...(audio ? { voiceFile: stem(audio) } : {}),
    });
    // The pipeline's cues, already relative to the clip.
    const seg = segments[segments.length - 1];
    if (audio) {
      const length = audioDuration ?? 0;
      sounds.push({
        id: newId(), path: audio, label: stem(audio), track: -1, role: "voice", trimIn: 0, length, duration: length,
        // The overview's voice that starts on the intro is free, at its own time.
        ...(typeof t.audio_start === "number" ? { start: t.audio_start, voiceStart: t.audio_start } : { link: { clip: seg.id, at: Number(t.audio_offset) || 0 } }),
        volume: typeof t.volume === "number" ? t.volume : 1,
        ...(t.muted ? { muted: true } : {}),
        ...(t.subtitle_path ? { subtitleFile: t.subtitle_path } : {}),
        ...(Array.isArray(t.sentences) && t.sentences.length ? { sentences: t.sentences } : {}),
      });
    }
    if (t.extra_audio_path)
      sounds.push({
        id: newId(), path: t.extra_audio_path, label: stem(t.extra_audio_path), track: 0, role: "clip", follows: true, link: { clip: seg.id, at: 0 },
        trimIn: seg.trimIn, length: trimmedLength(seg), duration: videoDuration,
        volume: typeof t.extra_audio_volume === "number" ? t.extra_audio_volume : DEFAULT_EXTRA_VOLUME,
      });
    const limit = clipLength({ ...emptyTimeline(), sounds }, seg);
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
  return cuesOntoVoices({ ...emptyTimeline(), segments, subtitles, texts, ...(sounds.length ? { sounds } : {}), ...(overlays.length ? { overlays } : {}) });
}
