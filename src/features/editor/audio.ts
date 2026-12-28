import {
  anchorCue, clipLength, freeTrack, isSong, isUnmoved, isVoice, layout, MIN_CUE, MIN_SEGMENT, newId, placeCue, placedCues, placedSounds, says, segmentAt, showTrack, soundLane, sourceOf, speedOf, trimmedLength, voiceKey,
  type Footage, type PlacedCue, type PlacedSound, type Segment, type Sentence, type Sound, type SubtitleCue, type TimedText, type TimelineData,
} from "./model";
import { shifted } from "./keyframes";

const ms = (seconds: number) => +seconds.toFixed(3);
const placedNow = (t: TimelineData) => placedSounds(t, layout(t).placed);
/** Also a voice by the `id` its parts were cut from, when that part is gone. */
const soundOf = (t: TimelineData, id: string) => t.sounds?.find((s) => s.id === id) ?? t.sounds?.find((s) => s.group === id);
const placedSound = (t: TimelineData, id: string) => placedNow(t).find((s) => s.id === soundOf(t, id)?.id);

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
  return { ...kept, sounds: t.sounds!.flatMap((s) => (s.id === at.id ? change(sound, at) : [s])) };
}

/** `s` at `start` on the timeline, still on its clip if it is linked. */
const startingAt = (t: TimelineData, s: Sound, start: number): Partial<Sound> =>
  s.link ? { link: { ...s.link, at: ms(start - layout(t).placed.find((p) => p.seg.id === s.link!.clip)!.start) } } : { start: ms(start) };

/** Every part of the voice `id` is of, as its file says them; of any other sound only itself. */
export function partsOf(t: TimelineData, id: string): Sound[] {
  const s = soundOf(t, id);
  return s ? t.sounds!.filter((x) => voiceKey(x) === voiceKey(s)).sort((a, b) => a.trimIn - b.trimIn) : [];
}

/** Which sentences of its voice a part says. */
export const sentencesOn = (s: Sound): number[] =>
  (s.sentences ?? []).flatMap((x, i) => (Math.min(x.end, s.trimIn + s.length) - Math.max(x.start, s.trimIn) > 0.05 ? [i] : []));

/** When a part says a sentence. */
export function sentenceSpan(s: PlacedSound, i: number): { from: number; to: number } {
  const zero = s.globalStart - s.trimIn;
  return { from: zero + Math.max(s.trimIn, s.sentences![i].start), to: zero + Math.min(s.trimIn + s.length, s.sentences![i].end) };
}

/** From its first word to its last: a pause at its ends may lie under another sentence. */
export function spokenSpan(s: PlacedSound): { from: number; to: number } {
  const on = sentencesOn(s);
  return on.length ? { from: sentenceSpan(s, on[0]).from, to: sentenceSpan(s, on[on.length - 1]).to } : { from: s.globalStart, to: s.globalStart + s.length };
}

/** Changes every part of a sound the same way. */
const changeParts = (t: TimelineData, id: string, change: (s: Sound, at: PlacedSound) => Sound[]): TimelineData =>
  partsOf(t, id).reduce((x, s) => changeSound(x, s.id, change), t);

export function patchSound(t: TimelineData, id: string, patch: Partial<Pick<Sound, "volume" | "muted" | "track" | "duck" | "fadeIn" | "fadeOut" | "clean" | "keys">>): TimelineData {
  const ids = partsOf(t, id).map((s) => s.id);
  return { ...t, sounds: t.sounds?.map((s) => (ids.includes(s.id) ? { ...s, ...patch } : s)) };
}

/** The time between the sounds before and after it on its lane. */
function roomFor(t: TimelineData, at: PlacedSound): { from: number; to: number } {
  const own = spokenSpan(at);
  const others = placedNow(t).filter((s) => s.id !== at.id && soundLane(s) === soundLane(at)).map(spokenSpan);
  return {
    from: Math.max(0, ...others.filter((s) => s.from < own.from).map((s) => s.to)),
    to: Math.min(isSong(at) ? Infinity : Math.max(own.to, layout(t).total), ...others.filter((s) => s.from > own.from).map((s) => s.from)),
  };
}

