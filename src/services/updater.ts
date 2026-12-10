import { listen } from "@tauri-apps/api/event";
import { call } from "./backend";
import { db } from "./db";

// In-app update state, shared by the title bar button, Settings > About and the update dialog.
// Rust side: src-tauri/src/commands/updater.rs.

export interface UpdateInfo {
  supported: boolean; // false for dev builds, NSIS installs and builds without an update key
  available: boolean;
  currentVersion: string;
  latestVersion: string;
  notes: string;
  size: number;
}

export interface UpdateState {
  info: UpdateInfo | null;
  phase: "idle" | "checking" | "downloading" | "ready" | "installing";
  percent: number;
  error: string;
  skipped: string;
  dialogOpen: boolean;
}

const CHECKED_AT = "update_last_checked_at";
const SKIPPED = "update_skipped_version";
export const CHECK_EVERY_MS = 24 * 60 * 60 * 1000;

let state: UpdateState = { info: null, phase: "idle", percent: 0, error: "", skipped: "", dialogOpen: false };
const listeners = new Set<() => void>();
const set = (patch: Partial<UpdateState>) => {
  state = { ...state, ...patch };
  listeners.forEach((l) => l());
};
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

export const getUpdate = () => state;
export const subscribeUpdate = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

/** An update the user has not skipped: what the title bar shows a button for. */
export const isOffered = (s: UpdateState) => Boolean(s.info?.available && s.info.latestVersion !== s.skipped);

export const openUpdateDialog = () => set({ dialogOpen: true, error: "" });
export const closeUpdateDialog = () => set({ dialogOpen: false });

/** `manual` ignores the once-a-day limit and reports errors; the automatic check stays silent (offline is normal). */
export async function checkForUpdate(manual = false) {
  if (state.phase !== "idle") return;
  try {
    set({ phase: "checking", error: "", skipped: (await db.appSettings.get<string>(SKIPPED)) ?? "" });
    const last = (await db.appSettings.get<number>(CHECKED_AT)) ?? 0;
    if (!manual && Date.now() - last < CHECK_EVERY_MS) return set({ phase: "idle" });
    const info = await call("check_for_update");
    set({ info, phase: "idle" });
    // Not stamped while an update is on offer, so the button is back on the next start.
    if (!isOffered(state)) await db.appSettings.set(CHECKED_AT, Date.now());
  } catch (e) {
    set({ phase: "idle", error: manual ? message(e) : "" });
  }
}

export async function skipUpdate() {
  const version = state.info?.latestVersion ?? "";
  set({ skipped: version, dialogOpen: false });
  await db.appSettings.set(SKIPPED, version).catch(console.error);
}

export async function downloadUpdate() {
  if (state.phase !== "idle") return;
  set({ phase: "downloading", percent: 0, error: "" });
  let unlisten: (() => void) | undefined;
  try {
    unlisten = await listen<{ downloaded: number; total: number }>("update-download-progress", ({ payload }) =>
      set({ percent: Math.floor((payload.downloaded / Math.max(1, payload.total)) * 100) }),
    );
    await call("download_update");
    set({ phase: "ready" });
  } catch (e) {
    set({ phase: "idle", error: message(e) });
  } finally {
    unlisten?.();
  }
}

/** Ends the app on success; on failure the error stays in the dialog. */
export async function installUpdate() {
  set({ phase: "installing", error: "", dialogOpen: true });
  try {
    await call("install_update");
  } catch (e) {
    // Back to idle: a setup file that failed its check is gone and has to be downloaded again.
    const error = message(e);
    set({ phase: error === "BUSY" ? "ready" : "idle", error });
  }
}
