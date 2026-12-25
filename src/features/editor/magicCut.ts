import { isOverviewVoice, linkedSounds, partsOf, resizeClip, sentenceSpan, sentencesOn, spokenSpan } from "./audio";
import { isHeard, isSong, isVoice, layout, newId, placedSounds, voiceKey, type PlacedSound, type Sound, type TimelineData } from "./model";
import type { Selection } from "./TimelinePane";

/** Seconds of a file. */
export interface Silence {
  start: number;
  end: number;
}
/** `sound`: a voice's key, quiet before the sentence `before`; or a recording, quiet in those seconds of its file. */
export type Pause = { sound: string; seconds: number } & ({ before: number } | Silence);

/** Not the sound of an own video: its quiet may be scenery. */
const isRecording = (s: Pick<Sound, "role">) => !s.role;

/** Whether Magic cut looks at it at all. */
export const hasPauses = (s: Pick<Sound, "role">) => isVoice(s) || isRecording(s);

const ms = (seconds: number) => +seconds.toFixed(3);
const LEAST = 0.05; // a pause that would lose less stays

const nowOf = (t: TimelineData) => placedSounds(t, layout(t).placed);

function inScope(t: TimelineData, scope: Selection): PlacedSound[] {
  const all = nowOf(t).filter((s) => isHeard(t, s));
  if (scope?.type === "segment") {
    const ids = linkedSounds(t, [scope.id]).map((s) => s.id);
    return all.filter((s) => ids.includes(s.id));
  }
  if (scope?.type !== "sound") return all;
  const ids = partsOf(t, scope.id).map((s) => s.id);
  return all.filter((s) => ids.includes(s.id));
}

const ofOverview = (t: TimelineData, s: PlacedSound) => isVoice(s) && (isOverviewVoice(s) || t.segments.find((x) => x.id === s.link?.clip)?.kind === "overview");

/** Whether there is an overview narration in it, which is left out. */
export const leavesOverview = (t: TimelineData, scope: Selection) => inScope(t, scope).some((s) => ofOverview(t, s));

/** The recordings whose silences `longPauses` needs. */
export const filesToHear = (t: TimelineData, scope: Selection) => [...new Map(inScope(t, scope).filter(isRecording).map((s) => [s.path, s])).values()];

/** The pauses that `keep` makes shorter, and by how much in all. */
const worthwhile = (pauses: Pause[], keep: number) => pauses.filter((p) => p.seconds - keep >= LEAST);
export function savedBy(pauses: Pause[], keep: number): { cuts: number; saved: number } {
  const cut = worthwhile(pauses, keep);
  return { cuts: cut.length, saved: cut.reduce((sum, p) => sum + p.seconds - keep, 0) };
}

/** A voice's sentences in the order they are heard. */
const spoken = (t: TimelineData, key: string) =>
  nowOf(t)
    .filter((s) => voiceKey(s) === key)
    .flatMap((s) => sentencesOn(s).map((index) => ({ index, ...sentenceSpan(s, index) })))
    .sort((a, b) => a.from - b.from);

/** The pauses over `longer` seconds between the words of what is selected, else of the whole video. One with something else over it is none. */
export function longPauses(t: TimelineData, scope: Selection, longer: number, silences: ReadonlyMap<string, Silence[]>): Pause[] {
  const all = nowOf(t);
  const free = (s: PlacedSound, from: number, to: number) =>
    !all.some((x) => voiceKey(x) !== voiceKey(s) && !isSong(x) && !x.follows && x.globalStart < to && x.globalStart + x.length > from);

  const sounds = inScope(t, scope);
  const voices = [...new Map(sounds.filter((s) => isVoice(s) && !ofOverview(t, s)).map((s) => [voiceKey(s), s]))].flatMap(([key, s]) => {
    const said = spoken(t, key);
    return said.flatMap(({ index, from }, i) => {
      const before = said[i - 1]?.to ?? from;
      return from - before > longer && free(s, before, from) ? [{ sound: key, before: index, seconds: from - before }] : [];
    });
  });
  const recordings = sounds.filter(isRecording).flatMap((s) => {
    const rate = s.speed || 1;
    const end = s.trimIn + s.length * rate;
    const at = (x: number) => s.globalStart + (x - s.trimIn) / rate;
    return (silences.get(s.path) ?? []).flatMap((q) => {
      const seconds = (q.end - q.start) / rate;
      const between = q.start > s.trimIn + LEAST && q.end < end - LEAST;
      return between && seconds > longer && free(s, at(q.start), at(q.end)) ? [{ sound: s.id, ...q, seconds }] : [];
    });
  });
  return [...voices, ...recordings];
}

/** A stretch of the video that is left out. */
interface Gap {
  at: number;
  seconds: number;
}
/** How much of the gaps is before `time`: what is there comes that much earlier. */
const before = (gaps: Gap[], time: number) => gaps.reduce((sum, g) => sum + Math.min(g.seconds, Math.max(0, time - g.at)), 0);

