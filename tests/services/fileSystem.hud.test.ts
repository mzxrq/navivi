import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ written: {} as Record<string, string>, settingsPut: vi.fn() }));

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
  exists: (p: string) => Promise.resolve(!p.endsWith("hud.json") && !/Workspaces\/(kyoto|new_trip)/.test(p)),
  rename: (from: string, to: string) => Promise.resolve(void ((mocks.written[to] = mocks.written[from]), delete mocks.written[from])),
  readTextFile: vi.fn(),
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
});

const save = (meta: Record<string, unknown>) => saveProjectData([], [], meta as any, {}, {});

describe("a themed look for new projects", () => {
  it("writes hud.json when a project's folder is first made", async () => {
    await save({ project_name: "New trip" });
    const [path] = Object.keys(mocks.written).filter((p) => p.endsWith("hud.json"));
    expect(JSON.parse(mocks.written[path])).toEqual({ theme: "auto" });
  });

  it("leaves an existing project without one as it was", async () => {
    await save({ project_id: "kyoto", project_name: "Kyoto", directory_path: "C:/p" });
    expect(Object.keys(mocks.written).some((p) => p.endsWith("hud.json"))).toBe(false);
  });
});