/** `start`, or as near to it as the sounds next to it leave room for. Of a voice, where its words start. */
export function limitedStart(t: TimelineData, id: string, start: number): number {
  const at = placedSound(t, id)!;
  const own = spokenSpan(at);
  const { from, to } = roomFor(t, at);
  const last = at.toEnd ? own.to - MIN_CUE : to - (own.to - own.from);
  const near = Math.min(last, Math.max(from, start));
  return last < from - 0.001 || (near - own.from) * (start - own.from) < 0 ? own.from : near;
}

/** Songs do not overlap; other sounds may. A voice moves with all its sentences. */
export function moveSound(t: TimelineData, id: string, start: number): TimelineData {
  const at = placedSound(t, id);
  if (!at) return t;
  const ids = partsOf(t, id).map((s) => s.id);
  const first = Math.min(...placedNow(t).filter((s) => ids.includes(s.id)).map((s) => s.globalStart));
  const by = isSong(at) ? limitedStart(t, id, start) - at.globalStart : Math.max(start - at.globalStart, -first);
  return Math.abs(by) < 0.001 ? t : changeParts(t, id, (s, x) => [{ ...s, ...startingAt(t, s, x.globalStart + by) }]);
}

/** The part of a voice that says a sentence. */
export const partSaying = (t: TimelineData, id: string, index: number) => partsOf(t, id).find((s) => sentencesOn(s).includes(index));

/** How many seconds from its own place in the voice a sentence is. */
export const sentenceShift = (t: TimelineData, id: string, index: number) => partSaying(t, id, index)?.shift ?? 0;

/** `t` with a sentence as a part of its own. */
export function cutOut(t: TimelineData, id: string, index: number): { timeline: TimelineData; part: string } | null {
  const s = partSaying(t, id, index);
  if (!s) return null;
  const on = sentencesOn(s);
  const next = on[on.indexOf(index) + 1];
  const before = next === undefined ? t : cutAt(t, s.id, s.sentences![next].start - s.trimIn, voiceKey(s)).timeline;
  return on[0] === index ? { timeline: before, part: s.id } : cutAt(before, s.id, s.sentences![index].start - s.trimIn, voiceKey(s));
}

const posOf = (s: Sound) => s.link?.at ?? s.start ?? 0;

/** Parts of a voice that follow each other as in its file are one again. */
function joined(t: TimelineData, id: string): TimelineData {
  const into = new Map<string, string>();
  const kept = partsOf(t, id).reduce<Sound[]>((all, s) => {
    const a = all[all.length - 1];
    const follows = a && Math.abs(a.trimIn + a.length - s.trimIn) < 0.002 && Math.abs(posOf(a) + a.length - posOf(s)) < 0.002 && a.link?.clip === s.link?.clip;
    if (!follows) return [...all, s];
    into.set(s.id, a.id);
    return [...all.slice(0, -1), { ...a, length: ms(a.length + s.length) }];
  }, []);
  if (!into.size) return t;
  return {
    ...t,
    sounds: t.sounds!.flatMap((s) => (into.has(s.id) ? [] : [kept.find((x) => x.id === s.id) ?? s])),
    subtitles: t.subtitles.map((c) => (into.has(c.voice!) ? { ...c, voice: into.get(c.voice!) } : c)),
  };
}

/** A clip whose voice is back where it was made is as made, if that changes nothing now. */
function asMade(t: TimelineData, clip?: string): TimelineData {
  const seg = t.segments.find((s) => s.id === clip);
  if (!seg) return t;
  const back = editClip(t, seg.id, {});
  return Math.abs(clipLength(back, back.segments.find((s) => s.id === clip)!) - clipLength(t, seg)) < 0.001 ? back : t;
}

/** Moves one sentence so that its words start at `start`, as far as the voices beside it leave room. */
export function moveSentence(t: TimelineData, id: string, index: number, start: number): TimelineData {
  const cut = cutOut(t, id, index);
  if (!cut) return t;
  const by = ms(limitedStart(cut.timeline, cut.part, start) - spokenSpan(placedSound(cut.timeline, cut.part)!).from);
  if (Math.abs(by) < 0.001) return t;
  const moved = changeSound(cut.timeline, cut.part, ({ shift, ...s }, at) => {
    const now = ms((shift ?? 0) + by);
    return [{ ...s, ...startingAt(t, s, at.globalStart + by), ...(now ? { shift: now } : {}) }];
  });
  return asMade(joined(moved, id), partsOf(moved, id)[0].link?.clip);
}

