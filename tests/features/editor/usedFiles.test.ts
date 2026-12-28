import { expect, it, vi } from "vitest";

vi.mock("@tauri-apps/api/path", () => ({ dirname: async (p: string) => p.replace(/[\\/][^\\/]*$/, ""), basename: async (p: string) => p.split(/[\\/]/).pop() }));
vi.mock("@tauri-apps/plugin-fs", () => ({ exists: async () => true }));
vi.mock("../../../src/services/backend", () => ({ call: async (_: string, a: { targetDir: string; targetName: string }) => `${a.targetDir}\\${a.targetName}` }));

import { emptyTimeline } from "../../../src/features/editor/model";
import { isUsed, usedFiles } from "../../../src/features/editor/usedFiles";
import { importAssets } from "../../../src/utils/fileNames";

it("knows a stop's photo by its copy in the project, whose name is another one", async () => {
  const photo = "D:\\Camera\\DSC_1.JPG";
  const stop = { images: [photo] } as never;
  expect(isUsed("assets/image/Cave-1-1.JPG", usedFiles(emptyTimeline(), [stop]))).toBe(false);
  await importAssets("C:\\Work\\Trip\\assets\\image", [photo], new Map([[photo, "Cave-1-1.JPG"]]));
  const used = usedFiles(emptyTimeline(), [stop]);
  expect([isUsed("assets/image/Cave-1-1.JPG", used), isUsed("assets/image/Cave-1-2.JPG", used)]).toEqual([true, false]);
});

it("counts the logo and the stops' own markers, which the video draws too", () => {
  const used = usedFiles(emptyTimeline(), [{ customMarker: "/p/assets/image/pin.png" } as never], "assets/image/logo.png");
  expect(["assets/image/pin.png", "assets/image/logo.png"].map((f) => isUsed(f, used))).toEqual([true, true]);
});
