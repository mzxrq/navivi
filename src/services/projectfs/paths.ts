// Paths inside a project folder, and the one safe way to write a file there.
import { join } from "@tauri-apps/api/path";
import { exists, rename, writeTextFile } from "@tauri-apps/plugin-fs";

// A path that is already absolute (a drive letter or a leading slash) is left alone when a project is opened.
export const isAbsolutePath = (p: string) => /^[a-zA-Z]:/.test(p) || p.startsWith("/") || p.startsWith(String.fromCharCode(92));

export function normalizePathSeparators(p: string): string {
  return p.replace(/\\/g, "/");
}

export function toRelativeProjectPath(filePath: string | undefined, projectDir: string): string {
  if (!filePath) return "";
  const normFile = normalizePathSeparators(filePath);
  const normProj = normalizePathSeparators(projectDir).replace(/\/+$/, "");

  // If filePath starts with projectDir, strip it
  if (normFile.toLowerCase().startsWith(normProj.toLowerCase() + "/")) {
    return normFile.slice(normProj.length + 1);
  }

  // If it's already a relative path (e.g. "assets/video/..."), return normalized
  if (!/^[a-zA-Z]:\//.test(normFile) && !normFile.startsWith("/")) {
    return normFile;
  }

  return normFile;
}

export async function toAbsoluteProjectPath(filePath: string | undefined, projectDir: string): Promise<string> {
  if (!filePath) return "";
  const normFile = normalizePathSeparators(filePath);
  const isWindowsAbs = /^[a-zA-Z]:\//.test(normFile);
  const isUnixAbs = normFile.startsWith("/");

  if (!isWindowsAbs && !isUnixAbs) {
    return await join(projectDir, normFile);
  }
  // Each `exists` holds up the window's own thread for some ms, and a project has hundreds of card pictures.
  if (toRelativeProjectPath(filePath, projectDir) !== normFile) return filePath;

  try {
    if (await exists(filePath)) {
      return filePath;
    }
  } catch { }

  const assetsIdx = normFile.indexOf("/assets/");
  if (assetsIdx !== -1) {
    const relAsset = normFile.slice(assetsIdx + 1);
    return await join(projectDir, relAsset);
  }

  return filePath;
}

// Written aside and renamed over: a crash mid-write must not leave a project file half written.
export async function writeFileSafely(path: string, text: string) {
  await writeTextFile(`${path}.tmp`, text);
  // Windows refuses the rename while an antivirus scan or OneDrive sync holds either file for a moment.
  for (let attempt = 1; ; attempt++) {
    try {
      await rename(`${path}.tmp`, path);
      return;
    } catch (err) {
      if (attempt === 5) throw err;
      await new Promise((r) => setTimeout(r, 200));
    }
  }
}