export function resetSentence(t: TimelineData, id: string, index: number): TimelineData {
  const at = placedSound(t, partSaying(t, id, index)?.id ?? "");
  return at ? moveSentence(t, id, index, spokenSpan(at).from - (at.shift ?? 0)) : t;
}

/** Leaves a sentence out. Its subtitle stays in the video. */
export function removeSentence(t: TimelineData, id: string, index: number): TimelineData {
  const cut = cutOut(t, id, index);
  return cut ? removePart(cut.timeline, cut.part) : t;
}

/** A song from that second of its file, which starts again when it ends; its keyframes stay where they are heard. */
function fromSecond(s: Sound, seconds: number): Pick<Sound, "trimIn" | "keys"> {
  const trimIn = ms(s.duration ? ((seconds % s.duration) + s.duration) % s.duration : Math.max(0, seconds));
  return { trimIn, ...(s.keys ? { keys: shifted(s.keys, trimIn - seconds) } : {}) };
}

export function trimSound(t: TimelineData, id: string, edge: "start" | "end", time: number): TimelineData {
  const parts = partsOf(t, id);
  return changeSound(t, parts[edge === "start" ? 0 : parts.length - 1]?.id, (s, at) => {
    const rate = s.speed || 1;
    const end = at.globalStart + s.length;
    if (isSong(s)) {
      const { from, to } = roomFor(t, at);
      if (edge === "end") return [{ ...s, toEnd: undefined, length: ms(Math.max(MIN_CUE, Math.min(to, time) - at.globalStart)) }];
      const start = Math.min(end - MIN_CUE, Math.max(time, from));
      return [{ ...s, start: ms(start), ...fromSecond(s, s.trimIn + start - at.globalStart), length: ms(end - start) }];
    }
    if (edge === "end") return [{ ...s, length: ms(Math.min((s.duration - s.trimIn) / rate, Math.max(MIN_CUE, time - at.globalStart))) }];
    const start = Math.min(end - MIN_CUE, Math.max(time, at.globalStart - s.trimIn / rate, 0));
    return [{ ...s, ...startingAt(t, s, start), trimIn: ms(s.trimIn + (start - at.globalStart) * rate), length: ms(end - start) }];
  });
}

/** Its first `trimIn` seconds are left out, and it starts where it did. */
export const playFrom = (t: TimelineData, id: string, trimIn: number): TimelineData =>
  changeSound(t, id, (s) => [{ ...s, trimIn, length: isSong(s) ? s.length : ms(Math.min(s.length, (s.duration - trimIn) / (s.speed || 1))) }]);

/** Cuts a sound in two, `at` seconds after its start. `group`: the voice both stay parts of. */
function cutAt(t: TimelineData, id: string, at: number, group?: string): { timeline: TimelineData; part: string } {
  const part = newId();
  const s = placedSound(t, id)!;
  const from = isSong(s) ? fromSecond(s, s.trimIn + at) : { trimIn: ms(s.trimIn + at * (s.speed || 1)) };
  const cut = from.trimIn;
  const next = changeSound(t, id, (x) => [
    { ...x, toEnd: undefined, length: ms(at) },
    { ...x, ...startingAt(t, x, s.globalStart + at), id: part, group, ...from, length: ms(s.length - at) },
  ]);
  return { timeline: { ...next, subtitles: t.subtitles.map((c) => (c.voice === id && (c.start + c.end) / 2 >= cut ? { ...c, voice: part } : c)) }, part };
}

/** Cuts a sound in two at timeline `time`; null if the cut is not inside it or leaves a piece under MIN_CUE.
 * What a voice says after the cut is a voice of its own. */
