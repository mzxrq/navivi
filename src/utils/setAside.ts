import { exists, remove, rename } from "@tauri-apps/plugin-fs";

// shortcut: one pending list app-wide, so switching project mid-redo settles the other project's files; key by project dir if that happens.
const pending = new Set<string>();
const old = (path: string) => `${path}.old`;

/** Moves a file a redo will make again out of the way, until settleAside says how the run went. */
export async function setAside(path: string): Promise<void> {
  try {
    if (!(await exists(path))) return;
    await rename(path, old(path));
    pending.add(path);
  } catch (e) {
    console.warn("Could not set a file aside:", e);
  }
}

/** A good run drops the old files; a failed or cancelled one puts back each file it did not remake. */
export async function settleAside(ok: boolean): Promise<void> {
  const paths = [...pending];
  pending.clear();
  for (const path of paths) {
    try {
      if (ok || (await exists(path))) await remove(old(path));
      else await rename(old(path), path);
    } catch (e) {
      console.warn("Could not settle a set-aside file:", e);
    }
  }
}
