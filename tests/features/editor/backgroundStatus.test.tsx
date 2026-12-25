// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { stopIndexOf, voiceFiles } from "../../../src/services/stopRegen";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({ work: {} as any, progress: null as any, rendering: false, waypoints: [] as any[] }));
vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p, invoke: async () => "" }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ useBackground: () => m.work, useWorkProgress: () => m.progress }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ waypoints: m.waypoints, settings: {}, metadata: {}, updateSettings: vi.fn() }) }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ isRendering: m.rendering, showToast: vi.fn(), openContextMenu: vi.fn() }) }));

import { BackgroundStatus } from "../../../src/features/editor/BackgroundStatus";
import { Preview } from "../../../src/features/editor/Preview";
import { TimelinePane } from "../../../src/features/editor/TimelinePane";
import { emptyTimeline, type Segment, type Sound } from "../../../src/features/editor/model";
import { player } from "../../../src/features/editor/player";

const VIDEO = "assets/video/attraction/04_attraction_01_Falls.mp4";
const seg = (over: Partial<Segment> = {}): Segment => ({ id: "a", label: "Falls", kind: "attraction", video: VIDEO, videoDuration: 8, trimIn: 0, trimOut: 8, fadeIntoNext: 0, ...over }) as Segment;
const job = (id: string) => ({ id, kind: id.split(":")[0], state: "missing", key: "k" });
const part = { file_path: `C:/p/${VIDEO}`, jobs: ["voice:stop:1", "clip:1"] };
const show = (ui: React.ReactElement) => render(<I18nProvider i18n={i18n}>{ui}</I18nProvider>);

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => undefined);
  m.rendering = false;
  m.progress = null;
  m.waypoints = [{ id: "s", name: "Start" }, { id: "f", name: "Falls", images: ["assets/image/falls.jpg"] }];
  m.work = { jobs: [], parts: [part], left: [], current: [], paused: false, failed: {}, errors: {}, stage: null, pause: vi.fn(), resume: vi.fn(), retry: vi.fn() };
  act(() => player.set({ time: 1, playing: false }));
});
afterEach(() => (cleanup(), vi.useRealTimers(), vi.restoreAllMocks(), vi.unstubAllGlobals()));

it("tells which kind of part is being made and how far it is, and can be paused", () => {
  Object.assign(m.work, { current: ["voice:stop:1"], left: [job("voice:stop:1")], stage: { kind: "voice", done: 3, total: 11 } });
  m.progress = { percent: 27, left: 60 };
  show(<BackgroundStatus />);
  expect(screen.getByText("Generating voices: 3 of 11")).toBeTruthy();
  expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("27");
  fireEvent.click(screen.getByRole("button", { name: "Pause" }));
  expect(m.work.pause).toHaveBeenCalled();
});

it.each([
  ["walk", "Generating walks: 0 of 2"], ["clip", "Generating photo clips: 0 of 2"], ["overview", "Generating the overview"], ["ending", "Generating the ending"], ["intro", "Generating"],
])("names the stage %s", (kind, text) => {
  Object.assign(m.work, { current: ["x"], left: [job("x")], stage: { kind, done: 0, total: 2 } });
  show(<BackgroundStatus />);
  expect(screen.getByText(text)).toBeTruthy();
});

