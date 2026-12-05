// The saved route geometry, kept in the project's .navivi folder.
import { join } from "@tauri-apps/api/path";
import { exists, mkdir, readTextFile } from "@tauri-apps/plugin-fs";
import { fileSystem } from "../../config/constants";
import { writeFileSafely } from "./paths";

export async function loadRouteCache(projectDir: string): Promise<Record<string, [number, number][]>> {
  try {
    // .navivi/routecache.json, or the root file an older version wrote
    for (const path of [
      await join(projectDir, fileSystem.metaFolder, "routecache.json"),
      await join(projectDir, ".routecache.json"),
    ]) {
      if (await exists(path)) return JSON.parse(await readTextFile(path));
    }
  } catch (error) {
    console.error("Failed to load route cache:", error);
  }
  return {};
}

export async function saveRouteCache(projectDir: string, cacheData: Record<string, [number, number][]>): Promise<boolean> {
  try {
    const metaDir = await join(projectDir, fileSystem.metaFolder);
    if (!(await exists(metaDir))) await mkdir(metaDir, { recursive: true });
    await writeFileSafely(await join(metaDir, "routecache.json"), JSON.stringify(cacheData));
    return true;
  } catch (error) {
    console.error("Failed to save route cache:", error);
    return false;
  }
};
