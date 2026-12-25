import { addSong, cutOut, linkedSounds, linkSound, partsOf, removeClips, removePart, removeSound } from "./audio";
import {
  anchorCue, freeTrack, isSong, layout, MIN_CUE, newId, placeCue, placedCues, placedSounds, segmentAt, showTrack, soundLane,
  type Overlay, type PlacedCue, type PlacedSound, type Segment, type Sound, type SubtitleCue, type TextClip, type TimelineData,
} from "./model";
import type { Selection } from "./TimelinePane";

/** What Copy took, as it was then: what happens to the originals later does not matter. */
export type Copied =
  | { type: "segment"; segment: Segment; sounds: Sound[]; cues: SubtitleCue[]; texts: TextClip[]; overlays: Overlay[] }
  | { type: "sound"; sounds: PlacedSound[]; cues: SubtitleCue[] }
  | { type: "text"; text: TextClip }
  | { type: "overlay"; overlay: Overlay; shown: number }
  | { type: "cue"; cues: PlacedCue[] };

const cueIds = (s: Selection) => (s?.type === "cue" ? (s.ids ?? [s.id]) : []);

/** The sounds a selection is, and the timeline they are in: a sentence is cut out of its voice first. */
function selectedSounds(t: TimelineData, s: { id: string; sentence?: number }): { timeline: TimelineData; ids: string[] } | null {
  if (s.sentence === undefined) return { timeline: t, ids: partsOf(t, s.id).map((x) => x.id) };
  const cut = cutOut(t, s.id, s.sentence);
  return cut && { timeline: cut.timeline, ids: [cut.part] };
}

/** null for what cannot be copied: nothing, or a walk's own card. */
export function copied(t: TimelineData, s: Selection): Copied | null {
  const { placed } = layout(t);
  if (s?.type === "segment") {
    const p = placed.find((x) => x.seg.id === s.id);
    if (!p) return null;
    const { cont: _cont, ...seg } = p.seg;
    const linked = linkedSounds(t, [s.id]);
    const sounds = linked.map(({ start, voiceStart: _render, ...x }) => (x.link ? x : { ...x, link: { clip: s.id, at: start! - p.start } }));
    return {
      type: "segment",
      // The overview's voice did not make its clip longer.
      segment: linked.some((x) => !x.link) ? { ...seg, ownLength: true } : seg,
      sounds,
      cues: t.subtitles.filter((c) => (c.voice ? sounds.some((x) => x.id === c.voice) : c.segmentId === s.id)),
      texts: t.texts.filter((x) => x.segmentId === s.id),
      overlays: (t.overlays ?? []).filter((o) => o.segmentId === s.id),
    };
  }
  if (s?.type === "sound") {
    const from = selectedSounds(t, s);
    const alone = (x: PlacedSound): PlacedSound => (s.sentence === undefined ? x : { ...x, group: undefined, shift: undefined, fadeIn: undefined, fadeOut: undefined, only: true });
    const sounds = from ? placedSounds(from.timeline, layout(from.timeline).placed).filter((x) => from.ids.includes(x.id)).map(alone) : [];
    return sounds.length ? { type: "sound", sounds, cues: from!.timeline.subtitles.filter((c) => from!.ids.includes(c.voice!)) } : null;
  }
  if (s?.type === "text") {
    const text = t.texts.find((x) => x.id === s.id);
    return text ? { type: "text", text } : null;
  }
  if (s?.type === "overlay") {
    const overlay = t.overlays?.find((o) => o.id === s.id);
    const p = overlay && !overlay.card && placed.find((x) => x.seg.id === overlay.segmentId);
    return p ? { type: "overlay", overlay, shown: Math.min(overlay.end, p.length) - overlay.start } : null;
  }
  const cues = placedCues({ ...t, off: undefined, hidden: undefined }, placed).filter((c) => cueIds(s).includes(c.id));
  return cues.length ? { type: "cue", cues } : null;
}

/** The same new id for the same old one, also for a voice's `group`. */
function renamer() {
  const made = new Map<string, string>();
  return (id: string) => made.get(id) ?? made.set(id, newId()).get(id)!;
}

const renamed = (s: Sound, id: (old: string) => string): Sound => ({ ...s, id: id(s.id), ...(s.group ? { group: id(s.group) } : {}) });

