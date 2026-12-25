// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({
  log: [] as string[],
  rendering: false,
  walks: [] as any[],
  stage: vi.fn<(config: string, mode: string) => Promise<string>>(),
  length: 10,
  saved: null as any,
  cancel: () => undefined as void,
  finish: async () => undefined as void,
  stopWork: () => undefined as void,
  relisted: async () => undefined as any,
  workspace: {} as any,
  work: {} as any,
  round: null as any,
  events: {} as Record<string, (e: { payload: any }) => void>,
  exported: null as null | Promise<string>,
  toast: vi.fn(),
  chime: vi.fn(),
  full: null as any,
  estimate: null as any,
}));
vi.mock("../../../src/services/fullRender", () => ({
  fullRender: (dir: string, options: any) => {
    m.log.push(`full ${dir}${options.force ? " again" : ""}`);
    let end!: { resolve: () => void; reject: (e: Error) => void };
    const done = new Promise<void>((resolve, reject) => (end = { resolve, reject }));
    m.full = { ...options, ...end };
    return { done, cancel: () => (m.log.push("cancel full"), end.reject(new Error("Process was cancelled"))) };
  },
}));
vi.mock("../../../src/services/renderEstimate", async (original) => ({ ...(await original<any>()), fetchRenderEstimate: async () => m.estimate }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({
  finishWork: (round: any) => (m.log.push("finish"), (m.round = round), m.finish()),
  holdWork: () => (m.log.push("hold"), () => void m.log.push("release")),
  stopWork: () => m.stopWork(),
  relisted: () => (m.log.push("relist"), m.relisted()),
  useBackground: () => m.work,
  background: () => m.work,
}));
vi.mock("@tauri-apps/api/event", () => ({ listen: async (name: string, on: any) => ((m.events[name] = on), () => undefined) }));
vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p }));
vi.mock("../../../src/utils/chime", () => ({ playChime: () => m.chime() }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => m.workspace }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: m.toast, isRendering: false, setIsRendering: (on: boolean) => void (m.rendering = on) }) }));
vi.mock("../../../src/services/fileSystem", () => ({
  probeDuration: async () => m.length,
  toAbsoluteProjectPath: async (p: string) => p,
  saveTimelineManifest: async (_d: string, _n: string, timeline: any) => ((m.saved = timeline), m.log.push("manifest"), true),
}));
vi.mock("../../../src/services/backend", () => ({
  call: async (name: string) => {
    m.log.push(name);
    if (name === "cancel_python_blueprint") m.cancel();
    if (name === "export_video" && m.exported) return m.exported;
    return "C:/p/out.mp4";
  },
}));
vi.mock("../../../src/services/sidecar", () => ({
  callSidecarUtility: async () => (m.log.push("ask"), { success: true, walks: m.walks }),
  runStage: (config: string, mode: string) => (m.log.push(mode), m.stage(config, mode)),
}));

import { ExportDialog } from "../../../src/features/editor/ExportDialog";
import { enqueue } from "../../../src/hooks/useStopRegen";
import { emptyTimeline } from "../../../src/features/editor/model";

const clip = (n: number, name: string) => ({ id: name, label: name, kind: "waypoint", video: `assets/video/route/02_waypoint_0${n}_${name}.mp4`, videoDuration: 5, trimIn: 0, trimOut: 5, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0 });
const walk = (leg: number, recorded: boolean) => ({ leg, color: [1, 2, 3], recorded, plan: null });
const timeline = { ...emptyTimeline(), segments: [clip(1, "B"), clip(2, "C"), clip(3, "D")] } as any;
const dialog = (over: any = timeline, again = false) => <I18nProvider i18n={i18n}><ExportDialog timeline={over} again={again} walks={m.walks} projectDir="C:/p" projectName="P" onClose={vi.fn()} /></I18nProvider>;
const open = () => render(dialog());
const start = () => fireEvent.click(screen.getByRole("button", { name: "Export" }));

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  Object.assign(m, { log: [], saved: null, length: 10, cancel: () => undefined, finish: async () => undefined, stopWork: () => undefined, relisted: async () => m.workspace.timeline, walks: [], exported: null });
  m.toast.mockClear();
  m.chime.mockClear();
  m.full = m.estimate = null;
  m.work = {
    stage: { kind: "clip", done: 1, total: 3 }, left: [], toExport: [], jobs: [], failed: {}, measured: true,
    recordSeconds: { "1": 60, "2": 60, "3": 60 }, exportRates: { "720p": 1, "1080p": 4, "1440p": 8, "4k": 16 },
  };
  m.stage.mockReset().mockResolvedValue('{"success": true}');
  m.workspace = {
    waypoints: ["A", "B", "C", "D"].map((name) => ({ id: name, name })), settings: {}, routeSegments: [], metadata: { directory_path: "C:/p" }, timeline, updateSettings: vi.fn(),
    saveProject: async () => void m.log.push("save"), setTimeline: vi.fn((next: any) => void (m.workspace.timeline = next)),
  };
});
afterEach(cleanup);

