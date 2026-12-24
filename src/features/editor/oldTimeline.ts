import { cuesOntoVoices, freeTrack, stem, trimmedLength, type Segment, type Sound, type SubtitleCue, type TimelineData } from "./model";

/** A clip as saved before 2026-12-24: its voice and its own sound were fields of it. */
export interface OldSegment extends Omit<Segment, "ownLength"> {
  audio?: string;
  audioDuration?: number;
  audioOffset: number;
  audioStart?: number;
  voiceStart?: number;
  subtitleFile?: string;
  extraAudio?: string;
  extraVolume?: number;
  volume: number;
  muted: boolean;
}

export interface OldTimeline extends Omit<TimelineData, "segments" | "subtitles"> {
  segments: OldSegment[];
  subtitles: (Omit<SubtitleCue, "voice" | "segmentId"> & { segmentId: string; unlinked?: boolean })[];
}

export const isOldTimeline = (t: { segments: object[] }) => t.segments.some((s) => "audioOffset" in s);

const HOLD = 0.5;
const isFree = (s: OldSegment) => !!s.audio && s.audioStart !== undefined;
const source = (s: OldSegment) => s.replacedFrom ?? s.video;
const voiceEnd = (s: OldSegment) => (s.audio && !isFree(s) ? (s.audioOffset ?? 0) + (s.audioDuration ?? 0) + HOLD : 0);

// A split clip's voice ran on over the pieces after it, and any silent clips put between them.
function lastPiece(segments: OldSegment[], i: number): number {
  let last = i;
  for (let j = i + 1; j < segments.length && !segments[j].audio; j++) if (segments[j].cont && source(segments[j]) === source(segments[i])) last = j;
  return last;
}

function oldLengths(segments: OldSegment[]): { lengths: number[]; split: Set<number> } {
  const picture = (s: OldSegment) => Math.max(trimmedLength(s), s.heldLength ?? 0);
  const lengths = segments.map((s) => Math.max(picture(s), voiceEnd(s)));
  const split = new Set<number>();
  segments.forEach((s, i) => {
    const last = lastPiece(segments, i);
    if (!s.audio || last === i) return;
    for (let k = i; k <= last; k++) split.add(k);
    if (isFree(s)) return;
    lengths[i] = picture(s);
    // Pieces too short for the voice: the last one held its frame until the voice ended.
    lengths[last] += Math.max(0, voiceEnd(s) - lengths.slice(i, last + 1).reduce((a, b) => a + b, 0));
  });
  return { lengths, split };
}

export function fromOldTimeline(old: OldTimeline): TimelineData {
  const { lengths, split } = oldLengths(old.segments);
  const segments = old.segments.map((seg, i): Segment => {
    const { audio, audioDuration: _d, audioOffset, audioStart, voiceStart, subtitleFile: _f, extraAudio: _x, extraVolume: _xv, volume: _v, muted: _m, heldLength, ...rest } = seg;
    const clip = { ...rest, ...(audio && !seg.own ? { voiceFile: stem(audio) } : {}) };
    const moved = !!audio && (audioStart !== undefined ? audioStart !== voiceStart : !!seg.gen && (JSON.parse(seg.gen)[0] ?? 0) !== (audioOffset ?? 0));
    if (!moved && !split.has(i)) return { ...clip, ...(heldLength !== undefined ? { heldLength } : {}) };
    return { ...clip, ownLength: true, ...(lengths[i] > trimmedLength(seg) + 0.001 ? { heldLength: lengths[i] } : {}) };
  });

  let t: TimelineData = { ...old, segments, subtitles: [], sounds: [...(old.sounds ?? [])] };
  let start = 0;
  old.segments.forEach((s, i) => {
    const add = (sound: Omit<Sound, "id" | "label">) =>
      t.sounds!.push({ id: crypto.randomUUID(), label: sound.path.split(/[\\/]/).pop()!.replace(/\.[^.]+$/, ""), ...sound });
    if (s.audio) {
      const duration = s.audioDuration ?? 0;
      add({
        path: s.audio, track: -1, role: "voice", trimIn: 0, length: duration, duration, volume: s.volume ?? 1,
        ...(s.audioStart !== undefined ? { start: s.audioStart } : { link: { clip: s.id, at: s.audioOffset ?? 0 } }),
        ...(s.muted ? { muted: true } : {}),
        ...(s.subtitleFile ? { subtitleFile: s.subtitleFile } : {}),
        ...(s.voiceStart !== undefined ? { voiceStart: s.voiceStart } : {}),
      });
    }
    if (s.extraAudio) {
      const length = trimmedLength(s);
      add({
        path: s.extraAudio, track: freeTrack(t, start, length), role: "clip", follows: true, link: { clip: s.id, at: 0 },
        trimIn: s.trimIn, length, duration: s.videoDuration, volume: s.extraVolume ?? 0.5,
      });
    }
    start += lengths[i];
  });
  const stay = new Set(old.subtitles.filter((c) => c.unlinked).map((c) => c.id));
  t = { ...t, subtitles: old.subtitles.map(({ unlinked: _unlinked, ...c }) => c) };
  return cuesOntoVoices(t.sounds!.length ? t : { ...t, sounds: old.sounds }, stay);
}
