import { beforeEach, describe, expect, it, vi } from "vitest";
import { setAside, settleAside } from "../../src/utils/setAside";

const files = new Map<string, string>();
vi.mock("@tauri-apps/plugin-fs", () => ({
  exists: async (p: string) => files.has(p),
  remove: async (p: string) => void files.delete(p),
  rename: async (from: string, to: string) => {
    files.set(to, files.get(from)!);
    files.delete(from);
  },
}));

describe("a redo's old files", () => {
  beforeEach(async () => {
    await settleAside(true);
    files.clear();
    files.set("a.wav", "old a").set("b.wav", "old b");
    await setAside("a.wav");
    await setAside("b.wav");
    await setAside("missing.wav");
  });

  it("are out of the way, so the pipeline makes them again", () => {
    expect(files.has("a.wav")).toBe(false);
  });

  it("come back after a failed run, except where a new one was made", async () => {
    files.set("a.wav", "new a");
    await settleAside(false);
    expect(Object.fromEntries(files)).toEqual({ "a.wav": "new a", "b.wav": "old b" });
  });

  it("are thrown away after a good run", async () => {
    files.set("a.wav", "new a");
    await settleAside(true);
    expect(Object.fromEntries(files)).toEqual({ "a.wav": "new a" });
  });
});
