// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const files = vi.hoisted(() => ({ all: [] as string[] }));
vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: async () => "" }));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn() }));
vi.mock("@tauri-apps/plugin-fs", () => ({
  exists: async () => true,
  readDir: async (dir: string) => files.all.filter((f) => `/p/${f.replace(/\/[^/]*$/, "")}` === dir).map((f) => ({ name: f.split("/").pop(), isFile: true })),
}));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: vi.fn() }) }));

import { MediaPanel } from "../../../src/features/editor/MediaPanel";
import { emptyTimeline, type Overlay, type Segment, type Sound, type TimelineData } from "../../../src/features/editor/model";
import { isUsed, usedFiles } from "../../../src/features/editor/usedFiles";

const FOOTAGE = "assets/video/user/timeline";
const clip = (video: string, over: Partial<Segment> = {}): Segment => ({ id: video, label: video, kind: "custom", video, videoDuration: 5, trimIn: 0, trimOut: 5, fadeIntoNext: 0, ...over });
const sound = (path: string): Sound => ({ id: path, path, label: path, track: 0, start: 0, trimIn: 0, length: 5, duration: 5, volume: 1 });
const film = (over: Partial<TimelineData>): TimelineData => ({ ...emptyTimeline(), ...over });

const on = { add: vi.fn(), replace: vi.fn(), music: vi.fn(), sound: vi.fn(), title: vi.fn(), subtitles: vi.fn(), banner: vi.fn() };
const panel = (used: string[] = [], over: object = {}) => (
  <I18nProvider i18n={i18n}>
    <MediaPanel dir="/p" refreshKey={0} used={new Set(used)} empty={false} canReplace busy={false} onAdd={on.add} onReplace={on.replace} onMusic={on.music} onSound={on.sound} onTitle={on.title} onSubtitles={on.subtitles} onBanner={on.banner} {...over} />
  </I18nProvider>
);
const tab = (name: string) => screen.getByRole("tab", { name });
const group = (name: string) => screen.queryByRole("region", { name });
const names = (region: string) => [...(group(region)?.querySelectorAll("[data-file]") ?? [])].map((x) => x.getAttribute("data-file"));

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  localStorage.clear();
  Object.values(on).forEach((f) => f.mockClear());
  files.all = ["assets/image/cliff.jpg", "assets/image/shrine.jpg", `${FOOTAGE}/drone.mp4`, "assets/video/route/02_waypoint_01_A.mp4", "assets/audio/music/bgm.mp3", "assets/audio/bell.wav"];
});
afterEach(cleanup);

it("has four tabs, only the open one with its name, and arrow keys move between them", async () => {
  render(panel());
  expect(screen.getAllByRole("tab").map((x) => x.getAttribute("aria-label"))).toEqual(["Photos", "Videos", "Audio", "Text"]);
  expect(within(tab("Photos")).getByText("Photos", { selector: "[data-name]" })).toBeTruthy();
  expect(tab("Videos").querySelector("[data-name]")).toBeNull();
  expect([tab("Photos").tabIndex, tab("Videos").tabIndex]).toEqual([0, -1]);
  await waitFor(() => expect(names("Not used yet")).toHaveLength(2));
  fireEvent.keyDown(tab("Photos"), { key: "ArrowRight" });
  expect(tab("Videos").getAttribute("aria-selected")).toBe("true");
  expect(document.activeElement).toBe(tab("Videos"));
  expect(names("Not used yet")).toEqual([`${FOOTAGE}/drone.mp4`, "assets/video/route/02_waypoint_01_A.mp4"]); // waypoint clips too
  fireEvent.keyDown(tab("Videos"), { key: "ArrowLeft" });
  fireEvent.keyDown(tab("Photos"), { key: "ArrowLeft" });
  expect(tab("Text").getAttribute("aria-selected")).toBe("true");
});

it("opens on the tab used last", () => {
  render(panel()).unmount();
  localStorage.setItem("navivi_add_tab", "nonsense");
  render(panel()).unmount();
  render(panel());
  fireEvent.click(tab("Audio"));
  cleanup();
  render(panel());
  expect(tab("Audio").getAttribute("aria-selected")).toBe("true");
});