export function splitSound(t: TimelineData, id: string, time: number): TimelineData | null {
  const ids = partsOf(t, id).map((s) => s.id);
  const s = placedNow(t).filter((x) => ids.includes(x.id) && time - x.globalStart >= MIN_CUE && x.globalStart + x.length - time >= MIN_CUE).pop();
  if (!s) return null;
  const { timeline, part } = cutAt(t, s.id, time - s.globalStart);
  const after = ids.slice(ids.indexOf(s.id) + 1);
  const sounds = timeline.sounds!.map((x) => {
    if (after.includes(x.id)) return { ...x, group: part, fadeIn: undefined };
    return x.id === part ? { ...x, fadeIn: undefined } : ids.includes(x.id) ? { ...x, fadeOut: undefined } : x;
  });
  return { ...timeline, sounds };
}

export const unlinkSound = (t: TimelineData, id: string): TimelineData => changeParts(t, id, ({ link: _link, voiceStart: _render, ...s }, at) => [{ ...s, start: ms(at.globalStart) }]);

/** Links a sound to the clip under its start. */
export function linkSound(t: TimelineData, id: string): TimelineData {
  const s = placedSound(t, partsOf(t, id)[0]?.id);
  const p = s && segmentAt(layout(t).placed, s.globalStart);
  if (!s || !p) return t;
  const kept = isVoice(s) ? keepLength(t, p.seg.id) : t;
  return changeParts(kept, id, ({ start: _start, voiceStart: _render, ...x }, at) => [{ ...x, link: { clip: p.seg.id, at: ms(at.globalStart - p.start) } }]);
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
export const removeSound = (t: TimelineData, id: string): TimelineData => partsOf(t, id).reduce((x, s) => removePart(x, s.id), t);

export function removePart(t: TimelineData, id: string): TimelineData {
  const next = changeSound(setCuesLinked(t, t.subtitles.filter((c) => c.voice === id).map((c) => c.id), false), id, () => []);
  return { ...next, subtitles: next.subtitles.filter((c) => c.voice !== id) };
}

/** A copy of a sound right after the original, on its lane or else on the first audio layer with nothing playing then.
 * Of a song, as much as there is room for before the next one or the end; null if there is none. */
export function duplicateSound(t: TimelineData, id: string): { timeline: TimelineData; sound: Sound } | null {
  const ids = partsOf(t, id).map((s) => s.id);
  const parts = placedNow(t).filter((s) => ids.includes(s.id));
  if (!parts.length) return null;
  const from = Math.min(...parts.map((s) => s.globalStart));
  const length = Math.max(...parts.map((s) => s.globalStart + s.length)) - from;
  const start = from + length;
  const copy = newId();
  const song = isSong(parts[0]);
  const room = song ? Math.min(roomFor(t, parts[0]).to, layout(t).total) - start : Infinity;
  if (room < MIN_CUE) return null;
  const track = song ? parts[0].track : freeTrack(t, start, length, parts[0].track);
  const timeline = changeParts(t, id, (x, at) => [
    t.sounds!.find((o) => o.id === x.id)!,
    { ...x, ...startingAt(t, x, at.globalStart + length), ...(x.id === ids[0] ? { id: copy, group: undefined } : { id: newId(), group: copy }), track, length: ms(Math.min(room, x.length)) },
  ]);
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

/** The first song covers the whole video, unless it is not to (`whole`). Another starts at `time`, ends the one playing there or takes its place where
 * that starts, and plays until the next one or to the end. */
export function addSong(now: TimelineData, file: Footage & { credit?: string }, time: number, whole = true): { timeline: TimelineData; sound: Sound } {
  const t = now.hidden?.includes("music") ? showTrack(withoutSongs(now), "music") : now;
  const { total } = layout(t);
  const songs = placedNow(t).filter(isSong);
  const at = (whole && !songs.length) || time < MIN_CUE || time > total - MIN_CUE ? 0 : time;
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

export const isOverviewVoice = (s: Sound) => isVoice(s) && /00_overview_narration/.test(s.path);

export function linkedSounds(t: TimelineData, clipIds: string[]): Sound[] {
  const overview = t.segments.some((s) => s.kind === "overview" && !s.cont && clipIds.includes(s.id));
  // The render starts the overview's voice on the intro, so without a link; it is still the overview's.
  const rendered = (s: Sound) => isOverviewVoice(s) && (s.voiceStart === undefined || isUnmoved(s));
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
  const now = t.segments.find((s) => s.id === id);
  if (now && patch.speed === speedOf(now)) return t;
  return withClip(t, id, ({ heldLength: _held, ownLength: _own, ...s }) => {
    const seg = { ...s, ...patch };
    const whole = seg.trimIn < 0.01 && seg.trimOut > seg.videoDuration - 0.01 && speedOf(seg) === 1;
    const asMade = whole && !t.sounds?.some((x) => isVoice(x) && x.link?.clip === id && (!!x.shift || !isUnmoved(x, seg)));
    return asMade ? seg : { ...seg, ownLength: true };
  });
}

/** A copy of a clip after it, with its own sound but not its narration. */
export function duplicateClip(t: TimelineData, id: string): { timeline: TimelineData; id: string } | null {
  const i = t.segments.findIndex((s) => s.id === id);
  if (i < 0) return null;
  const { cont: _cont, ownLength: _own, ...seg } = t.segments[i];
  const copy = { ...seg, id: newId(), fadeIntoNext: 0, transition: undefined };
  const segments = [...t.segments];
  segments.splice(i + 1, 0, copy);
  const sounds = t.sounds?.flatMap((s) => (s.follows && s.link?.clip === id ? [s, { ...s, id: newId(), link: { ...s.link, clip: copy.id } }] : [s]));
  return { timeline: { ...t, segments, ...(sounds ? { sounds } : {}) }, id: copy.id };
}

/** The part that says a subtitle; of a voice and its copy, the first. `parts`: as the file says them. */
const partFor = (all: Sound[], c: Pick<TimedText, "start" | "end">) => {
  const parts = all.some((s) => !s.only) ? all.filter((s) => !s.only) : all;
  return parts.reduce((a, b) => (b.trimIn > a.trimIn && b.trimIn <= (c.start + c.end) / 2 ? b : a)).id;
};

/** Subtitles in a voice's own time, put on the one of its parts that says them, in place of the narration's own. A copy
 * of the voice that has subtitles gets them too. */
export function withVoiceLines(t: TimelineData, ids: string[], lines: (TimedText & Partial<SubtitleCue>)[]): TimelineData {
  const parts = t.sounds!.filter((s) => ids.includes(s.id)).sort((a, b) => a.trimIn - b.trimIn);
  const had = new Set(t.subtitles.filter((c) => !c.track).map((c) => c.voice));
  const copies = (c: TimedText, first: string) => parts.filter((s) => s.id !== first && had.has(s.id) && says(s, (c.start + c.end) / 2));
  return {
    ...t,
    subtitles: [
      ...t.subtitles.filter((c) => c.track || !c.voice || !ids.includes(c.voice)),
      ...lines.flatMap(({ segmentId: _clip, ...c }) => {
        const first = partFor(parts, c);
        return [{ ...c, id: c.id ?? newId(), voice: first }, ...copies(c, first).map((s) => ({ ...c, id: newId(), voice: s.id }))];
      }),
    ],
  };
}

/** Which sentence of the last recording each new one is, -1 for none: by its words, else the one in its place that is not
 * said any more. A script with none of the old sentences is a new one. */
function sameSentences(old: Sentence[], now: Sentence[]): number[] {
  const left = new Set(old.keys());
  const found = now.map((s) => {
    const i = [...left].find((k) => old[k].text === s.text) ?? -1;
    left.delete(i);
    return i;
  });
  if (left.size === old.length) return found;
  let last = -1;
  return found.map((i) => (i < 0 && !left.delete(last + 1) ? -1 : (last = i < 0 ? last + 1 : i)));
}

/** The parts of a voice in its new recording. A moved sentence stays at its second, a new one follows the one before it,
 * and one that was taken out stays out. */
function bySentence(t: TimelineData, all: Sound[], now: Sentence[], duration: number): Sound[] {
  const parts = [...all].sort((a, b) => a.trimIn - b.trimIn);
  const old = parts.find((s) => s.sentences)!.sentences!;
  const was = sameSentences(old, now);
  const inOrder = was.every((i, j) => i < 0 || was.slice(0, j).every((k) => k < i));
  // The seconds of a sentence that a cut leaves out at its start and lets through until.
  const cut = (s: Sound, i: number) => ({
    from: i < 0 ? 0 : Math.max(0, s.trimIn - old[i].start),
    to: i < 0 || s.trimIn + s.length > old[i].end - 0.01 ? Infinity : s.trimIn + s.length - old[i].start,
  });
  const by = now.map((x, j) => (was[j] < 0 ? [] : parts.filter((s) => sentencesOn(s).includes(was[j]) && cut(s, was[j]).from < x.end - x.start - MIN_CUE)));
  const known = by.map((x) => x.filter((s) => !s.only));
  const start = parts.find((s) => !s.only)?.trimIn;
  // Of the voice and of its copies; one copied sentence is the one in its place when the whole script is new.
  const firsts = (j: number) => parts.filter((s) => (s.only ? was.every((i) => i < 0) && sentencesOn(s)[0] === j : s.trimIn === start));
  now.forEach((_, j) => {
    if (was[j] >= 0) return;
    const before = known.reduce((last, x, k) => (k < j && x.length ? k : last), -1);
    const k = before >= 0 ? before : known.findIndex((x) => x.length);
    if (k < 0) return void (by[j] = firsts(j));
    const whole = known[k].filter((s) => (before >= 0 ? cut(s, was[k]).to === Infinity : cut(s, was[k]).from < 0.01));
    by[j] = whole.length ? whole : known[k].slice(-1);
  });
  if (!by.some((x) => x.length)) by.forEach((_, j) => (by[j] = firsts(j)));

  return [...new Set(parts.map(voiceKey))].flatMap((key) => {
    const runs: { s: Sound; a: number; b: number }[] = []; // sentences a..b in one piece
    now.forEach((_, j) => {
      const s = by[j].find((x) => voiceKey(x) === key);
      const run = runs[runs.length - 1];
      if (s && run?.s === s && run.b === j - 1) run.b = j;
      else if (s) runs.push({ s, a: j, b: j });
    });
    if (!runs.length) return [];
    const from = ({ s, a }: (typeof runs)[0]) => now[a].start + cut(s, was[a]).from;
    const first = parts.find((s) => voiceKey(s) === key)!;
    const own = posOf(first) - (first.shift ?? 0);
    const zero = own - (isUnmoved(first, t.segments.find((x) => x.id === first.link?.clip)) ? first.trimIn : from(runs[0]));
    const moved = new Map<string, number>();
    let shift = 0;
    let end = -Infinity;
    return runs.map((run) => {
      const { s, b } = run;
      const start = from(run);
      const to = Math.min(now[b].end, now[b].start + cut(s, was[b]).to);
      const until = to < now[b].end ? to : now[b + 1]?.start ?? duration;
      const again = moved.has(s.id);
      if (!again) moved.set(s.id, !s.shift ? 0 : inOrder ? posOf(s) - zero - start : s.shift);
      // Where it would run into the one before, it follows that one with the pause it was recorded with.
      const wanted = moved.get(s.id)!;
      shift = ms(zero + start + wanted < end - 0.001 ? shift : wanted);
      end = zero + shift + to;
      const { shift: _was, ...rest } = s;
      const at = ms(zero + start + shift);
      return {
        ...rest, ...(again ? { id: newId(), group: key } : {}), ...(s.link ? { link: { ...s.link, at } } : { start: at }),
        trimIn: ms(start), length: ms(until - start), duration, sentences: now, ...(shift ? { shift } : {}),
      };
    });
  });
}

/** The parts of each voice as one piece in its own place: their cuts say nothing in a recording whose sentences are not known. */
function uncut(t: TimelineData, parts: Sound[]): TimelineData {
  const first = new Map<string, Sound>();
  const into = new Map<string, string>();
  for (const s of [...parts].sort((a, b) => a.trimIn - b.trimIn)) {
    const a = first.get(voiceKey(s));
    if (a) into.set(s.id, a.id);
    const { shift = 0, ...own } = a ?? s;
    first.set(voiceKey(s), a ? { ...own, ...placedBy(own, -shift), length: ms(s.trimIn + s.length - a.trimIn) } : s);
  }
  const made = new Map([...first.values()].map((s) => [s.id, s]));
  return {
    ...t,
    sounds: t.sounds!.flatMap((s) => (into.has(s.id) ? [] : [made.get(s.id) ?? s])),
    subtitles: t.subtitles.map((c) => (into.has(c.voice!) ? { ...c, voice: into.get(c.voice!) } : c)),
  };
}

const placedBy = (s: Sound, by: number) => (s.link ? { link: { ...s.link, at: ms(s.link.at + by) } } : { start: ms(s.start! + by) });

/** Gives the parts `ids` of a sound its new recording. Place, volume and mute stay. A voice whose sentences are known
 * keeps them where they were; of any other, a trim inside the new file stays and an end that was not trimmed goes on to the new end. */
export function withNewVoice(now: TimelineData, ids: string[], file: Pick<Sound, "path" | "duration" | "subtitleFile" | "sentences">, lines?: (TimedText & Partial<SubtitleCue>)[]): TimelineData {
  let t = now;
  let parts = t.sounds?.filter((s) => ids.includes(s.id)) ?? [];
  if (!parts.length) return t;
  const none = file.sentences?.length === 0; // made just now, and they could not be told
  const sentences = none ? undefined : file.sentences;
  const old = parts.find((s) => s.sentences)?.sentences;
  if (old && !sentences && (none || (file.duration && Math.abs(file.duration - parts[0].duration) > 0.01))) {
    t = uncut(t, parts);
    parts = t.sounds!.filter((s) => ids.includes(s.id));
  }
  if (old && sentences && JSON.stringify(old) !== JSON.stringify(sentences)) {
    const name = { path: file.path, ...(file.subtitleFile ? { subtitleFile: file.subtitleFile } : {}) };
    const made = bySentence(t, parts, sentences, file.duration || parts[0].duration).map((s) => ({ ...s, ...name }));
    const keys = new Map(parts.map((s) => [s.id, voiceKey(s)]));
    let next: TimelineData = {
      ...t,
      sounds: t.sounds!.flatMap((s) => (s !== parts[0] ? (ids.includes(s.id) ? [] : [s]) : made)),
      subtitles: t.subtitles.flatMap((c) => {
        const same = made.filter((s) => voiceKey(s) === keys.get(c.voice!));
        if (!same.length && parts.some((s) => s.id === c.voice && s.only)) return []; // its sentence is gone from the script
        return [keys.has(c.voice!) && made.length ? { ...c, voice: partFor(same.length ? same : made, c) } : c];
      }),
    };
    for (const s of made) next = joined(next, s.id);
    return lines && made.length ? withVoiceLines(next, made.map((s) => s.id).filter((id) => next.sounds!.some((s) => s.id === id)), lines) : next;
  }
  const { path, subtitleFile } = file;
  const cut = new Map(
    parts.map((s) => {
      const duration = file.duration || s.duration; // 0: it could not be measured
      const { sentences: was, ...rest } = s;
      const same = s.follows || Math.abs(duration - s.duration) < 0.01;
      const known = sentences ?? (same && !none ? was : undefined);
      const named = { ...rest, path, duration, ...(subtitleFile ? { subtitleFile } : {}), ...(known ? { sentences: known } : {}) };
      if (same) return [s.id, { ...named, duration: s.follows ? duration : s.duration }];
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
  const left = parts.map((s) => s.id).filter((id) => !gone.includes(id));
  const next = {
    ...t,
    sounds: t.sounds!.flatMap((s) => (gone.includes(s.id) ? [] : [cut.get(s.id) ?? s])),
    subtitles: gone.length ? t.subtitles.map((c) => (gone.includes(c.voice!) ? { ...c, voice: left[left.length - 1] } : c)) : t.subtitles,
  };
  return lines ? withVoiceLines(next, left, lines) : next;
}

/** The voices that run into the next one. */
export function overlappingVoices(sounds: PlacedSound[]): Set<string> {
  const voices = sounds.filter((s) => isVoice(s) && !s.muted).map((s) => ({ id: s.id, ...spokenSpan(s) })).sort((a, b) => a.from - b.from);
  return new Set(voices.filter((s, i) => i + 1 < voices.length && voices[i + 1].from < s.to - 0.01).map((s) => s.id));
}
