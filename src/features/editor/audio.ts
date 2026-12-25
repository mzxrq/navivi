import {
  anchorCue, clipLength, freeTrack, isSong, isUnmoved, isVoice, layout, MIN_CUE, MIN_SEGMENT, newId, placeCue, placedCues, placedSounds, segmentAt, showTrack, soundLane, sourceOf, speedOf, trimmedLength,
  type Footage, type PlacedCue, type PlacedSound, type Segment, type Sound, type SubtitleCue, type TimedText, type TimelineData,
} from "./model";

const ms = (seconds: number) => +seconds.toFixed(3);
const placedNow = (t: TimelineData) => placedSounds(t, layout(t).placed);
const placedSound = (t: TimelineData, id: string) => placedNow(t).find((s) => s.id === id);

/** `seg` exactly `length` long from now on, whatever its voice does. */
function fixedAt(seg: Segment, length: number): Segment {
  const { heldLength: _held, ...rest } = seg;
  return { ...rest, ownLength: true, ...(length > trimmedLength(seg) + 0.001 ? { heldLength: length } : {}) };
}

const withClip = (t: TimelineData, id: string, change: (s: Segment) => Segment): TimelineData => ({ ...t, segments: t.segments.map((s) => (s.id === id ? change(s) : s)) });

/** The clip keeps the length it has now when its voice changes. */
const keepLength = (t: TimelineData, clipId: string): TimelineData => withClip(t, clipId, (s) => (s.ownLength ? s : fixedAt(s, clipLength(t, s))));

/** `t` with sound `id` replaced by what `change` makes of it, cut and timed on its own from now on. */
function changeSound(t: TimelineData, id: string, change: (s: Sound, at: PlacedSound) => Sound[]): TimelineData {
  const at = placedSound(t, id);
  if (!at) return t;
  const { globalStart: _start, follows: _follows, ...sound } = at;
  const kept = at.link && isVoice(at) ? keepLength(t, at.link.clip) : t;
  return { ...kept, sounds: t.sounds!.flatMap((s) => (s.id === id ? change(sound, at) : [s])) };
}

/** `s` at `start` on the timeline, still on its clip if it is linked. */
const startingAt = (t: TimelineData, s: Sound, start: number): Partial<Sound> =>
  s.link ? { link: { ...s.link, at: ms(start - layout(t).placed.find((p) => p.seg.id === s.link!.clip)!.start) } } : { start: ms(start) };

export const patchSound = (t: TimelineData, id: string, patch: Partial<Pick<Sound, "volume" | "muted" | "track" | "duck">>): TimelineData => ({
  ...t,
  sounds: t.sounds?.map((s) => (s.id === id ? { ...s, ...patch } : s)),
});

/** The time between the sounds before and after it on its lane. */
function roomFor(t: TimelineData, at: PlacedSound): { from: number; to: number } {
  const others = placedNow(t).filter((s) => s.id !== at.id && soundLane(s) === soundLane(at));
  return {
    from: Math.max(0, ...others.filter((s) => s.globalStart < at.globalStart).map((s) => s.globalStart + s.length)),
    to: Math.min(Infinity, ...others.filter((s) => s.globalStart > at.globalStart).map((s) => s.globalStart)),
  };
}

/** `start`, or as near to it as the sounds next to it leave room for. */
export function limitedStart(t: TimelineData, id: string, start: number): number {
  const at = placedSound(t, id)!;
  const { from, to } = roomFor(t, at);
  const last = at.toEnd ? at.globalStart + at.length - MIN_CUE : to - at.length;
  return last < from ? at.globalStart : Math.min(last, Math.max(from, start));
}

/** Songs do not overlap; other sounds may. */
export function moveSound(t: TimelineData, id: string, start: number): TimelineData {
  const at = placedSound(t, id);
  if (!at) return t;
  const to = isSong(at) ? limitedStart(t, id, start) : Math.max(0, start);
  return Math.abs(at.globalStart - to) < 0.001 ? t : changeSound(t, id, (s) => [{ ...s, ...startingAt(t, s, to) }]);
}

