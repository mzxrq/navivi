// @vitest-environment jsdom
// Regression tests for the issues in TEST_REPORT.md.
import { i18n } from "@lingui/core";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  waypoints: [] as any[],
  toast: vi.fn(),
  files: {} as Record<string, string>,
  unzip: vi.fn(),
  copied: [] as string[],
}));

vi.mock("@tauri-apps/api/window", () => ({ getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}), destroy: vi.fn() }) }));
vi.mock("@tauri-apps/api/path", () => ({
  documentDir: () => Promise.resolve("C:/Docs"),
  homeDir: () => Promise.resolve("C:/Home"),
  join: (...p: string[]) => Promise.resolve(p.join("/")),
  basename: (p: string) => Promise.resolve(p.split("/").pop()),
  dirname: (p: string) => Promise.resolve(p.split("/").slice(0, -1).join("/")),
}));
vi.mock("@tauri-apps/plugin-fs", () => ({
  readTextFile: (p: string) => (p in mocks.files ? Promise.resolve(mocks.files[p]) : Promise.reject(new Error(`no such file: ${p}`))),
  readDir: () => Promise.reject(new Error("not a directory")),
  exists: () => Promise.resolve(false),
  readFile: vi.fn(), writeFile: vi.fn(), writeTextFile: vi.fn(), mkdir: vi.fn(), rename: vi.fn(), remove: vi.fn(), open: vi.fn(),
  copyFile: (_from: string, to: string) => Promise.resolve(void mocks.copied.push(to)), BaseDirectory: {},
}));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn(), convertFileSrc: (p: string) => p }));
vi.mock("../../src/services/backend", () => ({ call: (cmd: string, args: unknown) => (cmd === "unzip_project" ? mocks.unzip(args) : Promise.resolve()) }));
vi.mock("../../src/services/mapKeys", () => ({ loadMapKeys: () => Promise.resolve({}), saveMapKeys: vi.fn() }));
vi.mock("../../src/services/db", () => ({
  db: { appSettings: { get: () => Promise.resolve(null), set: vi.fn(() => Promise.resolve()) }, projects: { touchOpened: vi.fn(), get: vi.fn() }, settings: {}, versions: {}, routeCache: {} },
}));
vi.mock("../../src/services/versionHistory", () => ({ deleteProjectVersion: vi.fn(), listProjectVersions: () => Promise.resolve([]), loadProjectVersion: vi.fn(), saveProjectVersion: vi.fn() }));
vi.mock("../../src/services/projectStore", () => ({ listRecents: () => Promise.resolve([]), syncProjectOnOpen: vi.fn() }));
vi.mock("../../src/components/ui/UnsavedChanges", () => ({ UnsavedChanges: () => null }));
vi.mock("../../src/hooks/useUI", () => ({
  useUI: () => ({ editorMode: "map", currentView: "editor", isRendering: false, isBackgroundRender: false, showToast: mocks.toast, setCurrentView: vi.fn(), setAutoDirectorData: vi.fn() }),
}));

vi.setConfig({ testTimeout: 30_000 });

beforeEach(() => {
  i18n.loadAndActivate({ locale: "en", messages: {} });
  mocks.waypoints = [];
  mocks.files = {};
  mocks.copied = [];
  mocks.toast.mockReset();
  mocks.unzip.mockReset();
  vi.unstubAllGlobals();
});

const gpx = (body: string) => `<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">${body}</gpx>`;
const toasts = (kind: string) => mocks.toast.mock.calls.filter((c) => c[1] === kind).map((c) => c[0]);

