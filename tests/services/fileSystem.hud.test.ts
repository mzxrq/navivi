import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ renamed: [] as string[][], hud: { theme: "sea" } as any }));

vi.mock("@tauri-apps/api/path", () => ({
  documentDir: () => Promise.resolve("C:/Docs"),
  join: (...p: string[]) => Promise.resolve(p.join("/")),
  basename: (p: string) => Promise.resolve(p.split("/").pop()),
  dirname: (p: string) => Promise.resolve(p.split("/").slice(0, -1).join("/")),
}));
vi.mock("@tauri-apps/plugin-fs", () => ({
  writeTextFile: vi.fn(() => Promise.resolve()),
  writeFile: vi.fn(),
  mkdir: vi.fn(),
  exists: () => Promise.resolve(true),
  rename: (from: string, to: string) => Promise.resolve(void mocks.renamed.push([from, to])),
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
    settings: { put: vi.fn((_id: string, settings: unknown) => Promise.resolve(settings)) },
    appSettings: { get: vi.fn(() => Promise.resolve(null)) },
    routeCache: { replace: vi.fn() },
  },
}));

import { saveProjectData } from "../../src/services/fileSystem";

beforeEach(() => {
  mocks.renamed = [];
});

const save = (settings: Record<string, unknown>) =>
  saveProjectData([], [], { project_id: "kyoto", project_name: "Kyoto", directory_path: "C:/p" } as any, settings, {});

describe("an older project's hud.json", () => {
  it("is set aside once the look is saved in the settings", async () => {
    await save({ hud: mocks.hud });
    expect(mocks.renamed.filter(([from]) => from.endsWith("hud.json"))).toEqual([["C:/p/hud.json", "C:/p/hud.json.bak"]]);
  });

  it("stays where it is while the project has no hud setting", async () => {
    await save({});
    expect(mocks.renamed.filter(([from]) => from.endsWith("hud.json"))).toEqual([]);
  });
});
