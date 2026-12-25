// @vitest-environment jsdom
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ ws: {} as any, ui: {} as any }));
vi.mock("../../src/hooks/useWorkspace", () => ({ useWorkspace: () => m.ws }));
vi.mock("../../src/hooks/useUI", () => ({ useUI: () => m.ui }));

import { useAutoSave } from "../../src/hooks/useAutoSave";

beforeEach(() => {
  vi.useFakeTimers();
  m.ws = { settings: { auto_save_interval: 3 }, metadata: { directory_path: "" }, waypoints: [{ id: "a" }], isDirty: true, dirtyRevision: 1, saveProject: vi.fn(async () => "p") };
  m.ui = { currentView: "editor", editorMode: "map", showToast: vi.fn() };
});
afterEach(() => vi.useRealTimers());

const after = async (ms: number) => {
  renderHook(() => useAutoSave());
  await vi.advanceTimersByTimeAsync(ms);
  return m.ws.saveProject.mock.calls.length;
};

it("gives a new project its folder once it has a stop", async () => {
  expect(await after(3000)).toBe(1);
});

it("leaves a new project without a stop unsaved", async () => {
  m.ws.waypoints = [];
  expect(await after(9000)).toBe(0);
});

it("saves a new project at once when Video is opened, also with auto-save off", async () => {
  m.ws.settings.auto_save_interval = 0;
  m.ui.editorMode = "timeline";
  expect(await after(0)).toBe(1);
});

it("auto-save that is off stays off on the map and for a saved project", async () => {
  m.ws.settings.auto_save_interval = 0;
  expect(await after(9000)).toBe(0);
  m.ws.metadata.directory_path = "p";
  m.ui.editorMode = "timeline";
  expect(await after(9000)).toBe(0);
});

it("does not save behind the project list", async () => {
  m.ui.currentView = "title_screen";
  expect(await after(9000)).toBe(0);
});
