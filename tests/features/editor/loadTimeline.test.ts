// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";

let file = "";
vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: vi.fn() }));
vi.mock("@tauri-apps/api/path", () => ({ join: async (...p: string[]) => p.join("/") }));
vi.mock("@tauri-apps/plugin-fs", () => ({ exists: async () => true, readTextFile: async () => file }));
vi.mock("../../../src/services/projectfs/paths", () => ({
  toAbsoluteProjectPath: async (p: string) => p,
  toRelativeProjectPath: (p: string) => p,
  writeFileSafely: vi.fn(),
}));

import { loadTimelineData } from "../../../src/services/projectfs/timeline";

const seg = (id: string, video: string) => ({ id, label: video, kind: "custom", video, videoDuration: 5, trimIn: 0, trimOut: 5, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0 });
const json = (stale: boolean) =>
  JSON.stringify({
    ...(stale ? { editor_stale: true } : {}),
    video_tracks: [{ file_path: "00_intro.mp4" }, { file_path: "99_outro.mp4" }],
    editor: { version: 1, customized: true, segments: [seg("b", "99_outro.mp4"), seg("a", "00_intro.mp4")] },
  });
// jsdom never loads media: fire the error handler so the probe falls back at once.
Object.defineProperty(HTMLMediaElement.prototype, "load", { value() {} });
Object.defineProperty(HTMLMediaElement.prototype, "src", { set() { setTimeout(() => this.onerror?.()); } });

describe("loadTimelineData", () => {
  it("uses the saved editor state as it is", async () => {
    file = json(false);
    const t = await loadTimelineData("p");
    expect(t.segments.map((s) => s.id)).toEqual(["b", "a"]);
  });

  it("after a render rewrote the file, merges the new clips into the saved edits, even with nothing in memory", async () => {
    file = json(true);
    const t = await loadTimelineData("p");
    expect(t.segments.map((s) => s.video)).toEqual(["99_outro.mp4", "00_intro.mp4"]);
    expect(t.segments.every((s) => s.gen)).toBe(true);
  });
});
