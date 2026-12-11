import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ written: {} as Record<string, string>, invoke: vi.fn(), exists: vi.fn() }));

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
  exists: mocks.exists,
  rename: (from: string, to: string) => Promise.resolve(void ((mocks.written[to] = mocks.written[from]), delete mocks.written[from])),
  readTextFile: vi.fn(),
  readDir: vi.fn(),
  open: vi.fn(),
  BaseDirectory: {},
}));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: mocks.invoke, convertFileSrc: (p: string) => p }));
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

const logo = { file: "assets/image/mark.png", corner: "top-left", size: 8 };

beforeEach(() => {
  mocks.written = {};
  mocks.exists.mockReset().mockResolvedValue(true);
  mocks.invoke.mockReset().mockImplementation((_cmd: string, args: any) => Promise.resolve(`${args.targetDir}/mark (2).png`));
});

const saveAs = async () => {
  const stop = { id: "w0", lat: 35, lng: 135, name: "Stop", routeMode: "walking" };
  await saveProjectData([stop] as any, [], { project_id: "kyoto", project_name: "Kyoto", directory_path: "C:/old" } as any,
    { logo }, {}, undefined, false, "copy");
  const path = Object.keys(mocks.written).find((p) => p.endsWith("job_config.json"))!;
  return { path, config: JSON.parse(mocks.written[path]) };
};

describe("saving a project with a logo under a new folder", () => {
  it("copies the logo along and points at the copy", async () => {
    const { path, config } = await saveAs();
    const dir = path.replace("/job_config.json", "");
    expect(mocks.invoke).toHaveBeenCalledWith("copy_asset_file",
      expect.objectContaining({ sourcePath: "C:/old/assets/image/mark.png", targetDir: `${dir}/assets/image` }));
    expect(config.settings.logo).toEqual({ ...logo, file: "assets/image/mark (2).png" });
  });

  it("still saves when the old picture is gone", async () => {
    mocks.exists.mockImplementation((p: string) => Promise.resolve(p !== "C:/old/assets/image/mark.png"));
    const { config } = await saveAs();
    expect(mocks.invoke).not.toHaveBeenCalledWith("copy_asset_file", expect.anything());
    expect(config.settings.logo).toEqual(logo);
  });
});