it("records only the walks whose color changed, then exports their new clips", async () => {
  m.walks = [walk(1, false), walk(2, true), walk(3, false)];
  let next!: () => void;
  m.stage.mockImplementationOnce(() => new Promise((r) => (next = () => r('{"success": true}'))));
  open();
  start();
  await screen.findByText("Generating walks: 1 of 2");
  await act(async () => next());
  await screen.findByText("Video exported");
  expect(m.log).toEqual(["finish", "hold", "save", "ask", "leg 1 --force", "leg 3 --force", "relist", "manifest", "export_video", "release"]);
  expect(m.saved.segments.map((s: any) => s.videoDuration)).toEqual([10, 5, 10]);
});

it("exports the last walk's info boxes from its recording, not from the live files that are gone", async () => {
  m.walks = [walk(1, false)];
  const recorded = { ...timeline, overlays: [{ id: "box", path: "route/box.png" }] };
  m.relisted = async () => recorded;
  open();
  start();
  await screen.findByText("Video exported");
  expect(m.saved.overlays).toEqual(recorded.overlays);
});

it("exports nothing when the recorded walks could not be listed", async () => {
  m.walks = [walk(1, false)];
  m.relisted = () => Promise.reject(new Error("Python is not found"));
  open();
  start();
  await screen.findByText("Python is not found");
  expect(m.log).not.toContain("export_video");
});

it("exports at once when no color changed", async () => {
  m.walks = [walk(1, true), walk(2, true)];
  open();
  start();
  await screen.findByText("Video exported");
  expect(m.chime).toHaveBeenCalledTimes(1);
  expect(m.log).toEqual(["finish", "hold", "save", "ask", "manifest", "export_video", "release"]);
});

it("keeps what a job before it changed in the timeline", async () => {
  m.walks = [walk(1, false), walk(2, false)];
  let done!: () => void;
  enqueue({ index: 7, kind: "voice", run: () => new Promise<void>((r) => (done = () => {
    m.workspace.timeline = { ...timeline, subtitles: [{ id: "new" }] };
    r();
  })) } as any);
  const view = open();
  start();
  await screen.findByText("Generating walks: 1 of 2");
  await act(async () => done());
  view.rerender(dialog());
  await screen.findByText("Video exported");
  expect(m.saved.subtitles).toEqual([{ id: "new" }]);
  expect(m.saved.segments.map((s: any) => s.videoDuration)).toEqual([10, 10, 5]);
});

it("stops while recording and exports nothing", async () => {
  m.walks = [walk(1, false), walk(2, false)];
  m.stage.mockImplementationOnce(() => new Promise((_, reject) => (m.cancel = () => reject("Process was cancelled"))));
  open();
  start();
  await screen.findByText("Generating walks: 1 of 2");
  fireEvent.click(screen.getByRole("button", { name: "Stop export" }));
  await screen.findByRole("button", { name: "Export" });
  expect(m.log).toEqual(["finish", "hold", "save", "ask", "leg 1 --force", "cancel_python_blueprint", "release"]);
  expect(m.workspace.setTimeline).not.toHaveBeenCalled();
});

it("exports the timeline with the parts that were made for it", async () => {
  m.walks = [];
  let made!: () => void;
  m.finish = () => new Promise<void>((r) => (made = r));
  const view = open();
  start();
  const next = { ...timeline, segments: [clip(1, "B")] };
  view.rerender(dialog(next));
  await waitFor(() => expect(m.log).toEqual(["finish"]));
  expect(screen.getByText("Generating photo clips: 1 of 3")).toBeTruthy();
  await act(async () => made());
  await screen.findByText("Video exported");
  expect(m.saved.segments).toHaveLength(1);
});

