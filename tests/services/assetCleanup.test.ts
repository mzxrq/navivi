import { describe, expect, it, vi } from "vitest";

const fs = vi.hoisted(() => ({ files: {} as Record<string, string[]>, removed: [] as string[] }));
vi.mock("@tauri-apps/api/path", () => ({ join: async (...parts: string[]) => parts.join("/") }));
vi.mock("@tauri-apps/plugin-fs", () => ({
  exists: async (path: string) => path in fs.files,
  readDir: async (path: string) => fs.files[path].map((name) => ({ name, isDirectory: name === "music" || name === "user" })),
  remove: async (path: string) => void fs.removed.push(path),
}));
vi.mock("../../src/services/fileSystem", () => ({ duplicateProjectFolder: vi.fn(), loadProjectData: vi.fn() }));
vi.mock("../../src/services/projectStore", () => ({ syncProjectOnOpen: vi.fn() }));
vi.mock("../../src/services/ollamaApi", () => ({ completeText: vi.fn() }));

import { clearAssets } from "../../src/services/assetCleanup";
import { clearGenerated } from "../../src/services/languageVersion";
import type { Waypoint } from "../../src/types";

describe("clearAssets", () => {
  it("keeps the takes of locked stops, numbered by their place in the main course", async () => {
    fs.removed = [];
    fs.files = {
      "p/assets/audio": [
        "02_waypoint_01_A.wav", "04_attraction_00_A.wav",
        "02_waypoint_02_B.wav", "02_waypoint_02_B.wav.txt", "04_attraction_01_B.wav", "music",
      ],
    };
    const stops = [{ id: "a" }, { id: "s", course: "sub" }, { id: "b", lockNarrationAudio: true }] as Waypoint[];
    await clearAssets("p", ["voice"], stops);
    expect(fs.removed).toEqual(["p/assets/audio/02_waypoint_01_A.wav", "p/assets/audio/04_attraction_00_A.wav"]);
  });
});

describe("clearGenerated", () => {
  it("removes the old language's voice but keeps the user's music and clips", async () => {
    fs.removed = [];
    fs.files = { "p/assets/audio": ["02_waypoint_01_A.wav", "music"], "p/assets/video": ["route", "user"] };
    await clearGenerated("p");
    expect(fs.removed).toEqual(["p/assets/video/route", "p/assets/audio/02_waypoint_01_A.wav"]);
  });
});
