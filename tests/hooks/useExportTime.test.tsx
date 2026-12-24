// @vitest-environment jsdom
import { cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { i18n } from "@lingui/core";

const m = vi.hoisted(() => ({ ws: {} as any, ui: {} as any, work: {} as any, walks: [] as any[], asked: 0, estimate: { estimate: null as any, measuring: false }, refresh: vi.fn() }));
vi.mock("../../src/hooks/useWorkspace", () => ({ useWorkspace: () => m.ws }));
vi.mock("../../src/hooks/useUI", () => ({ useUI: () => m.ui }));
vi.mock("../../src/hooks/useBackgroundWork", () => ({ useBackground: () => m.work, refreshWork: m.refresh }));
vi.mock("../../src/hooks/useRenderEstimate", () => ({ useRenderEstimate: () => m.estimate }));
vi.mock("../../src/services/sidecar", () => ({ callSidecarUtility: async () => (m.asked++, { success: true, walks: m.walks }) }));

import { useLiveWalks } from "../../src/features/editor/live/useLiveWalks";
import { useExportTime } from "../../src/hooks/useExportTime";
import { emptyTimeline } from "../../src/features/editor/model";
import { formatDuration } from "../../src/services/renderEstimate";

const job = (id: string, seconds: number, state = "missing") => ({ id, kind: id.split(":")[0], state, key: "k", seconds });
const clip = { id: "c", label: "C", kind: "waypoint", video: "assets/video/route/02_waypoint_02_C.mp4", videoDuration: 15, trimIn: 0, trimOut: 15, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0 };
let n = 0;

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  m.asked = 0;
  m.refresh.mockClear();
  m.walks = [{ leg: 2, color: [1, 2, 3], recorded: false, plan: null }];
  m.estimate = { estimate: null, measuring: false };
  m.ui = { editorMode: "map", isRendering: false };
  m.ws = { metadata: { directory_path: `C:/t${n++}` }, waypoints: [{ id: "a", name: "A" }, { id: "b", name: "B" }, { id: "c", name: "C" }], settings: {}, isDirty: false, timeline: { ...emptyTimeline(), segments: [clip] } };
  const missing = job("clip:0", 180);
  m.work = { jobs: [missing, job("walk:2", 50, "ready")], parts: [], toExport: [missing], pageLayout: false, recordSeconds: { "2": 60 }, exportRates: { "1080p": 4 }, measured: true, unlisted: "" };
});
afterEach(cleanup);

it("counts the parts to make, the walks to record and the file, like the export window", async () => {
  const { result } = renderHook(() => useExportTime());
  await waitFor(() => expect(result.current.seconds).toBe(300)); // 180 + 60 + 15 s of video at 4 s
  expect(formatDuration(result.current.seconds!)).toBe("5 min");
  expect(result.current.rough).toBe(false);
});

it("in Video it uses the walks Video asked for, and asks nothing itself", async () => {
  m.ui.editorMode = "timeline";
  const { result } = renderHook(() => useExportTime());
  expect(m.asked).toBe(0);
  expect(result.current.seconds).toBeNull(); // the walks are not known yet
  renderHook(() => useLiveWalks(m.ws.metadata.directory_path, ""));
  await waitFor(() => expect(result.current.seconds).toBe(300));
  expect(m.asked).toBe(1);
});

it("before there is a timeline, the parts tell how long the video will be", async () => {
  m.ws.timeline = emptyTimeline();
  m.walks = [];
  m.work.parts = [{ file_path: "a.mp4", video_duration: 10 }, { file_path: "b.mp4", video_duration: 5 }];
  const { result } = renderHook(() => useExportTime());
  await waitFor(() => expect(result.current.seconds).toBe(240));
});

it("says nothing while this PC's speed is not known; a page-layout project uses the pipeline's estimate", async () => {
  m.work.exportRates = null;
  const { result, rerender } = renderHook(() => useExportTime());
  await waitFor(() => expect(m.asked).toBe(1));
  expect(result.current.seconds).toBeNull();
  m.work = { ...m.work, pageLayout: true };
  m.estimate = { estimate: { stages: { route: 600, export: 120 }, low_seconds: 700, high_seconds: 1400, total_seconds: 720 }, measuring: false };
  rerender();
  expect(result.current.seconds).toBe(720);
  expect(result.current.rough).toBe(true);
});

it("lists the parts again once this PC's speed was measured", () => {
  m.estimate = { estimate: null, measuring: true };
  const { rerender } = renderHook(() => useExportTime());
  expect(m.refresh).not.toHaveBeenCalled();
  m.estimate = { estimate: null, measuring: false };
  rerender();
  expect(m.refresh).toHaveBeenCalledTimes(1);
});

it("does not list them, which would save, while there are unsaved edits", () => {
  m.ws.isDirty = true;
  m.estimate = { estimate: null, measuring: true };
  const { rerender } = renderHook(() => useExportTime());
  m.estimate = { estimate: null, measuring: false };
  rerender();
  expect(m.refresh).not.toHaveBeenCalled();
});