it("stops while the missing parts are made", async () => {
  m.finish = () => new Promise<void>((_, reject) => (m.stopWork = () => reject(new Error("Process was cancelled"))));
  open();
  start();
  fireEvent.click(await screen.findByRole("button", { name: "Stop export" }));
  await screen.findByRole("button", { name: "Export" });
  expect(m.log).toEqual(["finish"]);
});

it("says which error left a part unmade", async () => {
  m.finish = () => Promise.reject(new Error("No voice engine"));
  open();
  start();
  await screen.findByText("No voice engine");
  expect(m.log).toEqual(["finish"]);
  expect(m.chime).not.toHaveBeenCalled();
});

it("shows why a walk could not be recorded and exports nothing", async () => {
  m.walks = [walk(1, false)];
  m.stage.mockRejectedValueOnce("No internet connection");
  open();
  start();
  await screen.findByText("No internet connection");
  await waitFor(() => expect(m.log).not.toContain("export_video"));
});

it("saves the project as it is after the missing parts were made, not as it was at the click", async () => {
  m.walks = [];
  let made!: () => void;
  m.finish = () => new Promise<undefined>((r) => (made = () => r(undefined)));
  const view = open();
  start();
  await waitFor(() => expect(m.log).toContain("finish"));
  m.workspace = { ...m.workspace, saveProject: async () => void m.log.push("save with the new script") };
  view.rerender(dialog());
  await act(async () => made());
  await screen.findByText("Video exported");
  expect(m.log).toContain("save with the new script");
  expect(m.log).not.toContain("save");
});

const job = (id: string, seconds: number) => ({ id, kind: id.split(":")[0], state: "missing", key: "k", seconds });
const percent = () => screen.getByRole("progressbar").getAttribute("aria-valuenow");

it("tells before it starts how long all of it takes", () => {
  m.walks = [walk(1, false), walk(2, true)]; // 60 s, and 15 s of video at 4 s each
  m.work.toExport = [job("clip:0", 180)];
  open();
  expect(screen.getByText("Exporting this video takes about 5 min")).toBeTruthy();
  expect(screen.queryByText(/Rough estimate/)).toBeNull();
});

it("says it is a rough guess on a PC that never made these parts, and waits for the list", () => {
  m.work.measured = false;
  const view = open();
  expect(screen.getByText(/Rough estimate/)).toBeTruthy();
  m.work = { ...m.work, exportRates: null };
  view.rerender(dialog());
  expect(screen.getByText("Estimating…")).toBeTruthy();
});

it("one percentage goes from the first part to the finished file", async () => {
  m.walks = [walk(1, false)];
  m.work.left = [job("clip:0", 80)]; // 80 s, 60 s recording, 60 s file
  let made!: () => void, recorded!: () => void, exported!: (path: string) => void;
  m.finish = () => new Promise<void>((r) => (made = r));
  m.stage.mockImplementationOnce(() => new Promise((r) => (recorded = () => r('{"success": true}'))));
  m.exported = new Promise((r) => (exported = r));
  const view = open();
  start();
  await waitFor(() => expect(m.log).toContain("finish"));
  expect(percent()).toBe("0");
  m.round.start(job("clip:0", 80));
  m.round.end(true);
  m.work = { ...m.work, left: [], stage: null };
  view.rerender(dialog());
  expect(percent()).toBe("40");
  await act(async () => made());
  await screen.findByText("Generating walks: 1 of 1");
  expect(percent()).toBe("40");
  await act(async () => recorded());
  await waitFor(() => expect(m.log).toContain("export_video"));
  await act(async () => m.events["export-progress"]({ payload: 50 }));
  expect(percent()).toBe("85");
  await act(async () => exported("C:/p/out.mp4"));
  await screen.findByText("Video exported");
});

it("waits for routes that are still being calculated", async () => {
  m.workspace.routeSegments = [{ mode: "calculating" }];
  open();
  start();
  await waitFor(() => expect(m.toast).toHaveBeenCalledWith("Routes are still being calculated. Try again in a moment.", "info"));
  expect(m.log).toEqual([]);
});

