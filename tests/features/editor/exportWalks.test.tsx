// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({
  log: [] as string[],
  walks: [] as any[],
  stage: vi.fn<(config: string, mode: string) => Promise<string>>(),
  length: 10,
  saved: null as any,
  cancel: () => undefined as void,
  finish: async () => undefined as void,
  stopWork: () => undefined as void,
  workspace: {} as any,
}));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({
  finishWork: () => (m.log.push("finish"), m.finish()),
  holdWork: () => (m.log.push("hold"), () => void m.log.push("release")),
  stopWork: () => m.stopWork(),
  useBackground: () => ({ stage: { kind: "clip", done: 1, total: 3 } }),
}));
vi.mock("@tauri-apps/api/event", () => ({ listen: async () => () => undefined }));
vi.mock("@tauri-apps/api/core", () => ({ convertFileSrc: (p: string) => p }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => m.workspace }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: vi.fn(), isRendering: false }) }));
vi.mock("../../../src/services/fileSystem", () => ({
  probeDuration: async () => m.length,
  toAbsoluteProjectPath: async (p: string) => p,
  saveTimelineManifest: async (_d: string, _n: string, timeline: any) => ((m.saved = timeline), m.log.push("manifest"), true),
}));
vi.mock("../../../src/services/backend", () => ({
  call: async (name: string) => {
    m.log.push(name);
    if (name === "cancel_python_blueprint") m.cancel();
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
const dialog = () => <I18nProvider i18n={i18n}><ExportDialog timeline={timeline} projectDir="C:/p" projectName="P" onClose={vi.fn()} /></I18nProvider>;
const open = () => render(dialog());
const start = () => fireEvent.click(screen.getByRole("button", { name: "Export" }));

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  Object.assign(m, { log: [], saved: null, length: 10, cancel: () => undefined, finish: async () => undefined, stopWork: () => undefined });
  m.stage.mockReset().mockResolvedValue('{"success": true}');
  m.workspace = {
    waypoints: ["A", "B", "C", "D"].map((name) => ({ id: name, name })), settings: {}, metadata: { directory_path: "C:/p" }, timeline, updateSettings: vi.fn(),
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
  expect(m.log).toEqual(["finish", "hold", "save", "ask", "leg 1 --force", "leg 3 --force", "manifest", "export_video", "release"]);
  expect(m.saved.segments.map((s: any) => s.videoDuration)).toEqual([10, 5, 10]);
});

it("exports at once when no color changed", async () => {
  m.walks = [walk(1, true), walk(2, true)];
  open();
  start();
  await screen.findByText("Video exported");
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
  view.rerender(<I18nProvider i18n={i18n}><ExportDialog timeline={next} projectDir="C:/p" projectName="P" onClose={vi.fn()} /></I18nProvider>);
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