/** That second of a song's file, which starts again when it ends. */
const inSong = (s: Sound, seconds: number) => ms(s.duration ? ((seconds % s.duration) + s.duration) % s.duration : Math.max(0, seconds));

export function trimSound(t: TimelineData, id: string, edge: "start" | "end", time: number): TimelineData {
  return changeSound(t, id, (s, at) => {
    const rate = s.speed || 1;
    const end = at.globalStart + s.length;
    if (isSong(s)) {
      const { from, to } = roomFor(t, at);
      if (edge === "end") return [{ ...s, toEnd: undefined, length: ms(Math.max(MIN_CUE, Math.min(to, time) - at.globalStart)) }];
      const start = Math.min(end - MIN_CUE, Math.max(time, from));
      return [{ ...s, start: ms(start), trimIn: inSong(s, s.trimIn + start - at.globalStart), length: ms(end - start) }];
    }
    if (edge === "end") return [{ ...s, length: ms(Math.min((s.duration - s.trimIn) / rate, Math.max(MIN_CUE, time - at.globalStart))) }];
    const start = Math.min(end - MIN_CUE, Math.max(time, at.globalStart - s.trimIn / rate, 0));
    return [{ ...s, ...startingAt(t, s, start), trimIn: ms(s.trimIn + (start - at.globalStart) * rate), length: ms(end - start) }];
  });
}

/** Its first `trimIn` seconds are left out, and it starts where it did. */
export const playFrom = (t: TimelineData, id: string, trimIn: number): TimelineData =>
  changeSound(t, id, (s) => [{ ...s, trimIn, length: isSong(s) ? s.length : ms(Math.min(s.length, (s.duration - trimIn) / (s.speed || 1))) }]);

/** Cuts a sound in two at timeline `time`; null if the cut is not inside it or leaves a piece under MIN_CUE. */
export function splitSound(t: TimelineData, id: string, time: number): TimelineData | null {
  const s = placedSound(t, id);
  const at = s ? time - s.globalStart : 0;
  if (!s || at < MIN_CUE || at > s.length - MIN_CUE) return null;
  const tail = newId();
  const cut = isSong(s) ? inSong(s, s.trimIn + at) : ms(s.trimIn + at * (s.speed || 1));
  const next = changeSound(t, id, (x) => [
    { ...x, toEnd: undefined, length: ms(at) },
    { ...x, ...startingAt(t, x, time), id: tail, trimIn: cut, length: ms(s.length - at) },
  ]);
  return { ...next, subtitles: t.subtitles.map((c) => (c.voice === id && (c.start + c.end) / 2 >= cut ? { ...c, voice: tail } : c)) };
}

export const unlinkSound = (t: TimelineData, id: string): TimelineData => changeSound(t, id, ({ link: _link, voiceStart: _render, ...s }, at) => [{ ...s, start: ms(at.globalStart) }]);

/** Links a sound to the clip under its start. */
export function linkSound(t: TimelineData, id: string): TimelineData {
  const s = placedSound(t, id);
  const p = s && segmentAt(layout(t).placed, s.globalStart);
  if (!s || !p) return t;
  const kept = isVoice(s) ? keepLength(t, p.seg.id) : t;
  return changeSound(kept, id, ({ start: _start, voiceStart: _render, ...x }) => [{ ...x, link: { clip: p.seg.id, at: ms(s.globalStart - p.start) } }]);
}

/** A subtitle at those times on the clip under its start, cut short where that ends. */
function onClip(t: TimelineData, { globalStart, globalEnd, voice: _voice, ...cue }: PlacedCue): SubtitleCue {
  const p = segmentAt(layout(t).placed, globalStart);
  if (!p || p.start + p.length - globalStart < MIN_CUE) return anchorCue(t, { ...cue, segmentId: undefined }, globalStart, globalEnd);
  return { ...cue, segmentId: p.seg.id, start: ms(globalStart - p.start), end: ms(globalEnd - p.start) };
}

