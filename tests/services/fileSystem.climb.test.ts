import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ written: {} as Record<string, string>, settingsPut: vi.fn(), onDisk: "" }));

vi.mock("@tauri-apps/api/path", () => ({
  documentDir: () => Promise.resolve("C:/Docs"),
  join: (...p: string[]) => Promise.resolve(p.join("/")),
  basename: (p: string) => Promise.resolve(p.split("/").pop()),
  dirname: (p: string) => Promise.resolve(p.split("/").slice(0, -1).join("/")),
}));
vi.mock("@tauri-apps/plugin-fs", () => ({
  writeTextFile: (path: string, text: string) => Promise.resolve(void (mocks.written[path] = text)),
  writeFile: vi.fn(),
  mkdir: vi.fn(),
  exists: () => Promise.resolve(true),
  rename: (from: string, to: string) => Promise.resolve(void ((mocks.written[to] = mocks.written[from]), delete mocks.written[from])),
  readTextFile: () => (mocks.onDisk ? Promise.resolve(mocks.onDisk) : Promise.reject(new Error("no file"))),
  readDir: vi.fn(),
  open: vi.fn(),
  BaseDirectory: {},
}));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn(), convertFileSrc: (p: string) => p }));
vi.mock("@lingui/core", () => ({ i18n: { locale: "en" } }));
vi.mock("../../src/services/db", () => ({
  db: {
    projects: {
      get: vi.fn(() => Promise.resolve(null)),
      upsert: vi.fn((input: any) => Promise.resolve({ ...input, userId: null, createdAt: "t", updatedAt: 1, videoTitle: "", videoSubtitle: "", enableIntro: true })),
    },
    settings: { put: mocks.settingsPut },
    appSettings: { get: vi.fn(() => Promise.resolve(null)) },
    routeCache: { replace: vi.fn() },
  },
}));

import { saveProjectData } from "../../src/services/fileSystem";

beforeEach(() => {
  mocks.written = {};
  // The backend hands back what it stored.
  mocks.settingsPut.mockReset().mockImplementation((_id: string, settings: unknown) => Promise.resolve(settings));
});

describe("the climb of a leg", () => {
  const stops = [
    { id: "a", lat: 33.1, lng: 135.1, name: "A", routeMode: "walking" },
    { id: "b", lat: 33.2, lng: 135.2, name: "B", routeMode: "walking" },
  ] as any[];
  const key = "33.10000,135.10000|33.20000,135.20000|walking|";
  // No map key: the height lookup gives nothing, as when it is offline or a tile is slow.
  const save = async (waypoints: any[]) => {
    await saveProjectData(waypoints, [], { project_id: "kyoto", project_name: "Kyoto", directory_path: "C:/p" }, { fps: 30 }, {});
    return JSON.parse(mocks.written["C:/p/job_config.json"]).waypoints[0];
  };

  it("is kept when it cannot be looked up again, so the walks are not made again", async () => {
    mocks.onDisk = JSON.stringify({ waypoints: [{ id: "a", legAscentM: 72, legAscentKey: key }, { id: "b" }] });
    expect(await save(stops)).toMatchObject({ legAscentM: 72, legAscentKey: key });
  });

  it("goes when the leg is another one, or nothing was saved", async () => {
    expect((await save([stops[0], { ...stops[1], lat: 33.3 }])).legAscentM).toBeUndefined();
    mocks.onDisk = "";
    expect((await save(stops)).legAscentM).toBeUndefined();
  });
});
