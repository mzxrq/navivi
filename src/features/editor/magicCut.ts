import { isOverviewVoice, linkedSounds, moveSentence, moveSound, partsOf, removeClips, removeSound, resizeClip, sentenceSpan, sentencesOn, splitSound } from "./audio";
import { isOwn } from "./cleanAudio";
import { isHeard, isSong, isVoice, layout, placeCue, placedCues, placedOverlays, placedSounds, placedTexts, splitAt, voiceKey, type PlacedSound, type TimelineData } from "./model";
import type { Selection } from "./TimelinePane";

/** Seconds of a file. */
export interface Silence {
  start: number;
  end: number;
}
/** `sound`: a voice's key, quiet before the sentence `before`; or a recording, quiet in those seconds of its file. */
export type Pause = { sound: string; seconds: number } & ({ before: number } | Silence);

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
export const filesToHear = (t: TimelineData, scope: Selection) => [...new Map(inScope(t, scope).filter(isOwn).map((s) => [s.path, s])).values()];

/** A voice's sentences in the order they are heard. */
const spoken = (t: TimelineData, key: string) =>
  nowOf(t)
    .filter((s) => voiceKey(s) === key)
    .flatMap((s) => sentencesOn(s).map((index) => ({ index, ...sentenceSpan(s, index) })))
    .sort((a, b) => a.from - b.from);

/** The pauses over `longer` seconds between the words of what is selected, else of the whole video. One with something else over it is none. */
export function longPauses(t: TimelineData, scope: Selection, longer: number, silences: ReadonlyMap<string, Silence[]>): Pause[] {
  const { placed } = layout(t);
  const all = nowOf(t);
  const shown = [...placedTexts(t, placed), ...placedCues(t, placed).filter((c) => !c.voice)];
  const banners = placedOverlays(t, placed);
  const free = (s: PlacedSound, from: number, to: number) =>
    !all.some((x) => voiceKey(x) !== voiceKey(s) && !isSong(x) && !(isVoice(s) && x.follows) && x.globalStart < to && x.globalStart + x.length > from) &&
    // An own video's picture goes too, with what is on it.
    !(s.follows && (shown.some((x) => x.globalStart < to && x.globalEnd > from) || banners.some((o) => o.globalStart > from && o.globalStart < to)));

  const sounds = inScope(t, scope);
  const voices = [...new Map(sounds.filter((s) => isVoice(s) && !ofOverview(t, s)).map((s) => [voiceKey(s), s]))].flatMap(([key, s]) => {
    const said = spoken(t, key);
    return said.flatMap(({ index, from }, i) => {
      const before = said[i - 1]?.to ?? from;
      return from - before > longer && free(s, before, from) ? [{ sound: key, before: index, seconds: from - before }] : [];
    });
  });
  const recordings = sounds.filter(isOwn).flatMap((s) => {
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

/** Without `from` to `to`, seconds of the video, of an own video; null where a piece would be too short. */
function cutClip(t: TimelineData, clip: string, from: number, to: number): TimelineData | null {
  const first = splitAt(t, to);
  const both = first && splitAt(first, from);
  return both && removeClips(both, [both.segments[both.segments.findIndex((s) => s.id === clip) + 1].id], "delete");
}

/** Without them in a recording: what it says later, and the subtitles there, come earlier. `later`: its pieces after this one. */
function cutSound(t: TimelineData, id: string, from: number, to: number, later: string[]): TimelineData | null {
  const added = (a: TimelineData, b: TimelineData) => b.sounds!.find((s) => !a.sounds!.some((x) => x.id === s.id))!.id;
  const first = splitSound(t, id, to);
  const both = first && splitSound(first, id, from);
  if (!both) return null;
  later.unshift(added(t, first));
  const by = to - from;
  let next = removeSound(both, added(first, both));
  const pieces = nowOf(next).filter((s) => later.includes(s.id));
  const end = Math.max(...pieces.map((s) => s.globalStart + s.length));
  for (const s of pieces) next = moveSound(next, s.id, s.globalStart - by);
  const cues = new Map(placedCues(next, layout(next).placed).filter((c) => !c.voice && c.globalStart > (from + to) / 2 && c.globalStart < end).map((c) => [c.id, c]));
  return { ...next, subtitles: next.subtitles.map((c) => (cues.has(c.id) ? placeCue(next, c, cues.get(c.id)!.globalStart - by, cues.get(c.id)!.globalEnd - by) : c)) };
}

/** Those pauses `keep` seconds long. A stop's photo clip gets as much shorter as its voice, any other clip only by its own sound. */
export function magicCut(t: TimelineData, pauses: Pause[], keep: number): { timeline: TimelineData; saved: number; cuts: number } {
  let [timeline, saved, cuts] = [t, 0, 0];
  const bySound = new Map<string, Pause[]>();
  for (const p of pauses) if (p.seconds - keep >= LEAST) bySound.set(p.sound, [...(bySound.get(p.sound) ?? []), p]);
  for (const [id, own] of bySound) {
    const clip = partsOf(timeline, id)[0].link?.clip;
    if ("before" in own[0]) {
      const lengthOf = () => layout(timeline).placed.find((p) => p.seg.id === clip)?.length ?? 0;
      const length = lengthOf();
      let by = 0;
      for (const { index, from } of spoken(timeline, id)) {
        by += (own.find((p) => "before" in p && p.before === index)?.seconds ?? keep) - keep;
        if (by > 0) timeline = moveSentence(timeline, id, index, from - by);
      }
      if (timeline.segments.find((s) => s.id === clip)?.kind === "attraction") timeline = resizeClip(timeline, clip!, "out", length - by - lengthOf());
      saved += by;
      cuts += own.length;
      continue;
    }
    const later: string[] = [];
    for (const p of [...(own as (Pause & Silence)[])].sort((a, b) => b.start - a.start)) {
      const s = nowOf(timeline).find((x) => x.id === id)!;
      const rate = s.speed || 1;
      const from = s.globalStart + (p.start - s.trimIn) / rate + keep / 2;
      const to = s.globalStart + (p.end - s.trimIn) / rate - keep / 2;
      const next = s.follows ? cutClip(timeline, clip!, from, to) : cutSound(timeline, id, from, to, later);
      if (!next) continue;
      timeline = next;
      saved += to - from;
      cuts++;
    }
  }
  return { timeline, saved, cuts };
}