/** Subtitles on a voice move with it; those on a clip do not. Changing one from one to the other does not move it. */
export function setCuesLinked(t: TimelineData, ids: string[], linked: boolean): TimelineData {
  const cues = new Map(placedCues({ ...t, off: undefined, hidden: undefined }, layout(t).placed).map((c) => [c.id, c]));
  const subtitles = t.subtitles.map((c) => {
    const at = cues.get(c.id);
    if (!at || !ids.includes(c.id) || !!c.voice === linked) return c;
    if (!linked) return onClip(t, at);
    const placed = placeCue(t, { ...c, segmentId: undefined }, at.globalStart, at.globalEnd);
    return placed.voice ? placed : c;
  });
  return { ...t, subtitles };
}

/** Its subtitles stay in the video. */
export function removeSound(t: TimelineData, id: string): TimelineData {
  const next = changeSound(setCuesLinked(t, t.subtitles.filter((c) => c.voice === id).map((c) => c.id), false), id, () => []);
  return { ...next, subtitles: next.subtitles.filter((c) => c.voice !== id) };
}

/** A copy of a sound right after the original, on its lane or else on the first audio layer with nothing playing then.
 * Of a song, as much as there is room for before the next one or the end; null if there is none. */
export function duplicateSound(t: TimelineData, id: string): { timeline: TimelineData; sound: Sound } | null {
  const s = placedSound(t, id);
  if (!s) return null;
  const start = s.globalStart + s.length;
  const copy = newId();
  const room = isSong(s) ? Math.min(roomFor(t, s).to, layout(t).total) - start : Infinity;
  if (room < MIN_CUE) return null;
  const track = isSong(s) ? s.track : freeTrack(t, start, s.length, s.track);
  const timeline = changeSound(t, id, (x) => [t.sounds!.find((o) => o.id === id)!, { ...x, ...startingAt(t, x, start), id: copy, track, length: ms(Math.min(room, x.length)) }]);
  return { timeline, sound: timeline.sounds!.find((x) => x.id === copy)! };
}

/** A new sound at `start`, on `track` or else on the first layer with nothing playing then. */
export function addSound(t: TimelineData, file: Footage, start: number, track?: number): { timeline: TimelineData; sound: Sound } {
  const sound: Sound = { id: newId(), path: file.rel, label: file.name, track: track ?? freeTrack(t, start, file.duration), start, trimIn: 0, length: file.duration, duration: file.duration, volume: 1 };
  return { timeline: { ...t, sounds: [...(t.sounds ?? []), sound] }, sound };
}

export const withoutSongs = (t: TimelineData): TimelineData => ({ ...t, sounds: t.sounds?.filter((s) => !isSong(s)) });

/** Whether a song covers the whole video; not any more, it is as long as its file. */
export const setWholeVideo = (t: TimelineData, id: string, whole: boolean): TimelineData =>
  changeSound(t, id, (s) => [{ ...s, ...(whole ? { start: 0, toEnd: true } : { toEnd: undefined, length: Math.min(s.length, s.duration || s.length) }) }]);

/** The first song covers the whole video. Another starts at `time`, ends the one playing there or takes its place where
 * that starts, and plays until the next one or to the end. */
export function addSong(now: TimelineData, file: Footage & { credit?: string }, time: number): { timeline: TimelineData; sound: Sound } {
  const t = now.hidden?.includes("music") ? showTrack(withoutSongs(now), "music") : now;
  const { total } = layout(t);
  const songs = placedNow(t).filter(isSong);
  const at = !songs.length || time < MIN_CUE || time > total - MIN_CUE ? 0 : time;
  const replaced = songs.find((s) => Math.abs(s.globalStart - at) < MIN_CUE);
  const start = replaced?.globalStart ?? at;
  const playing = replaced ?? songs.find((s) => s.globalStart < start && s.globalStart + s.length > start);
  const next = Math.min(Infinity, ...songs.filter((s) => s !== replaced && s.globalStart > start).map((s) => s.globalStart));
  const sound: Sound = {
    id: newId(), path: file.rel, label: file.name, track: -2, role: "music", start: ms(start), trimIn: 0, duration: file.duration,
    length: ms(Math.max(MIN_CUE, Math.min(next, total) - start)), ...(next === Infinity ? { toEnd: true } : {}),
    volume: playing?.volume ?? 0.25, duck: playing?.duck ?? true, ...(file.credit ? { credit: file.credit } : {}),
  };
  const rest = (t.sounds ?? []).flatMap((s) => (s.id !== playing?.id ? [s] : replaced ? [] : [{ ...s, toEnd: undefined, length: ms(start - s.start!) }]));
  return { timeline: { ...t, sounds: [...rest, sound] }, sound };
}