it("says it is paused, and goes on", () => {
  Object.assign(m.work, { paused: true, left: [job("clip:1")] });
  show(<BackgroundStatus />);
  expect(screen.getByText("Paused")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Resume" }));
  expect(m.work.resume).toHaveBeenCalled();
});

it("offers a failed part again", () => {
  Object.assign(m.work, { failed: { "clip:1": "k" }, errors: { "clip:1": "No internet connection" } });
  show(<BackgroundStatus />);
  expect(screen.getByText("Could not generate this").title).toBe("No internet connection");
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(m.work.retry).toHaveBeenCalledWith();
});

it("says when everything is ready, then leaves", () => {
  vi.useFakeTimers();
  Object.assign(m.work, { current: ["clip:1"], left: [job("clip:1")], stage: { kind: "clip", done: 0, total: 1 } });
  const { rerender, container } = show(<BackgroundStatus />);
  m.work = { ...m.work, current: [], left: [], stage: null };
  rerender(<I18nProvider i18n={i18n}><BackgroundStatus /></I18nProvider>);
  expect(screen.getByText("Everything is ready")).toBeTruthy();
  act(() => void vi.advanceTimersByTime(6000));
  expect(container.textContent).toBe("");
});

it("shows nothing with nothing to do, nor over the old Generate screen", () => {
  expect(show(<BackgroundStatus />).container.textContent).toBe("");
  cleanup();
  m.rendering = true;
  Object.assign(m.work, { left: [job("clip:1")], stage: { kind: "clip", done: 0, total: 1 } });
  expect(show(<BackgroundStatus />).container.textContent).toBe("");
});

const preview = (...segments: Segment[]) =>
  show(<Preview timeline={{ ...emptyTimeline(), segments }} projectDir="C:/p" selection={null} onSelect={vi.fn()} commit={vi.fn()} onCardEdit={vi.fn()} large={false} onToggleLarge={vi.fn()} walks={[]} makingWalks={[]} onNeedWalk={vi.fn()} />);
const sources = (c: HTMLElement) => [...c.querySelectorAll("video, audio")].map((el) => el.getAttribute("src")).filter(Boolean);

it("shows the stop's photo for a clip that is not made, and asks for no file", () => {
  Object.assign(m.work, { current: ["clip:1"], left: [job("clip:1")] });
  const { container } = preview(seg({ state: "estimated", voice: "estimated" }));
  expect(sources(container)).toEqual([]);
  expect(container.querySelector("img")!.getAttribute("src")).toContain("C:/p/assets/image/falls.jpg");
  expect(screen.getByRole("status").textContent).toBe("Generating");
});

it("plays the last version while a clip is made again", () => {
  Object.assign(m.work, { current: ["clip:1"], left: [job("clip:1")] });
  const { container } = preview(seg());
  expect(sources(container)[0]).toContain(VIDEO);
  expect(container.querySelector("img")).toBeNull();
  expect(screen.getByRole("status").textContent).toBe("Generating");
});

it("shows no label on a clip nothing is done to", () => {
  preview(seg());
  expect(screen.queryByRole("status")).toBeNull();
});

it("offers the failed clip under the playhead again", () => {
  Object.assign(m.work, { failed: { "clip:1": "k" } });
  preview(seg({ state: "estimated" }));
  expect(screen.getByText("Could not generate this")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(m.work.retry).toHaveBeenCalledWith("clip:1");
});

const nothing = vi.fn();
const pane = (s: Segment, sounds?: Sound[], more = {}) =>
  show(<TimelinePane {...({ timeline: { ...emptyTimeline(), segments: [s], sounds }, projectDir: "C:/p", selection: null, pps: 40, ...more } as any)}
    {...Object.fromEntries(["onZoom", "onSelect", "setDraft", "commit", "onSegmentMenu", "onCueMenu", "onTextMenu", "onLaneMenu", "onAddText", "onMediaDrop", "onBrollDrop", "onAddLayer", "onMusicDrop", "onSoundDrop"].map((k) => [k, nothing])) as any} />);
const TIP = "The length is an estimate until the voice is ready.";

it("marks a clip whose length is a guess, and its voice as waiting or generating", () => {
  Object.assign(m.work, { left: [job("voice:stop:1"), job("clip:1")] });
  const { container, unmount } = pane(seg({ state: "estimated", voice: "estimated" }));
  expect(container.querySelector(`[data-lane="video"] [title="${TIP}"]`)!.className).toContain("border-dashed");
  expect(container.querySelector('[data-lane="voice"]')!.textContent).toBe("Waiting");
  unmount();
  m.work.current = ["voice:stop:1"];
  expect(pane(seg({ state: "estimated", voice: "estimated" })).container.querySelector('[data-lane="voice"]')!.textContent).toBe("Generating");
});

it("draws a clip with its real voice as before", () => {
  const { container } = pane(seg(), [{ id: "v", path: "assets/audio/a.wav", label: "a", track: -1, role: "voice", link: { clip: "a", at: 0 }, trimIn: 0, length: 6, duration: 6, volume: 1 }]);
  expect(container.querySelector(`[title="${TIP}"]`)).toBeNull();
  expect(container.querySelector('[data-lane="voice"]')!.textContent).toBe("Falls");
});

it("says something is going on while the parts of a new project are listed", () => {
  Object.assign(m.work, { listing: true });
  show(<BackgroundStatus />);
  expect(screen.getByText("Generating")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

it("the wheel moves the timeline sideways over the lanes, and up and down over their icons", () => {
  const { container } = pane(seg());
  const box = container.querySelector(".custom-scrollbar") as HTMLElement;
  Object.defineProperties(box, { scrollWidth: { value: 2000, configurable: true }, clientWidth: { value: 500 } });
  const wheel = (clientX: number, over = {}) => fireEvent.wheel(box, { clientX, deltaY: 100, ...over }); // false: the browser does not scroll as well
  expect(wheel(300)).toBe(false);
  expect(box.scrollLeft).toBe(100);
  wheel(300, { deltaY: -40 });
  expect(box.scrollLeft).toBe(60);
  expect(wheel(10)).toBe(true);
  expect(wheel(300, { shiftKey: true })).toBe(true); // the browser's own sideways scrolling, as a touchpad's
  expect(wheel(300, { deltaX: 30, deltaY: 2 })).toBe(true);
  expect(box.scrollLeft).toBe(60);
  expect(wheel(300, { ctrlKey: true })).toBe(false); // zoom
  expect(box.scrollLeft).toBe(60);
  Object.defineProperty(box, "scrollWidth", { value: 500 });
  expect(wheel(300)).toBe(true); // nothing to the side: up and down as before
});

it("an empty video asks for a clip only when none is on its way", () => {
  const { unmount } = preview();
  expect(screen.getByText("Add a video to start")).toBeTruthy();
  unmount();
  Object.assign(m.work, { listing: true });
  preview();
  expect(screen.queryByText("Add a video to start")).toBeNull();
  expect(screen.getByText("Generating")).toBeTruthy();
});

it("covers a walk while its voice is made again", () => {
  const voice = { id: "v", path: "assets/audio/02_waypoint_01_Falls.wav", label: "a", track: -1, role: "voice" as const, link: { clip: "a", at: 0 }, trimIn: 0, length: 6, duration: 6, volume: 1 };
  const job = { index: stopIndexOf(voiceFiles(voice.path)), kind: "voice" };
  pane(seg({ kind: "route", video: "02_waypoint_01_Lake.mp4" }), [voice], { busyJob: job });
  expect(screen.getByTitle("Making this stop again...")).toBeTruthy();
});
