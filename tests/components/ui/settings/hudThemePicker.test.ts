import { describe, expect, it } from "vitest";
import { hudForTheme, pickedTheme } from "../../../../src/components/ui/settings/HudThemePicker";

describe("banner theme choice", () => {
  it("keeps a picked theme add-on", () => {
    const hud = hudForTheme({ custom: 1, palette: {}, scene: "a.svg" }, "sample-plum", []);
    expect(hud).toEqual({ scene: "a.svg", theme: "sample-plum" });
    expect(pickedTheme(hud, "light")).toBe("sample-plum");
  });

  it("shows light or dark when no theme is named", () => {
    expect(pickedTheme({ theme: "auto" }, "dark")).toBe("light");
    expect(pickedTheme(undefined, "dark")).toBe("dark");
    expect(pickedTheme({ theme: "light", custom: 2 }, "light")).toBe(2);
  });
});
