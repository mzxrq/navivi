import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchSingleSegment } from "../../../src/features/map/hooks/useMapRouting";

const a = { lat: 1, lng: 1 };
const b = { lat: 2, lng: 2 };

describe("fetchSingleSegment", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("says when no router answered and the line is only straight", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("offline"); }));
    expect((await fetchSingleSegment(0, a, b, "driving", "k", "")).failed).toBe(true);
    expect((await fetchSingleSegment(0, a, b, "direct", "k", "")).failed).toBe(false);
  });
});