it("shows what is not used first, then what is in the video with a check, and a file changes sides", async () => {
  const { rerender } = render(panel());
  await waitFor(() => expect(names("Not used yet")).toEqual(["assets/image/cliff.jpg", "assets/image/shrine.jpg"]));
  expect(group("In the video")).toBeNull();
  rerender(panel(["assets/image/cliff.jpg"]));
  expect([names("Not used yet"), names("In the video")]).toEqual([["assets/image/shrine.jpg"], ["assets/image/cliff.jpg"]]);
  expect(within(group("Not used yet")!).getByText("1")).toBeTruthy();
  expect(group("In the video")!.querySelectorAll("[data-used]")).toHaveLength(1);
  const order = screen.getAllByRole("region").map((x) => x.getAttribute("aria-label"));
  expect(order).toEqual(["Not used yet", "In the video"]);
  rerender(panel());
  expect(names("Not used yet")).toHaveLength(2);
});

it("still adds, replaces, listens and drags, used or not", async () => {
  render(panel(["assets/image/cliff.jpg", "assets/audio/bell.wav"]));
  await waitFor(() => expect(names("In the video")).toHaveLength(1));
  const card = within(group("In the video")!);
  fireEvent.click(card.getByRole("button", { name: "Add to the timeline" }));
  fireEvent.click(card.getByRole("button", { name: "Replace the selected clip" }));
  expect([on.add.mock.calls, on.replace.mock.calls]).toEqual([[["assets/image/cliff.jpg"]], [["assets/image/cliff.jpg"]]]);
  const data = { setData: vi.fn(), setDragImage: vi.fn(), effectAllowed: "" };
  fireEvent.dragStart(group("In the video")!.querySelector("[data-file]")!, { dataTransfer: data });
  expect(data.setData).toHaveBeenCalledWith("application/x-navivi-media", "assets/image/cliff.jpg");
  fireEvent.click(tab("Audio"));
  const row = within(group("In the video")!);
  fireEvent.click(row.getByRole("button", { name: "Play" }));
  expect(document.querySelector("audio")!.getAttribute("src")).toBe("/p/assets/audio/bell.wav");
  fireEvent.click(row.getByRole("button", { name: "Add at the playhead" }));
  fireEvent.click(row.getByRole("button", { name: "Use as music" }));
  expect([on.sound.mock.calls, on.music.mock.calls]).toEqual([[["assets/audio/bell.wav"]], [["assets/audio/bell.wav"]]]);
});

it("adds a title, subtitles or a banner from the Text tab, once there is a clip", () => {
  const { rerender } = render(panel());
  fireEvent.click(tab("Text"));
  for (const name of ["Title", "Subtitles", "Banner"]) fireEvent.click(screen.getByRole("button", { name }));
  expect([on.title, on.subtitles, on.banner].map((f) => f.mock.calls.length)).toEqual([1, 1, 1]);
  rerender(panel([], { empty: true }));
  for (const name of ["Title", "Subtitles", "Banner"]) expect((screen.getByRole("button", { name }) as HTMLButtonElement).disabled).toBe(true);
});

it("knows the files of clips, sounds, songs, banners and stops, in any spelling of the path", () => {
  const t = film({
    segments: [clip(`${FOOTAGE}/drone.mp4`, { replacedFrom: "assets/video/route/02_waypoint_01_A.mp4" })],
    sounds: [sound("assets/audio/music/bgm.mp3")],
    overlays: [{ path: "assets/image/overlays/logo.png" } as Overlay],
  });
  const used = usedFiles(t, [{ images: ["C:\\Work\\Trip\\assets\\image\\Cliff.jpg", "assets/image/view.png"], videos: ["/p/assets/video/user/sea.mp4"] } as never, {} as never]);
  const all = [`${FOOTAGE}/drone.mp4`, "assets/audio/music/bgm.mp3", "assets/image/overlays/logo.png", "assets/image/cliff.jpg", "assets/image/view.png", "assets/video/user/sea.mp4"];
  expect(all.filter((f) => !isUsed(f, used))).toEqual([]);
  expect(isUsed("assets/video/route/02_waypoint_01_A.mp4", used)).toBe(false); // replaced: not in the video any more
});

it("knows a file by the copy the timeline plays", () => {
  const used = usedFiles(film({ segments: [clip(`${FOOTAGE}/shrine_2.mp4`), clip(`${FOOTAGE}/walk (2).mp4`)], sounds: [sound("assets/audio/music/bell.wav")] }), []);
  expect(["assets/image/shrine.jpg", "assets/video/user/walk.mp4", "assets/audio/bell.wav"].map((f) => isUsed(f, used))).toEqual([true, true, true]);
  expect(["assets/image/shrine_old.jpg", "assets/video/user/walk.mov", "assets/audio/bell.mp3", "assets/image/walk.jpg", `${FOOTAGE}/shrine.mp4`].map((f) => isUsed(f, used))).toEqual([false, false, false, false, false]);
});
