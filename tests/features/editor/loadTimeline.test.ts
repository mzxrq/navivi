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

import { hasSound, loadTimelineData, timelineFromDraft } from "../../../src/services/projectfs/timeline";

const seg = (id: string, video: string) => ({ id, label: video, kind: "custom", video, videoDuration: 5, trimIn: 0, trimOut: 5, audio: `${id}.wav`, audioDuration: 4, audioOffset: 1, volume: 1, muted: false, fadeIntoNext: 0 });
const json = (stale: boolean) =>
  JSON.stringify({
    ...(stale ? { editor_stale: true } : {}),
    video_tracks: [{ file_path: "00_intro.mp4" }, { file_path: "99_outro.mp4" }],
    editor: { version: 1, customized: true, segments: [seg("b", "99_outro.mp4"), seg("a", "00_intro.mp4")] },
  });
// jsdom never loads media: fire the error handler so the probe falls back at once.
Object.defineProperty(HTMLMediaElement.prototype, "load", { value() {} });
Object.defineProperty(HTMLMediaElement.prototype, "src", { configurable: true, set() { setTimeout(() => this.onerror?.()); } });

describe("loadTimelineData", () => {
  it("uses the saved editor state as it is", async () => {
    file = json(false);
    const { timeline: t, old } = await loadTimelineData("p");
    expect(t.segments.map((s) => s.id)).toEqual(["b", "a"]);
    // saved before audio was its own object
    expect(t.sounds).toMatchObject([{ path: "b.wav", link: { clip: "b", at: 1 } }, { path: "a.wav", link: { clip: "a", at: 1 } }]);
    expect((old as any).segments[0]).toMatchObject({ audio: "b.wav", audioOffset: 1 });
    expect(old!.sounds).toBeUndefined();
  });

  it("one saved since then has no older one to keep", async () => {
    const editor = JSON.parse(json(false)).editor;
    file = JSON.stringify({ editor: { ...editor, version: 2, segments: editor.segments.map(({ audioOffset: _, ...s }: any) => s) } });
    expect((await loadTimelineData("p")).old).toBeUndefined();
  });

  it("after a render rewrote the file, merges the new clips into the saved edits, even with nothing in memory", async () => {
    file = json(true);
    const { timeline: t, old } = await loadTimelineData("p");
    expect((old as any).segments[0].audio).toBe("b.wav");
    expect(t.segments.map((s) => s.video)).toEqual(["99_outro.mp4", "00_intro.mp4"]);
    expect(t.segments.every((s) => s.gen)).toBe(true);
  });
});

it("knows whether a video has sound, and says yes when it cannot tell", async () => {
  const video = (event: "onloadeddata" | "onerror", tracks = 0) => {
    Object.defineProperty(HTMLMediaElement.prototype, "src", { configurable: true, set() { setTimeout(() => (this as any)[event]?.()); } });
    (HTMLMediaElement.prototype as any).captureStream = () => ({ getAudioTracks: () => Array(tracks), getTracks: () => [] });
    return hasSound("a.mp4");
  };
  expect(await video("onloadeddata", 1)).toBe(true);
  expect(await video("onloadeddata", 0)).toBe(false);
  expect(await video("onerror")).toBe(true);
});

it("reads a draft without asking for files that do not exist yet", async () => {
  const asked: string[] = [];
  Object.defineProperty(HTMLMediaElement.prototype, "src", { configurable: true, set(v) { asked.push(v); setTimeout(() => this.onerror?.()); } });
  const t = await timelineFromDraft("p", [
    { file_path: "00_intro.mp4", state: "ready" },
    { file_path: "02_waypoint_01_Falls.mp4", state: "estimated", voice: "estimated", video_duration: 8.5, audio_path: null },
  ]);
  expect(asked).toEqual(["00_intro.mp4"]);
  expect(t.segments.map((s) => [s.state, s.voice, s.videoDuration])).toEqual([[undefined, undefined, 5], ["estimated", "estimated", 8.5]]);
});