it("names the stops that say nothing", () => {
  m.workspace.waypoints = [{ id: "a", name: "A", arrivingNarration: "Hello" }, { id: "b", name: "Beach" }];
  open();
  expect(screen.getByText(/1 stop has no narration and will be silent/).textContent).toContain("Beach");
});

const stages = (route: number) => ({ gps: 0, tts: 40, subtitles: 0, upscale: 0, attraction: 0, route, intro: 0, export: 60 });
const inOneGo = () => {
  m.work = { ...m.work, stage: null, pageLayout: true, exportRates: null };
  m.estimate = { stages: stages(100), full_stages: stages(500), total_seconds: 200, low_seconds: 200, high_seconds: 200, full_seconds: 600, full_low_seconds: 600, full_high_seconds: 600 };
  m.workspace.adoptRenderedOverview = async () => void m.log.push("adopt");
  m.workspace.autoLoadTimeline = async () => (m.log.push("load"), { ...timeline, segments: [clip(1, "B")] });
};

it("a page-layout project is made in one go, with one percentage, then exported with its new parts", async () => {
  inOneGo();
  let exported!: (path: string) => void;
  m.exported = new Promise((r) => (exported = r));
  render(dialog(emptyTimeline()));
  await screen.findByText("Exporting this video takes about 3 min");
  start();
  await waitFor(() => expect(m.full).toBeTruthy());
  await act(async () => m.full.onProgress({ stage: "narration", done: 0, total: 0, warnings: [] }));
  await act(async () => m.full.onProgress({ stage: "route", done: 131, total: 131, warnings: [{ code: "voice", detail: "Kada" }] }));
  // The frames of its first walk: neither that many walks, nor the end of the 100 s this takes.
  expect(screen.queryByText(/131/)).toBeNull();
  expect(percent()).toBe("20"); // the voice's 40 s of 200 s
  expect(m.rendering).toBe(true); // nothing may be edited meanwhile
  await act(async () => m.full.resolve());
  await waitFor(() => expect(m.log).toContain("export_video"));
  expect(m.log).toEqual(["save", "hold", "save", "full C:/p", "adopt", "load", "manifest", "export_video"]);
  expect(m.saved.segments).toHaveLength(1);
  expect(percent()).toBe("70");
  await act(async () => exported("C:/p/out.mp4"));
  await screen.findByText("Video exported");
  expect(m.rendering).toBe(false);
  expect(screen.getByText(/Kada/)).toBeTruthy();
});

it("a project that turns out to have a page layout after the click is still made, not exported as it was", async () => {
  inOneGo();
  m.work.pageLayout = false; // Python has not answered yet
  m.finish = async () => void (m.work = { ...m.work, pageLayout: true });
  render(dialog(emptyTimeline()));
  start();
  await waitFor(() => expect(m.full).toBeTruthy());
  await act(async () => m.full.resolve());
  await screen.findByText("Video exported");
  expect(m.log.indexOf("full C:/p")).toBeLessThan(m.log.indexOf("export_video"));
  expect(m.log).toContain("load");
  expect(m.log.filter((l) => l === "hold")).toHaveLength(m.log.filter((l) => l === "release").length);
});

const edited = { ...timeline, subtitles: [{ id: "s", segmentId: "B", start: 0, end: 1, text: "my own words" }] };

it("exports a page-layout timeline exactly as it is, without making or merging anything", async () => {
  inOneGo();
  render(dialog(edited));
  await screen.findByText("Exporting this video takes about 1 min");
  start();
  await screen.findByText("Video exported");
  expect(m.log).toEqual(["save", "hold", "save", "manifest", "export_video", "release"]);
  expect(m.saved).toBe(edited);
});

it("the same when the page layout is only known after the click", async () => {
  inOneGo();
  m.work.pageLayout = false;
  m.finish = async () => void (m.work = { ...m.work, pageLayout: true });
  render(dialog(edited));
  start();
  await screen.findByText("Video exported");
  expect(m.full).toBeNull();
  expect(m.saved).toBe(edited);
});

it("makes a page-layout project's changed parts only when asked to", async () => {
  inOneGo();
  render(dialog(edited));
  fireEvent.click(await screen.findByRole("switch", { name: "Update from the map first" }));
  start();
  await waitFor(() => expect(m.log).toContain("full C:/p"));
});

