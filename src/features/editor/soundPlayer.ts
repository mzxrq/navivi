import { sentencesOn, sentenceSpan } from "./audio";
import { volumeAt } from "./keyed";
import { fadeAt, type HeardSound, isVoice } from "./model";

// A sound is loaded this long before it starts, so it does not start late.
const AHEAD = 3;

const DUCKED = 0.13; // how loud the export leaves music under a voice at 100% (measured; tuning.MUSIC_DUCK_COMPRESSOR)
const BACK = 1; // s until it is as loud as before

/** What a sound's volume is multiplied by for the voices heard with it, so the preview has the balance of the export. */
export function besideVoices(s: HeardSound, sounds: HeardSound[], time: number): number {
  if (isVoice(s)) return 1;
  let ducked = 1;
  let loudest = 1; // a voice above 100% can only be played at 100% here
  for (const v of sounds) {
    if (!isVoice(v) || time < v.globalStart || time >= v.globalStart + v.length + BACK) continue;
    const end = v.globalStart + v.length;
    const level = (at: number) => volumeAt(v, at) * fadeAt(v, at);
    if (time < end) loudest = Math.max(loudest, level(time));
    const said = sentencesOn(v);
    if (!s.duck) continue;
    for (const { from, to } of said.length ? said.map((i) => sentenceSpan(v, i)) : [{ from: v.globalStart, to: end }]) {
      if (time < from || time >= to + BACK) continue;
      const low = Math.min(1, DUCKED * level(Math.min(time, to - 0.01)) ** -0.875);
      ducked = Math.min(ducked, low + (1 - low) * (Math.max(0, time - to) / BACK));
    }
  }
  return ducked / loudest;
}

/** Plays a timeline's sounds, each in an element of its own while it is needed. */
export function soundPlayer(make: () => HTMLAudioElement = () => new Audio()) {
  const els = new Map<string, HTMLAudioElement>();
  const pause = () => els.forEach((el) => el.pause());
  const release = (id: string) => {
    els.get(id)!.pause();
    els.get(id)!.removeAttribute("src");
    els.delete(id);
  };
  return {
    sync(sounds: HeardSound[], time: number, playing: boolean, url: (path: string) => string) {
      const near = sounds.filter((s) => time >= s.globalStart - AHEAD && time < s.globalStart + s.length);
      for (const id of [...els.keys()]) if (!near.some((s) => s.id === id)) release(id);
      for (const s of near) {
        let el = els.get(s.id);
        const src = url(s.path);
        if (!el) {
          el = make();
          el.preload = "auto";
          el.loop = s.role === "music";
          els.set(s.id, el);
        }
        if (el.dataset.src !== src) {
          el.src = src;
          el.dataset.src = src;
        }
        // Capped at 100% here; the export plays a louder one louder (besideVoices keeps the balance). (A Web Audio gain for >100% silenced elements in the app window, 2026-11-13.)
        el.volume = Math.min(1, Math.max(0, volumeAt(s, time) * fadeAt(s, time) * besideVoices(s, sounds, time)));
        const rate = s.speed || 1;
        if (el.playbackRate !== rate) el.playbackRate = rate;
        const on = playing && time >= s.globalStart;
        const heard = s.trimIn + Math.max(0, time - s.globalStart) * rate;
        const round = s.role === "music" ? s.duration || el.duration || Infinity : Infinity;
        const want = round < Infinity ? heard % round : heard;
        const off = Math.abs(el.currentTime - want);
        if (Math.min(off, round - off) > (on ? 0.35 : 0.03)) el.currentTime = want;
        if (on) el.play().catch(() => undefined);
        else el.pause();
      }
    },
    pause,
    clear: () => [...els.keys()].forEach(release),
  };
}
