import { join } from "@tauri-apps/api/path";
import { exists, readDir, remove } from "@tauri-apps/plugin-fs";
import { fileSystem } from "../config/constants";
import { docsDir } from "../utils/docsDir";

const WEEK_MS = 7 * 24 * 3600 * 1000;

// A staged import folder is named for its creation time ("1733900000000" or "photos-1733900000000"); the project save copies
// what it needs, so anything older than a week is dead weight. Folders with any other name are not ours and stay.
export const isStaleImport = (name: string, now: number) => {
  const stamp = /^(?:photos-)?(\d{13})$/.exec(name);
  return !!stamp && now - Number(stamp[1]) > WEEK_MS;
};

export async function pruneImports(now = Date.now()): Promise<void> {
  try {
    const root = await join(await docsDir(), fileSystem.rootFolder, "Imports");
    if (!(await exists(root))) return;
    for (const entry of await readDir(root)) {
      if (entry.isDirectory && isStaleImport(entry.name, now)) await remove(await join(root, entry.name), { recursive: true });
    }
  } catch (error) {
    console.warn("Could not clean the staged imports:", error);
  }
}
