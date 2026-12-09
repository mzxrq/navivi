// An older project's <project>/hud.json: the themed look now lives in settings.hud, and this is only read once to move it there.
import { join } from "@tauri-apps/api/path";
import { exists, readTextFile } from "@tauri-apps/plugin-fs";

export async function readHud(projectDir: string): Promise<Record<string, unknown> | null> {
  const path = await join(projectDir, "hud.json");
  if (!(await exists(path))) return null;
  try {
    const parsed = JSON.parse((await readTextFile(path)).replace(/^﻿/, ""));
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : null;
  } catch {
    return null;
  }
}