/** A clip goes to the join nearest to `time`, anything else to `time`; null where there is no place for it. */
export function pasted(t: TimelineData, c: Copied, time: number): { timeline: TimelineData; selection: Selection } | null {
  const { placed, total } = layout(t);
  const id = renamer();
  const inside = (length: number) => Math.max(0, Math.min(time, total - length));

  if (c.type === "segment") {
    const joins = [0, ...placed.map((p) => p.start + p.length)];
    const at = joins.reduce((best, x, i) => (Math.abs(x - time) <= Math.abs(joins[best] - time) ? i : best), 0);
    const clip = id(c.segment.id);
    const on = <T extends { id: string }>(x: T) => ({ ...x, id: newId(), segmentId: clip });
    const segments = [...t.segments];
    segments.splice(at, 0, { ...c.segment, id: clip });
    let next: TimelineData = {
      ...t,
      segments,
      subtitles: [...t.subtitles, ...c.cues.map((x) => (x.voice ? { ...x, id: newId(), voice: id(x.voice) } : on(x)))],
      texts: [...t.texts, ...c.texts.map(on)],
      ...(c.overlays.length ? { overlays: [...(t.overlays ?? []), ...c.overlays.map(on)] } : {}),
    };
    for (const s of c.sounds) {
      const made = { ...renamed(s, id), link: { ...s.link!, clip } };
      const track = s.track < 0 ? s.track : freeTrack(next, joins[at] + made.link.at, s.length, s.track);
      next = { ...next, sounds: [...(next.sounds ?? []), { ...made, track }] };
    }
    return { timeline: next, selection: { type: "segment", id: clip } };
  }

  if (c.type === "sound" && isSong(c.sounds[0])) {
    if (time > total - MIN_CUE) return null;
    const { globalStart: _at, ...song } = c.sounds[0];
    const { timeline, sound } = addSong(t, { rel: song.path, name: song.label, duration: song.duration }, time, false);
    const made: Sound = { ...song, id: sound.id, start: sound.start, toEnd: song.toEnd && sound.toEnd, length: song.toEnd ? sound.length : Math.min(song.length, sound.length) };
    return { timeline: { ...timeline, sounds: timeline.sounds!.map((s) => (s.id === sound.id ? made : s)) }, selection: { type: "sound", id: sound.id } };
  }

  if (c.type === "sound") {
    const from = Math.min(...c.sounds.map((s) => s.globalStart));
    const length = Math.max(...c.sounds.map((s) => s.globalStart + s.length)) - from;
    const start = inside(length);
    const track = freeTrack(t, start, length, c.sounds[0].track);
    const sounds = c.sounds.map(({ globalStart, link: _link, follows: _follows, voiceStart: _render, ...s }) => ({ ...renamed(s, id), track, start: +(start + globalStart - from).toFixed(3) }));
    const key = sounds[0].id;
    const cues = c.cues.map((x) => ({ ...x, id: newId(), voice: id(x.voice!) }));
    const added: TimelineData = { ...t, sounds: [...(t.sounds ?? []), ...sounds], subtitles: [...t.subtitles, ...cues] };
    const shown = showTrack(added, soundLane(sounds[0]));
    return { timeline: c.sounds[0].link && placed.length ? linkSound(shown, key) : shown, selection: { type: "sound", id: key } };
  }

  if (!placed.length) return null;

  if (c.type === "text") {
    const { kind: _kind, burned_in: _drawn, ...text } = c.text;
    const length = text.end - text.start;
    const start = inside(length);
    const made = anchorCue<TextClip>(t, { ...text, id: newId() }, start, start + length);
    return { timeline: showTrack({ ...t, texts: [...t.texts, made] }, `text:${made.track ?? 0}`), selection: { type: "text", id: made.id } };
  }

  if (c.type === "overlay") {
    const p = segmentAt(placed, inside(c.shown))!;
    const start = +(inside(c.shown) - p.start).toFixed(3);
    const made = { ...c.overlay, id: newId(), segmentId: p.seg.id, start, end: start + c.overlay.end - c.overlay.start };
    return { timeline: showTrack({ ...t, overlays: [...(t.overlays ?? []), made] }, `video:${made.track ?? 0}`), selection: { type: "overlay", id: made.id } };
  }

  const from = Math.min(...c.cues.map((x) => x.globalStart));
  const by = inside(Math.max(...c.cues.map((x) => x.globalEnd)) - from) - from;
  const cues = c.cues.map(({ globalStart, globalEnd, voice: _voice, ...x }) => placeCue(t, { ...x, id: newId() }, globalStart + by, globalEnd + by));
  const shown = cues.reduce((x, cue) => showTrack(x, `subtitle:${cue.track ?? 0}`), { ...t, subtitles: [...t.subtitles, ...cues] });
  return { timeline: shown, selection: { type: "cue", id: cues[0].id, ids: cues.map((x) => x.id) } };
}

/** A copy of a title, a banner or subtitles right after the original. */
export function duplicated(t: TimelineData, s: Selection) {
  const c = copied(t, s);
  const { placed } = layout(t);
  if (c?.type === "text") return pasted(t, c, placed.find((p) => p.seg.id === c.text.segmentId)!.start + c.text.end);
  if (c?.type === "overlay") return pasted(t, c, placed.find((p) => p.seg.id === c.overlay.segmentId)!.start + c.overlay.start + c.shown);
  return c?.type === "cue" ? pasted(t, c, Math.max(...c.cues.map((x) => x.globalEnd))) : null;
}

/** `t` after Cut: a clip goes with its audio, a voice with its subtitles. */
export function withoutCopied(t: TimelineData, s: Selection): TimelineData {
  if (s?.type === "segment") return removeClips(t, [s.id], "delete");
  if (s?.type === "text") return { ...t, texts: t.texts.filter((x) => x.id !== s.id) };
  if (s?.type === "overlay") return { ...t, overlays: t.overlays?.filter((o) => o.id !== s.id) };
  if (s?.type === "sound") {
    const from = selectedSounds(t, s);
    if (!from) return t;
    const silent = { ...from.timeline, subtitles: from.timeline.subtitles.filter((c) => !from.ids.includes(c.voice!)) };
    return s.sentence === undefined ? removeSound(silent, s.id) : removePart(silent, from.ids[0]);
  }
  return { ...t, subtitles: t.subtitles.filter((c) => !cueIds(s).includes(c.id)) };
}