export function linkedSounds(t: TimelineData, clipIds: string[]): Sound[] {
  const overview = t.segments.some((s) => s.kind === "overview" && !s.cont && clipIds.includes(s.id));
  // The render starts the overview's voice on the intro, so without a link; it is still the overview's.
  const rendered = (s: Sound) => isVoice(s) && /00_overview_narration/.test(s.path) && (s.voiceStart === undefined || isUnmoved(s));
  return (t.sounds ?? []).filter((s) => (s.link ? clipIds.includes(s.link.clip) : overview && rendered(s)));
}

/** Deletes clips with what is on them. Audio linked to them goes too, or stays unlinked at its second of the video with its subtitles. */
export function removeClips(t: TimelineData, ids: string[], audio: "delete" | "keep"): TimelineData {
  const linked = new Set(linkedSounds(t, ids).map((s) => s.id));
  const loose = !linked.size ? t : audio === "keep" ? [...linked].reduce(unlinkSound, t) : { ...t, sounds: t.sounds!.filter((s) => !linked.has(s.id)) };
  const gone = new Set(ids);
  const heads = new Set<string>(); // cut clips whose first part goes: the next part is the first one now
  const segments = loose.segments.flatMap((s) => {
    if (gone.has(s.id)) {
      if (!s.cont) heads.add(sourceOf(s));
      return [];
    }
    if (!s.cont || !heads.delete(sourceOf(s))) return [s];
    const { cont: _cont, ...first } = s;
    return [first];
  });
  return {
    ...loose,
    segments,
    subtitles: t.subtitles.filter((c) => (c.voice ? audio === "keep" || !linked.has(c.voice) : !gone.has(c.segmentId!))),
    texts: t.texts.filter((x) => !gone.has(x.segmentId)),
    ...(t.overlays ? { overlays: t.overlays.filter((o) => !gone.has(o.segmentId)) } : {}),
  };
}

/** Drags a clip's edge by `dt`: its end through the frozen picture first, its start through the picture. */
export function resizeClip(t: TimelineData, id: string, edge: "in" | "out", dt: number): TimelineData {
  return withClip(t, id, (seg) => {
    const rate = speedOf(seg);
    const length = clipLength(t, seg);
    if (edge === "in") {
      const trimIn = Math.min(Math.max(0, seg.trimIn + dt * rate), seg.trimOut - MIN_SEGMENT * rate);
      return fixedAt({ ...seg, trimIn: ms(trimIn) }, ms(length - (trimIn - seg.trimIn) / rate));
    }
    const picture = trimmedLength(seg);
    const most = (seg.videoDuration - seg.trimIn) / rate;
    const next = Math.max(MIN_SEGMENT, Math.min(length + dt, Math.max(length, most)));
    const shown = next < picture ? next : dt > 0 ? Math.min(next, Math.max(picture, most)) : picture;
    return fixedAt(shown === picture ? seg : { ...seg, trimOut: ms(seg.trimIn + shown * rate) }, ms(next));
  });
}

/** A clip exactly as long as its picture, with this trim and speed. The whole picture at its own speed is as the render
 * made it: also as long as its voice, unless the user moved that. */
export function editClip(t: TimelineData, id: string, patch: Partial<Pick<Segment, "trimIn" | "trimOut" | "speed">>): TimelineData {
  return withClip(t, id, ({ heldLength: _held, ownLength: _own, ...s }) => {
    const seg = { ...s, ...patch };
    const whole = seg.trimIn < 0.01 && seg.trimOut > seg.videoDuration - 0.01 && speedOf(seg) === 1;
    const asMade = whole && !t.sounds?.some((x) => isVoice(x) && x.link?.clip === id && !isUnmoved(x, seg));
    return asMade ? seg : { ...seg, ownLength: true };
  });
}