/** The pieces of a sound that `cuts` leaves, as seconds after its start with how much earlier each comes. */
function inPieces(s: PlacedSound, pieces: { from: number; to: number; early: number }[]): Sound[] {
  const { globalStart, ...sound } = s;
  const rate = s.speed || 1;
  return pieces.map(({ from, to, early }, i) => ({
    ...sound,
    ...(i ? { id: newId(), ...(isVoice(s) ? { group: voiceKey(s) } : { fadeIn: undefined }) } : {}),
    ...(i < pieces.length - 1 && !isVoice(s) ? { fadeOut: undefined } : {}),
    ...(s.link ? { link: { ...s.link, at: ms(s.link.at + from - early) } } : { start: ms(Math.max(0, globalStart + from - early)) }),
    ...(isVoice(s) ? { shift: ms((s.shift ?? 0) - early) || undefined } : {}),
    trimIn: ms(s.trimIn + from * rate),
    length: ms(to - from),
  }));
}

/** A voice with the gaps closed, cut where a sentence comes earlier than the one before it. */
function closerVoice(s: PlacedSound, gaps: Gap[]): Sound[] {
  const pieces = [{ from: 0, to: s.length, early: before(gaps, spokenSpan(s).from) }];
  for (const i of sentencesOn(s)) {
    const { from } = sentenceSpan(s, i);
    const last = pieces[pieces.length - 1];
    const early = before(gaps, from);
    if (early - last.early < 0.001) continue;
    last.to = from - s.globalStart;
    pieces.push({ from: last.to, to: s.length, early });
  }
  return inPieces(s, pieces);
}

/** A recording without the gaps. */
function withoutGaps(s: PlacedSound, gaps: Gap[]): Sound[] {
  const edges = [0, ...gaps.flatMap((g) => [g.at - s.globalStart, g.at + g.seconds - s.globalStart]), s.length];
  return inPieces(s, gaps.concat(gaps[0]).map((_, i) => ({ from: edges[2 * i], to: edges[2 * i + 1], early: before(gaps, s.globalStart + edges[2 * i]) })));
}

/** Subtitles, titles and banners between these seconds of the video come earlier with what is said there. */
function closerItems<T extends { segmentId?: string; start: number; end: number }>(items: T[], starts: Map<string, number>, gaps: Gap[], to = Infinity): T[] {
  return items.map((x) => {
    const zero = starts.get(x.segmentId!);
    if (zero === undefined || zero + x.start >= to) return x;
    return { ...x, start: ms(x.start - before(gaps, zero + x.start)), end: ms(x.end - before(gaps, zero + x.end)) };
  });
}

/** Those pauses `keep` seconds long. A stop's photo clip gets as much shorter as its voice, with all that is on it, and what has a time
 * of its own comes earlier; any other clip keeps its length. */
export function magicCut(t: TimelineData, pauses: Pause[], keep: number): TimelineData {
  const bySound = new Map<string, Pause[]>();
  for (const p of worthwhile(pauses, keep)) bySound.set(p.sound, [...(bySound.get(p.sound) ?? []), p]);
  for (const [id, own] of bySound) {
    const { placed } = layout(t);
    const sounds = placedSounds(t, placed);
    const changed = new Map<string, Sound[]>();
    if ("before" in own[0]) {
      const one = sounds.find((s) => voiceKey(s) === id)!;
      const on = placed.find((p) => p.seg.id === one.link?.clip);
      const photo = on?.seg.kind === "attraction";
      const gaps = spoken(t, id).flatMap(({ index, from }) => own.flatMap((p) => ("before" in p && p.before === index ? [{ at: from - p.seconds + keep, seconds: p.seconds - keep }] : [])));
      for (const s of sounds) {
        const same = s.path === one.path && s.link?.clip === one.link?.clip;
        if (s.follows || !(same || (photo && (!s.link || s.link.clip === on.seg.id)))) continue;
        if (isVoice(s)) changed.set(s.id, closerVoice(s, gaps));
        else {
          const [start, end] = [s.globalStart, s.globalStart + s.length].map((x) => x - before(gaps, x));
          changed.set(s.id, inPieces(s, [{ from: 0, to: s.length, early: s.globalStart - start }]).map((x) => (isSong(s) && !s.toEnd ? { ...x, length: ms(end - start) } : x)));
        }
      }
      if (on) t = resizeClip(t, on.seg.id, "out", photo ? -before(gaps, on.start + on.length) : 0); // 0: as long as it is now, whatever its voice does
      if (photo) {
        const starts = new Map([[on.seg.id, on.start]]);
        t = { ...t, texts: closerItems(t.texts, starts, gaps), subtitles: closerItems(t.subtitles, starts, gaps), ...(t.overlays ? { overlays: closerItems(t.overlays, starts, gaps) } : {}) };
      }
    } else {
      const s = sounds.find((x) => x.id === id)!;
      const at = (x: number) => s.globalStart + (x - s.trimIn) / (s.speed || 1);
      const gaps = (own as (Pause & Silence)[]).map((p) => ({ at: at(p.start) + keep / 2, seconds: p.seconds - keep })).sort((a, b) => a.at - b.at);
      changed.set(id, withoutGaps(s, gaps));
      const under = placed.filter((p) => p.start + p.length > s.globalStart);
      t = { ...t, subtitles: closerItems(t.subtitles, new Map(under.map((p) => [p.seg.id, p.start])), gaps, s.globalStart + s.length) };
    }
    const subtitles = t.subtitles.map((c) => {
      const pieces = changed.get(c.voice!);
      return pieces && pieces.length > 1 ? { ...c, voice: pieces.reduce((a, b) => (b.trimIn <= (c.start + c.end) / 2 ? b : a)).id } : c;
    });
    t = { ...t, subtitles, sounds: t.sounds!.flatMap((s) => changed.get(s.id) ?? [s]) };
  }
  return t;
}
