import { join } from "@tauri-apps/api/path";
import { exists } from "@tauri-apps/plugin-fs";
import { forbiddenInName } from "../../services/placePhotos";

export const EXPORT_DIR_KEY = "navivi.exportDir";

export const exportFileName = (projectName: string, day: Date, n: number) => {
  const name = projectName.replace(forbiddenInName, " ").replace(/\s+/g, " ").trim() || "video";
  const stamp = [day.getFullYear() % 100, day.getMonth() + 1, day.getDate()].map((v) => String(v).padStart(2, "0")).join("");
  return `${name}${stamp}-${n}.mp4`;
};

// A name no earlier export has, in the last chosen folder, so an export never replaces the one before.
export async function nextExportPath(projectDir: string, projectName: string, day = new Date()) {
  const folder = localStorage.getItem(EXPORT_DIR_KEY) || (await join(projectDir, "export"));
  for (let n = 1; ; n++) {
    const path = await join(folder, exportFileName(projectName, day, n));
    if (!(await exists(path))) return path;
  }
}

export const withMp4 = (path: string) => (/\.mp4$/i.test(path) ? path : `${path}.mp4`);
