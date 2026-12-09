// <project>/hud.json: the themed look and its card layout (docs/themed-card-styles.md). It is its own file because the app
// rewrites job_config.json from its database; this reads and writes it whole, so every key the app does not know survives.
import { join } from "@tauri-apps/api/path";
import { exists, readTextFile } from "@tauri-apps/plugin-fs";
import { writeFileSafely } from "./paths";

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

export async function writeHud(projectDir: string, hud: Record<string, unknown>): Promise<void> {
  await writeFileSafely(await join(projectDir, "hud.json"), JSON.stringify(hud, null, 2));
}
