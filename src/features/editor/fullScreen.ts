import { useSyncExternalStore } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";

const ALLOWED = [" ", "arrowleft", "arrowright", "m", "f", "escape"];

/** In full screen the timeline is out of sight, so keys that change it do nothing. */
export const keyAllowedInFullScreen = (key: string) => ALLOWED.includes(key.toLowerCase());

class FullScreenStore {
  on = false;
  private listeners = new Set<() => void>();

  subscribe = (fn: () => void) => {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  };

  enter = () => this.set(true);
  exit = () => this.set(false);
  /** The page starts: after a reload (F5, a crash, hot reload) the window can still be full screen, with nothing left to end it. */
  start = () => this.tellWindow(false);

  private async set(on: boolean) {
    if (on === this.on) return;
    this.on = on;
    this.listeners.forEach((fn) => fn());
    await this.tellWindow(on);
  }

  private async tellWindow(on: boolean) {
    try {
      await getCurrentWindow().setFullscreen(on);
    } catch (e) {
      console.warn("The window could not change to or from full screen; the video still fills the window.", e);
    }
  }
}

export const fullScreen = new FullScreenStore();

export const useFullScreen = () => useSyncExternalStore(fullScreen.subscribe, () => fullScreen.on);