describe("saving", () => {
  beforeEach(() => vi.resetModules());

  it("A1: a timeline.json that could not be written is reported, not counted as saved", async () => {
    vi.doMock("../../src/services/fileSystem", () => ({
      saveProjectData: () => Promise.resolve({ projectDir: "C:/p", projId: "p", projName: "P", nvvPath: null }),
      saveTimelineManifest: () => Promise.resolve(false), // what it returns on a locked or read-only file
      loadProjectData: vi.fn(), scanProjectsOnDisk: () => Promise.resolve([]), loadTimelineData: vi.fn(), loadRouteCache: vi.fn(),
      tidyProjectFolder: vi.fn(), readRenderedOverviewNarration: vi.fn(),
    }));
    const { useWorkspace, WorkspaceProvider } = await import("../../src/hooks/useWorkspace");
    (await import("@lingui/core")).i18n.loadAndActivate({ locale: "en", messages: {} });
    const wrapper = ({ children }: { children: ReactNode }) => <WorkspaceProvider>{children}</WorkspaceProvider>;
    const { result } = renderHook(() => useWorkspace(), { wrapper });
    await act(async () => {});
    act(() => result.current.setIsDirty(true));
    let error: unknown;
    await act(async () => void (await result.current.saveProject().catch((e) => (error = e))));
    expect(error !== undefined && result.current.isDirty).toBe(true);
    // The folder is still remembered, so the next try does not make a second project.
    expect(result.current.metadata.directory_path).toBe("C:/p");
  });

  it("A10: a damaged timeline.json is backed up and the user is told", async () => {
    vi.doMock("../../src/services/fileSystem", () => ({
      loadTimelineData: () => Promise.reject(new SyntaxError("bad json")), scanProjectsOnDisk: () => Promise.resolve([]),
      saveProjectData: vi.fn(), saveTimelineManifest: vi.fn(), loadProjectData: vi.fn(), loadRouteCache: vi.fn(),
      tidyProjectFolder: vi.fn(), readRenderedOverviewNarration: vi.fn(),
    }));
    const { useWorkspace, WorkspaceProvider } = await import("../../src/hooks/useWorkspace");
    (await import("@lingui/core")).i18n.loadAndActivate({ locale: "en", messages: {} });
    const wrapper = ({ children }: { children: ReactNode }) => <WorkspaceProvider>{children}</WorkspaceProvider>;
    const { result } = renderHook(() => useWorkspace(), { wrapper });
    await act(async () => void (await result.current.autoLoadTimeline("C:/p")));
    expect(mocks.copied).toEqual(["C:/p/timeline.json.bak"]);
    expect(toasts("error")).toHaveLength(1);
  });
});

describe("GPX import", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.doMock("../../src/hooks/useWorkspace", () => ({
      useWorkspace: () => ({ waypoints: mocks.waypoints, setWaypoints: (next: any) => (mocks.waypoints = typeof next === "function" ? next(mocks.waypoints) : next), setRoutePoints: vi.fn(), setIsDirty: vi.fn() }),
    }));
  });

  const importFile = async (text: string) => {
    mocks.files["C:/in.gpx"] = text;
    const { useFileActions } = await import("../../src/hooks/useFileActions");
    // The language macro reads the same i18n instance after resetModules.
    (await import("@lingui/core")).i18n.loadAndActivate({ locale: "en", messages: {} });
    const { result } = renderHook(() => useFileActions());
    await result.current.importRouteFile("C:/in.gpx");
  };

  it("A2: a file that is not GPX is an error, not 'Imported 0 waypoints successfully'", async () => {
    await importFile("this is not a gpx file");
    expect(toasts("success")).toEqual([]);
  });

  it("A3: impossible coordinates are not imported", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
    await importFile(gpx(`<wpt lat="999" lon="999"><name>Nowhere</name></wpt>`));
    expect(mocks.waypoints).toEqual([]);
  });

  it("A4: a stop added while names are being looked up survives the import", async () => {
    mocks.waypoints = [{ id: "old" }];
    vi.stubGlobal("fetch", () => {
      mocks.waypoints = [...mocks.waypoints, { id: "added-during-import" }]; // the user keeps working
      return Promise.reject(new Error("offline"));
    });
    await importFile(gpx(`<wpt lat="34" lon="135"></wpt>`));
    expect(mocks.waypoints.map((w) => w.id)).toContain("added-during-import");
  });
});

describe("opening a project", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.doUnmock("../../src/services/fileSystem");
  });

  it("A5: a damaged .nvv is explained, not reported as a JSON syntax error", async () => {
    mocks.unzip.mockRejectedValue(new Error("invalid Zip archive"));
    mocks.files["C:/dl/broken.nvv"] = "PK\u0003\u0004 truncated";
    const { loadProjectData } = await import("../../src/services/fileSystem");
    const error = await loadProjectData("C:/dl/broken.nvv").catch((e) => e);
    expect(error).not.toBeInstanceOf(SyntaxError);
  });

  it("A6: an absolute path written with forward slashes stays as it is", async () => {
    mocks.files["C:/dl/p.nvv"] = JSON.stringify({ waypoints: [{ images: ["D:/Photos/a.jpg"] }] });
    mocks.unzip.mockRejectedValue(new Error("not a zip"));
    const { loadProjectData } = await import("../../src/services/fileSystem");
    const loaded = await loadProjectData("C:/dl/p.nvv");
    expect(loaded!.data.waypoints[0].images[0]).toBe("D:/Photos/a.jpg");
  });
});
