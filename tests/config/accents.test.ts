import { describe, expect, it } from "vitest";
import { ACCENTS, accentColor, onAccentColor } from "../../src/config/accents";

describe("onAccentColor", () => {
  it("uses dark text on the light pink accent", () => {
    expect(onAccentColor("#ffabdf")).toBe("#0b0f1a");
  });

  it("uses white text on a dark fill", () => {
    expect(onAccentColor("#1e3a8a")).toBe("#ffffff");
  });

  it("has an accent color for every theme, pink included", () => {
    expect(accentColor("pink")).toBe("#ffabdf");
    expect(ACCENTS.map((a) => a.id)).toEqual(["navi", "emerald", "violet", "amber", "rose", "pink"]);
  });
});
