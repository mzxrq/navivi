import { volumeAt } from "./keyed";
import { fadeAt, type HeardSound } from "./model";

// A sound is loaded this long before it starts, so it does not start late.
const AHEAD = 3;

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
        // Capped at 100% here; the export plays a louder one louder. (A Web Audio gain for >100% silenced elements in the app window, 2026-11-13.)
        el.volume = Math.min(1, Math.max(0, volumeAt(s, time) * fadeAt(s, time)));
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
