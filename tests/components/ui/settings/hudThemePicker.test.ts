import { describe, expect, it } from "vitest";
import { hudForTheme, pickedTheme } from "../../../../src/components/ui/settings/HudThemePicker";
import { hudWithHidden, hudWithTemplate } from "../../../../src/features/page/pageModel";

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

it("a picked template's list of hidden cards replaces the project's", () => {
  const out = hudWithHidden({ layout: { totals: { show: false }, modes: { show: false, scale: 1 }, custom1: { show: false } } }, ["next"]);
  expect(out.layout).toEqual({ next: { show: false }, modes: { scale: 1 }, custom1: { show: false } });
});

describe("theme layout template", () => {
  const template = JSON.stringify({ format: "navivi-page-layout", version: 1, layout: {}, hud: { layout: {
    custom1: { anchor: "top-left", x: 16, y: 14, w: 300, h: 80, items: [] },
    next: { show: false },
  } } });

  it("adds the template's banners and hides the cards it replaces", () => {
    const out = hudWithTemplate({ theme: "kada", layout: { next: { scale: 2 } } }, template) as { layout: Record<string, object> };
    expect(out.layout.custom1).toMatchObject({ x: 16, y: 14, w: 300, h: 80 });
    expect(out.layout.next).toEqual({ scale: 2, show: false });
  });

  it("leaves a project with its own banner alone", () => {
    const hud = { theme: "kada", layout: { custom9: { items: [{ type: "text" }] } } };
    expect(hudWithTemplate(hud, template)).toBe(hud);
  });

  it("replaces a banner with nothing on it", () => {
    const out = hudWithTemplate({ theme: "kada", layout: { custom9: { items: [] } } }, template) as { layout: Record<string, object> };
    expect(Object.keys(out.layout).sort()).toEqual(["custom1", "next"]);
  });

  it("puts a replace_legs template's cards in place of the leg banners only", () => {
    const legs = JSON.stringify({ format: "navivi-page-layout", version: 1, hud: { replace_legs: true, layout: { next: { x: 20, show: true } } } });
    const item = [{ type: "text" }];
    const out = hudWithTemplate({ theme: "seigaiha", text_scale: 1, layout: {
      custom1: { items: item }, custom2: { on: "legs", items: item }, custom3: { on: "both", items: item },
      custom6: { on: "stops", items: item }, next: { show: false }, totals: { show: false },
    } }, legs);
    expect(out).toEqual({ theme: "seigaiha", text_scale: 1, layout: {
      custom3: { on: "stops", items: item }, custom6: { on: "stops", items: item }, next: { x: 20, show: true }, totals: { show: false },
    } });
  });

  it("ignores a broken template", () => {
    const hud = { theme: "kada" };
    expect(hudWithTemplate(hud, "{")).toBe(hud);
  });
});
