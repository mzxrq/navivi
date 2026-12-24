// @vitest-environment jsdom
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { expect, it, vi } from "vitest";

const files = vi.hoisted(() => ({ timelineFromDraft: vi.fn() }));

vi.mock("@tauri-apps/api/window", () => ({ getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}), destroy: vi.fn() }) }));
vi.mock("../../src/services/db", () => ({ db: { appSettings: { get: vi.fn(async () => null), set: vi.fn(), delete: vi.fn(), list: vi.fn() }, projects: {}, settings: {}, versions: {}, routeCache: {} } }));
vi.mock("../../src/services/fileSystem", () => ({
  saveProjectData: vi.fn(), loadProjectData: vi.fn(), scanProjectsOnDisk: vi.fn(async () => []), loadTimelineData: vi.fn(),
  loadRouteCache: vi.fn(), tidyProjectFolder: vi.fn(), saveTimelineManifest: vi.fn(), timelineFromDraft: files.timelineFromDraft,
}));
vi.mock("../../src/services/versionHistory", () => ({ deleteProjectVersion: vi.fn(), listProjectVersions: vi.fn(async () => []), loadProjectVersion: vi.fn(), saveProjectVersion: vi.fn() }));
vi.mock("../../src/services/projectStore", () => ({ listRecents: vi.fn(async () => []), syncProjectOnOpen: vi.fn() }));
vi.mock("../../src/hooks/useUI", () => ({ useUI: () => ({ editorMode: "map", isRendering: false, isBackgroundRender: false, showToast: vi.fn(), setCurrentView: vi.fn() }) }));
vi.mock("../../src/components/ui/UnsavedChanges", () => ({ UnsavedChanges: () => null }));

import { useWorkspace, WorkspaceProvider } from "../../src/hooks/useWorkspace";
import { saveProjectData, saveTimelineManifest } from "../../src/services/fileSystem";
import { emptyTimeline } from "../../src/features/editor/model";

const wrapper = ({ children }: { children: ReactNode }) => <WorkspaceProvider>{children}</WorkspaceProvider>;
const intro = (over = {}) => ({ id: "a", label: "intro", kind: "intro", video: "00_intro.mp4", videoDuration: 6, trimIn: 0, trimOut: 6, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0, gen: "[0,[],[],null]", state: "estimated", ...over });
const draft = (over = {}) => ({ ...emptyTimeline(), segments: [intro(over)] });

it("puts a finished part in without an undo step, and saves it later", async () => {
  const { result } = renderHook(() => useWorkspace(), { wrapper });
  await act(async () => result.current.setMetadata((m) => ({ ...m, directory_path: "p" })));
  files.timelineFromDraft.mockResolvedValue(draft());
  await act(async () => result.current.mergeBackground("p", []));
  expect(result.current.timeline.segments[0].state).toBe("estimated");
  expect(result.current.isDirty).toBe(true);
  expect(result.current.canUndoTimeline).toBe(false);

  act(() => result.current.setTimeline((t) => ({ ...t, customized: true, segments: t.segments.map((s) => ({ ...s, volume: 0.3 })) })));
  files.timelineFromDraft.mockResolvedValue(draft({ videoDuration: 7, trimOut: 7, state: undefined }));
  await act(async () => result.current.mergeBackground("p", []));
  expect(result.current.timeline.segments[0]).toMatchObject({ volume: 0.3, videoDuration: 7 });
  act(() => result.current.undoTimeline());
  expect(result.current.timeline.segments[0]).toMatchObject({ volume: 1, videoDuration: 7 });
});

it("a part of the project that was open before is not put into this one", async () => {
  const { result } = renderHook(() => useWorkspace(), { wrapper });
  await act(async () => result.current.setMetadata((m) => ({ ...m, directory_path: "p" })));
  let finish: (t: unknown) => void = () => {};
  files.timelineFromDraft.mockReturnValue(new Promise((r) => (finish = r)));
  const late = result.current.mergeBackground("p", []);
  await act(async () => result.current.setMetadata((m) => ({ ...m, directory_path: "other" })));
  await act(async () => { finish(draft()); await late; });
  expect(result.current.timeline.segments).toEqual([]);
});

it("knows when the project was saved", async () => {
  const { result } = renderHook(() => useWorkspace(), { wrapper });
  expect(result.current.savedAt).toBeNull();
  vi.mocked(saveProjectData).mockResolvedValue({ projectDir: "p", projName: "P", projId: "1" } as any);
  vi.mocked(saveTimelineManifest).mockResolvedValue(true);
  const before = Date.now();
  await act(async () => void (await result.current.saveProject()));
  expect(result.current.savedAt).toBeGreaterThanOrEqual(before);
  act(() => result.current.resetWorkspace());
  expect(result.current.savedAt).toBeNull();
});

it("a part that arrives during a drag waits until it is let go", async () => {
  const { result } = renderHook(() => useWorkspace(), { wrapper });
  await act(async () => result.current.setMetadata((m) => ({ ...m, directory_path: "p" })));
  files.timelineFromDraft.mockResolvedValue(draft());
  await act(async () => result.current.mergeBackground("p", []));
  const base = result.current.timeline;
  files.timelineFromDraft.mockResolvedValue(draft({ videoDuration: 7, trimOut: 7, state: undefined }));

  window.dispatchEvent(new Event("pointerdown"));
  let late!: Promise<unknown>;
  await act(async () => { late = result.current.mergeBackground("p", []); await new Promise((r) => setTimeout(r, 20)); });
  expect(result.current.timeline).toBe(base);
  await act(async () => {
    window.addEventListener("pointerup", () => result.current.setTimeline({ ...base, segments: base.segments.map((s) => ({ ...s, volume: 0.3 })) }), { once: true });
    window.dispatchEvent(new Event("pointerup"));
    await late;
  });
  expect(result.current.timeline.segments[0]).toMatchObject({ volume: 0.3, videoDuration: 7 });
  expect(result.current.timeline.segments[0].state).toBeUndefined();
});

it("two saves of a new project use one folder", async () => {
  const { result } = renderHook(() => useWorkspace(), { wrapper });
  const save = vi.mocked(saveProjectData).mockReset().mockResolvedValue({ projectDir: "p", projName: "P", projId: "1" } as any);
  vi.mocked(saveTimelineManifest).mockResolvedValue(true);
  await act(async () => void (await Promise.all([result.current.saveProject(), result.current.saveProject()])));
  expect(save.mock.calls.map((c) => (c[2] as any).directory_path)).toEqual(["", "p"]);
});

it("a save that ends after another project was started leaves that one alone", async () => {
  const { result } = renderHook(() => useWorkspace(), { wrapper });
  let finish: (r: any) => void = () => {};
  const save = vi.mocked(saveProjectData).mockReset().mockReturnValueOnce(new Promise((r) => (finish = r)) as any);
  vi.mocked(saveTimelineManifest).mockResolvedValue(true);
  let late!: Promise<unknown>;
  await act(async () => void (late = result.current.saveProject()));
  act(() => result.current.resetWorkspace());
  act(() => result.current.setIsDirty(true));
  await act(async () => { finish({ projectDir: "old", projName: "Old", projId: "1" }); await late; });
  expect(result.current.metadata.directory_path).toBe("");
  expect(result.current.savedAt).toBeNull();
  expect(result.current.isDirty).toBe(true);
  save.mockResolvedValue({ projectDir: "new", projName: "New", projId: "2" } as any);
  await act(async () => void (await result.current.saveProject()));
  expect((save.mock.calls[1][2] as any).directory_path).toBe("");
  expect(result.current.metadata.directory_path).toBe("new");
});
