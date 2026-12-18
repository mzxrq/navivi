import type { ContextMenuState } from "../components/ui/ContextMenu";

/** The window events the app's parts talk through: the `detail` each one carries. */
export interface AppEvents {
  "select-anchor": { index: number | null };
  "enter-via-mode": { wpId: string };
  "exit-via-mode": void;
  "enter-draw-mode": { wpId: string };
  "focus-waypoint": { wpId: string };
  "elevation-hover": number[] | null;
  "preview-finished": void;
  "open-context-menu": ContextMenuState;
  "close-context-menus": void;
  "open-app-settings-tab": string;
  "assistant-attach": void;
  "export-project": { dir?: string; name?: string };
  "export-csv": void;
  "project-saved": { dir: string; saveAs?: boolean };
}

// So add/removeEventListener know each event's detail.
declare global {
  interface WindowEventMap extends AppEventMap {}
}
type AppEventMap = { [K in keyof AppEvents]: CustomEvent<AppEvents[K]> };

type Detail<K extends keyof AppEvents> = AppEvents[K] extends void ? [] : [detail: AppEvents[K]];

export function appEvent<K extends keyof AppEvents>(name: K, ...detail: Detail<K>): CustomEvent<AppEvents[K]> {
  return new CustomEvent(name, detail.length ? { detail: detail[0] as AppEvents[K] } : undefined);
}

export function emitAppEvent<K extends keyof AppEvents>(name: K, ...detail: Detail<K>): void {
  window.dispatchEvent(appEvent(name, ...detail));
}
