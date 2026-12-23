import { beforeEach, expect, it, vi } from "vitest";

const exists = vi.fn<(path: string) => Promise<boolean>>();
vi.mock("@tauri-apps/plugin-fs", () => ({ exists, rename: vi.fn(), writeTextFile: vi.fn() }));
vi.mock("@tauri-apps/api/path", () => ({ join: async (...parts: string[]) => parts.join("/") }));

const { toAbsoluteProjectPath } = await import("../../src/services/projectfs/paths");
beforeEach(() => exists.mockReset().mockResolvedValue(false));

it("does not ask the disk about files in the project's own folder: a project has hundreds of card pictures", async () => {
  for (const path of ["C:/Navivi/trip/assets/a.png", "c:\\navivi\\Trip\\assets\\a.png"]) expect(await toAbsoluteProjectPath(path, "C:\\Navivi\\trip\\")).toBe(path);
  expect(await toAbsoluteProjectPath("assets/a.png", "C:/Navivi/trip")).toBe("C:/Navivi/trip/assets/a.png");
  expect(exists).not.toHaveBeenCalled();
});

it("finds the files of a project that was moved, and keeps other files that are still there", async () => {
  expect(await toAbsoluteProjectPath("D:/old/trip/assets/a.png", "C:/Navivi/trip")).toBe("C:/Navivi/trip/assets/a.png");
  expect(await toAbsoluteProjectPath("C:/Navivi/trip2/assets/a.png", "C:/Navivi/trip")).toBe("C:/Navivi/trip/assets/a.png");
  exists.mockResolvedValue(true);
  expect(await toAbsoluteProjectPath("D:/music/assets/a.mp3", "C:/Navivi/trip")).toBe("D:/music/assets/a.mp3");
});
