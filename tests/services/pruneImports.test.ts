import { describe, expect, it } from "vitest";
import { isStaleImport } from "../../src/services/pruneImports";

describe("isStaleImport", () => {
  const now = 1_800_000_000_000;
  it("flags timestamped folders older than a week only", () => {
    expect(isStaleImport(String(now - 8 * 24 * 3600 * 1000), now)).toBe(true);
    expect(isStaleImport(`photos-${now - 8 * 24 * 3600 * 1000}`, now)).toBe(true);
    expect(isStaleImport(String(now - 3600 * 1000), now)).toBe(false);
    expect(isStaleImport("my-folder", now)).toBe(false);
  });
});