/** A copy of a clip after it, with its own sound but not its narration. */
export function duplicateClip(t: TimelineData, id: string): { timeline: TimelineData; id: string } | null {
  const i = t.segments.findIndex((s) => s.id === id);
  if (i < 0) return null;
  const { cont: _cont, ownLength: _own, ...seg } = t.segments[i];
  const copy = { ...seg, id: newId(), fadeIntoNext: 0 };
  const segments = [...t.segments];
  segments.splice(i + 1, 0, copy);
  const sounds = t.sounds?.flatMap((s) => (s.follows && s.link?.clip === id ? [s, { ...s, id: newId(), link: { ...s.link, clip: copy.id } }] : [s]));
  return { timeline: { ...t, segments, ...(sounds ? { sounds } : {}) }, id: copy.id };
}

/** Subtitles in a voice's own time, put on the one of its parts that says them, in place of the narration's own. */
export function withVoiceLines(t: TimelineData, ids: string[], lines: (TimedText & Partial<SubtitleCue>)[]): TimelineData {
  const parts = t.sounds!.filter((s) => ids.includes(s.id)).sort((a, b) => a.trimIn - b.trimIn);
  // Of a voice and its copy, the first.
  const partOf = (c: TimedText) => parts.reduce((a, b) => (b.trimIn > a.trimIn && b.trimIn <= (c.start + c.end) / 2 ? b : a)).id;
  return {
    ...t,
    subtitles: [
      ...t.subtitles.filter((c) => c.track || !c.voice || !ids.includes(c.voice)),
      ...lines.map(({ segmentId: _clip, ...c }) => ({ ...c, id: c.id ?? newId(), voice: partOf(c) })),
    ],
  };
}

/** Gives the parts `ids` of a sound its new recording. Place, volume and mute stay, and so does a trim inside the new file;
 * an end that was not trimmed goes on to the new end. */
export function withNewVoice(t: TimelineData, ids: string[], file: Pick<Sound, "path" | "duration" | "subtitleFile">, lines?: (TimedText & Partial<SubtitleCue>)[]): TimelineData {
  const parts = t.sounds?.filter((s) => ids.includes(s.id)) ?? [];
  if (!parts.length) return t;
  const { path, subtitleFile } = file;
  const cut = new Map(
    parts.map((s) => {
      const duration = file.duration || s.duration; // 0: it could not be measured
      const named = { ...s, path, duration, ...(subtitleFile ? { subtitleFile } : {}) };
      if (s.follows || Math.abs(duration - s.duration) < 0.01) return [s.id, { ...named, duration: s.follows ? duration : s.duration }];
      const rate = s.speed || 1;
      const end = s.trimIn + s.length * rate;
      const trimIn = Math.min(s.trimIn, Math.max(0, duration - MIN_CUE));
      const until = end >= s.duration - 0.01 ? duration : Math.min(end, duration);
      return [s.id, { ...named, trimIn, length: ms((until - trimIn) / rate) }];
    }),
  );
  // Parts past the end of a shorter recording go, except the only one.
  const past = parts.filter((s) => file.duration && s.trimIn > file.duration - MIN_CUE).map((s) => s.id);
  const gone = past.length < parts.length ? past : past.slice(1);
  const left = ids.filter((id) => !gone.includes(id));
  const next = {
    ...t,
    sounds: t.sounds!.flatMap((s) => (gone.includes(s.id) ? [] : [cut.get(s.id) ?? s])),
    subtitles: gone.length ? t.subtitles.map((c) => (gone.includes(c.voice!) ? { ...c, voice: left[left.length - 1] } : c)) : t.subtitles,
  };
  return lines ? withVoiceLines(next, left, lines) : next;
}

/** The voices that run into the next one. */
export function overlappingVoices(sounds: PlacedSound[]): Set<string> {
  const voices = sounds.filter((s) => isVoice(s) && !s.muted).sort((a, b) => a.globalStart - b.globalStart);
  return new Set(voices.filter((s, i) => i + 1 < voices.length && voices[i + 1].globalStart < s.globalStart + s.length - 0.01).map((s) => s.id));
}
