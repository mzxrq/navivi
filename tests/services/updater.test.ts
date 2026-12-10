import { beforeEach, describe, expect, it, vi } from "vitest";

const store = new Map<string, unknown>();
const call = vi.fn();
vi.mock("../../src/services/backend", () => ({ call: (...args: unknown[]) => call(...args) }));
vi.mock("../../src/services/db", () => ({
  db: { appSettings: { get: async (k: string) => store.get(k) ?? null, set: async (k: string, v: unknown) => void store.set(k, v) } },
}));

const info = { supported: true, available: true, currentVersion: "1.0.0", latestVersion: "1.1.0", notes: "", size: 1 };
const load = () => import("../../src/services/updater");

beforeEach(() => {
  vi.resetModules();
  store.clear();
  call.mockReset();
});

describe("checkForUpdate", () => {
  it("checks automatically once a day, and manually any time", async () => {
    const u = await load();
    call.mockResolvedValue({ ...info, available: false });
    await u.checkForUpdate();
    await u.checkForUpdate();
    expect(call).toHaveBeenCalledTimes(1);
    await u.checkForUpdate(true);
    expect(call).toHaveBeenCalledTimes(2);
  });

  it("offers an update again on the next start until it is skipped", async () => {
    call.mockResolvedValue(info);
    let u = await load();
    await u.checkForUpdate();
    expect(u.isOffered(u.getUpdate())).toBe(true);
    expect(store.has("update_last_checked_at")).toBe(false);
    await u.skipUpdate();
    expect(u.isOffered(u.getUpdate())).toBe(false);
    vi.resetModules();
    u = await load();
    await u.checkForUpdate();
    expect(u.isOffered(u.getUpdate())).toBe(false);
  });

  it("is silent about an offline automatic check", async () => {
    const u = await load();
    call.mockRejectedValue("offline");
    await u.checkForUpdate();
    expect(u.getUpdate().error).toBe("");
    await u.checkForUpdate(true);
    expect(u.getUpdate().error).toBe("offline");
  });
});
