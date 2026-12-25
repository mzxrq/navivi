import { useSyncExternalStore } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";

// The play position changes every frame; keeping it outside React state lets only the
// playhead, timecode and subtitle overlay re-render while it moves.
class PlayerStore {
  time = 0;
  playing = false;
  private listeners = new Set<() => void>();

  subscribe = (fn: () => void) => {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  };

  set(patch: { time?: number; playing?: boolean }) {
    let changed = false;
    if (patch.time !== undefined && patch.time !== this.time) {
      this.time = patch.time;
      changed = true;
    }
    if (patch.playing !== undefined && patch.playing !== this.playing) {
      this.playing = patch.playing;
      changed = true;
    }
    if (changed) this.listeners.forEach((fn) => fn());
  }
}

export const player = new PlayerStore();

let endRange = () => {};
/** Plays that part of the video and stops, unless something else is played meanwhile; without one, stops what it plays. */
export function playRange(from?: number, to = 0) {
  endRange();
  if (from === undefined) return player.set({ playing: false });
  player.set({ time: from, playing: true });
  endRange = player.subscribe(() => {
    if (player.playing && player.time >= from && player.time < to) return;
    endRange();
    if (player.time >= to && player.time < to + 1) player.set({ playing: false });
  });
}

export const usePlayerTime = () => useSyncExternalStore(player.subscribe, () => player.time);
export const usePlaying = () => useSyncExternalStore(player.subscribe, () => player.playing);

const isAbsolute = (p: string) => /^[a-zA-Z]:[\\/]/.test(p) || p.startsWith("/");

// A re-made clip keeps its file name: this changes with every new render so the webview loads it again.
let mediaVersion = Date.now();
export function refreshMedia(): void {
  mediaVersion = Date.now();
}

export const inProject = (projectDir: string, path: string) => (isAbsolute(path) ? path : `${projectDir}/${path}`);

export function mediaUrl(projectDir: string, path: string | undefined): string {
  if (!path) return "";
  return `${convertFileSrc(inProject(projectDir, path).replace(/\\/g, "/"))}?v=${mediaVersion}`;
}

export function formatTime(seconds: number, withTenths = true): string {
  const s = Math.max(0, seconds);
  const m = Math.floor(s / 60);
  const sec = s - m * 60;
  const whole = String(Math.floor(sec)).padStart(2, "0");
  return withTenths ? `${m}:${whole}.${Math.floor((sec % 1) * 10)}` : `${m}:${whole}`;
}
