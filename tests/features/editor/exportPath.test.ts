import { expect, it, vi } from "vitest";
import { exportFileName, nextExportPath, withMp4 } from "../../../src/features/editor/exportPath";

const taken = new Set(["P/export/trip261221-1.mp4", "P/export/trip261221-2.mp4"]);
vi.mock("@tauri-apps/api/path", () => ({ join: async (...p: string[]) => p.join("/") }));
vi.mock("@tauri-apps/plugin-fs", () => ({ exists: async (p: string) => taken.has(p) }));

vi.stubGlobal("localStorage", { getItem: () => null });
const day = new Date(2026, 11, 21);

it("names the file after the project, date and number", () => {
  expect(exportFileName("犬鳴山", day, 1)).toBe("犬鳴山261221-1.mp4");
  expect(exportFileName('a/b: "c"', new Date(2027, 0, 5), 3)).toBe("a b c270105-3.mp4");
  expect(exportFileName("  ", day, 1)).toBe("video261221-1.mp4");
});

it("takes the first number not used yet", async () => {
  expect(await nextExportPath("P", "trip", day)).toBe("P/export/trip261221-3.mp4");
});

it("adds .mp4 only when missing", () => {
  expect(withMp4("D:\\v\\trip")).toBe("D:\\v\\trip.mp4");
  expect(withMp4("D:\\v\\trip.MP4")).toBe("D:\\v\\trip.MP4");
});
