// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";

const m = vi.hoisted(() => ({ ws: {} as any, work: {} as any, percent: 0, generate: vi.fn() }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => m.ws }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ useBackground: () => m.work, useWorkProgress: () => ({ percent: m.percent, left: 9 }), generateAll: m.generate }));
vi.mock("../../../src/hooks/useAssistant", () => ({ useAssistant: () => ({ panelOpen: false, setPanelOpen: vi.fn() }) }));
vi.mock("../../../src/hooks/useAiReady", () => ({ useAiReady: () => true }));
vi.mock("../../../src/hooks/useUpdate", () => ({ useUpdate: () => ({}) }));
vi.mock("../../../src/hooks/useFileActions", () => ({ useFileActions: () => ({}) }));
vi.mock("../../../src/services/updater", () => ({ checkForUpdate: vi.fn(), closeUpdateDialog: vi.fn(), installUpdate: vi.fn(), isOffered: () => false, openUpdateDialog: vi.fn() }));
vi.mock("../../../src/components/ui/UpdateDialog", () => ({ UpdateDialog: () => null }));
vi.mock("@tauri-apps/api/window", () => ({ getCurrentWindow: () => ({}) }));

import { savedLabel, TopBar } from "../../../src/components/ui/TopBar";
import { TitleBar } from "../../../src/components/ui/TitleBar";
import { UIProvider, useUI } from "../../../src/hooks/useUI";

function Shown() {
  const ui = useUI();
  return (
    <>
      <output>{`${ui.currentView} ${ui.editorMode} ${ui.exportOpen}`}</output>
      <button onClick={() => ui.setCurrentView("editor")}>to editor</button>
      <button onClick={() => ui.setExportOpen(false)}>close</button>
      <button onClick={() => ui.setIsRendering(true)}>render</button>
    </>
  );
}
const show = () => {
  render(<I18nProvider i18n={i18n}><UIProvider><TitleBar /><TopBar /><Shown /></UIProvider></I18nProvider>);
  fireEvent.click(screen.getByText("to editor"));
};
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;
const tab = (name: string) => screen.getByRole("tab", { name }) as HTMLButtonElement;
const shown = () => screen.getByRole("status").textContent;

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  m.work = { pageLayout: false, jobs: [{ id: "clip:0" }], left: [], toExport: [{ id: "clip:0" }], stage: null, paused: false, pause: vi.fn(), resume: vi.fn() };
  m.generate.mockClear();
  m.ws = {
    metadata: { project_name: "Shirahama" }, waypoints: [{ id: "a" }], timeline: { segments: [{ id: "s" }] }, isDirty: false, savedAt: Date.now(),
    canUndoMap: true, canRedoMap: true, canUndoTimeline: true, canRedoTimeline: true,
    undoMap: vi.fn(), redoMap: vi.fn(), undoTimeline: vi.fn(), redoTimeline: vi.fn(),
    setIsDirty: vi.fn(), setMetadata: vi.fn(), setWaypoints: vi.fn(), setActiveWaypointId: vi.fn(),
  };
});
afterEach(cleanup);

it("says when the project was saved last", () => {
  const now = new Date(2026, 11, 24, 14, 0).getTime();
  const ago = (seconds: number) => savedLabel(now - seconds * 1000, false, now);
  expect(savedLabel(now, true, now)).toBe("Unsaved");
  expect(savedLabel(null, false, now)).toBe("Saved");
  expect(ago(20)).toBe("Saved just now");
  expect(ago(120)).toBe("Saved 2 min ago");
  expect(ago(59 * 60)).toBe("Saved 59 min ago");
  expect(ago(60 * 60)).toMatch(/^Saved at 0?1:00/);
  expect(ago(26 * 3600)).toMatch(/^Saved at 12\/23/);
});

it("switches between Map and Video, and undoes what is on screen", () => {
  show();
  expect(tab("Map").getAttribute("aria-selected")).toBe("true");
  fireEvent.click(button("Undo"));
  fireEvent.click(button("Redo"));
  expect(m.ws.undoMap).toHaveBeenCalledTimes(1);
  expect(m.ws.redoMap).toHaveBeenCalledTimes(1);
  fireEvent.click(tab("Video"));
  expect(shown()).toBe("editor timeline false");
  expect(tab("Video").getAttribute("aria-selected")).toBe("true");
  fireEvent.click(button("Undo"));
  fireEvent.click(button("Redo"));
  expect(m.ws.undoTimeline).toHaveBeenCalledTimes(1);
  expect(m.ws.redoTimeline).toHaveBeenCalledTimes(1);
});

it("Generate assets starts the work from the map, then shows how far it is and pauses it", () => {
  show();
  fireEvent.click(button("Generate assets"));
  expect(m.generate).toHaveBeenCalledTimes(1);
  expect(shown()).toBe("editor map false");
  cleanup();
  m.percent = 34;
  m.work = { ...m.work, stage: { kind: "voice", done: 1, total: 3 }, left: [{ id: "clip:0" }] };
  show();
  expect(button("Pause").textContent).toContain("34%");
  fireEvent.click(button("Pause"));
  expect(m.work.pause).toHaveBeenCalled();
  cleanup();
  m.work = { ...m.work, stage: null, paused: true };
  show();
  fireEvent.click(button("Resume"));
  expect(m.work.resume).toHaveBeenCalled();
});

it("Generate assets is off when everything is ready, and not there for a page layout", () => {
  m.work.toExport = [];
  show();
  expect(button("Everything is ready").disabled).toBe(true);
  cleanup();
  m.ws.isDirty = true; // the list is of before this edit
  show();
  expect(button("Generate assets").disabled).toBe(false);
  cleanup();
  m.ws = { ...m.ws, isDirty: false, waypoints: [], timeline: { segments: [] } };
  m.work.jobs = [];
  show();
  expect(button("Generate assets").disabled).toBe(true);
  cleanup();
  m.work.pageLayout = true;
  show();
  expect(screen.queryByRole("button", { name: "Generate assets" })).toBeNull();
});

it("Export video goes to Video with the export window open; going back to the map closes it", () => {
  show();
  fireEvent.click(button("Export video"));
  expect(shown()).toBe("editor timeline new");
  fireEvent.click(screen.getByText("close"));
  expect(shown()).toBe("editor timeline false");
  fireEvent.click(button("Export video"));
  expect(shown()).toBe("editor timeline new");
  fireEvent.click(tab("Map"));
  expect(shown()).toBe("editor map false");
});

it("Back to projects asks first when something is not saved", () => {
  show();
  fireEvent.click(button("Back to projects"));
  expect(shown()).toBe("title_screen map false");
  cleanup();
  m.ws.isDirty = true;
  show();
  fireEvent.click(button("Back to projects"));
  expect(shown()).toBe("editor map false");
  expect(screen.getByRole("dialog")).toBeTruthy();
});

it("nothing here can be used while a video is exported", () => {
  show();
  fireEvent.click(screen.getByText("render"));
  for (const b of [button("Back to projects"), tab("Map"), tab("Video"), button("Undo"), button("Redo"), button("Export video"), button("Settings"), button("Menu")]) expect(b.disabled).toBe(true);
});

it("in Video a new project can be exported before its clips are there", () => {
  m.ws.timeline.segments = [];
  show();
  fireEvent.click(tab("Video"));
  expect(button("Export video").disabled).toBe(false);
});

it("a project without stops and clips has nothing to export", () => {
  m.ws.timeline.segments = [];
  m.ws.waypoints = [];
  show();
  expect(button("Export video").disabled).toBe(true);
  fireEvent.click(tab("Video"));
  expect(button("Export video").disabled).toBe(true);
});
