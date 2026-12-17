import { describe, expect, it } from "vitest";
import { ACCENTS, accentColor, onAccent } from "../../src/config/accents";

describe("accents", () => {
  it("uses white text on the blue accent and dark text on pink", () => {
    expect(onAccent("navi")).toBe("#ffffff");
    expect(onAccent("pink")).toBe("#0b0f1a");
  });

  it("has every theme, pink included", () => {
    expect(accentColor("pink")).toBe("#ffabdf");
    expect(ACCENTS.map((a) => a.id)).toEqual(["navi", "emerald", "violet", "amber", "rose", "pink"]);
  });
});