it("Stop between the last part and the file is not lost", async () => {
  inOneGo();
  let loaded!: () => void;
  m.workspace.autoLoadTimeline = () => new Promise((r) => (loaded = () => r(timeline)));
  render(dialog(emptyTimeline()));
  await screen.findByText(/Exporting this video takes/);
  start();
  await waitFor(() => expect(m.full).toBeTruthy());
  await act(async () => m.full.resolve());
  await waitFor(() => expect(loaded).toBeTruthy());
  fireEvent.click(screen.getByRole("button", { name: "Stop export" }));
  await act(async () => loaded());
  await screen.findByRole("button", { name: "Export" });
  expect(m.log).not.toContain("export_video");
});

it("shows why the parts could not be listed, and can try again", async () => {
  m.work = { ...m.work, left: [], jobs: [], exportRates: null, unlisted: "Python is not found" };
  render(dialog(emptyTimeline()));
  expect(screen.getByText("Python is not found")).toBeTruthy();
  expect(screen.queryByText(/Estimating/)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(m.log).toContain("finish"));
});

it("makes all of a page-layout project again, with that time", async () => {
  inOneGo();
  render(dialog(emptyTimeline(), true));
  await screen.findByText("Exporting this video takes about 10 min");
  start();
  await waitFor(() => expect(m.log).toContain("full C:/p again"));
});

it("stops a page-layout run and can start it again", async () => {
  inOneGo();
  render(dialog(emptyTimeline()));
  await screen.findByText(/Exporting this video takes/);
  start();
  await waitFor(() => expect(m.log).toContain("full C:/p"));
  fireEvent.click(screen.getByRole("button", { name: "Stop export" }));
  const again = await screen.findByRole("button", { name: "Export" });
  expect(m.log.slice(-3)).toEqual(["cancel full", "adopt", "release"]);
  expect(m.log).not.toContain("export_video");
  expect((again as HTMLButtonElement).disabled).toBe(false);
});

const bgm = { id: "m", path: "b.mp3", label: "bgm", track: -2, role: "music", start: 0, trimIn: 0, length: 5, duration: 60, volume: 1 };

it("names every song and credit once, without the muted ones", () => {
  const credit = { credit: "Song by M" };
  render(dialog({ ...timeline, sounds: [{ ...bgm, ...credit }, { ...bgm, id: "n", start: 5, ...credit }, { ...bgm, id: "o", start: 10, label: "sea", credit: "Sea by N" }, { ...bgm, id: "p", start: 15, label: "quiet", credit: "Nobody", muted: true }] }));
  expect(screen.getByText("bgm, sea")).toBeTruthy();
  expect(screen.getByText(/Music credit/).textContent).toMatch(/video: Song by M · Sea by N$/);
});

it("says that hidden and muted lanes are left out, and lists only what the video will have", () => {
  const { unmount } = render(dialog({ ...timeline, sounds: [bgm] }));
  expect(screen.queryByText(/Hidden and muted lanes/)).toBeNull();
  expect(screen.getByText("bgm")).toBeTruthy();
  unmount();
  render(dialog({ ...timeline, sounds: [bgm], off: ["music"] }));
  expect(screen.getByText("Hidden and muted lanes are left out of the video.")).toBeTruthy();
  expect(screen.queryByText("bgm")).toBeNull();
});

it("the editor is locked while any export runs, so its window and Stop cannot be left behind", async () => {
  let exported!: (path: string) => void;
  m.exported = new Promise((r) => (exported = r));
  render(dialog(timeline));
  start();
  await waitFor(() => expect(m.rendering).toBe(true));
  await waitFor(() => expect(m.log).toContain("export_video"));
  await act(async () => exported("C:/p/out.mp4"));
  await screen.findByText("Video exported");
  expect(m.rendering).toBe(false);
});

it("a new project can be exported before anything of it is listed or made", async () => {
  m.work = { ...m.work, stage: null, jobs: [], exportRates: null, unlisted: "" };
  render(dialog(emptyTimeline()));
  start();
  await screen.findByText("Video exported");
  expect(m.log[0]).toBe("finish");
});

it("waits for the folder of a project that was never saved", () => {
  render(<I18nProvider i18n={i18n}><ExportDialog timeline={emptyTimeline()} walks={[]} projectDir="" projectName="P" onClose={vi.fn()} /></I18nProvider>);
  expect((screen.getByRole("button", { name: "Export" }) as HTMLButtonElement).disabled).toBe(true);
});
