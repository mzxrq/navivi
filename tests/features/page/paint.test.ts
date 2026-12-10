import { describe, expect, it } from "vitest";
import { patchPaint, validFill, validPaint } from "../../../src/features/page/paint";
import { bannersFromHud, hudWithBanners, pageFromTemplate, templateText } from "../../../src/features/page/pageModel";

const good = { fill: { color: "#ff0000", color2: "#0000FF", angle: 90 }, stroke: { color: "#00ff00", width: 10 }, shadow: true, tint: { color: "#000000", from: "bottom" as const, size: 0.5, strength: 1 } };

describe("paint", () => {
  it("refuses what the video refuses", () => {
    expect(validPaint(good)).toBe(true);
    for (const bad of ["red", { fill: { color: "red" } }, { fill: { color: "#fff" } }, { fill: { color: "#ffffff", angle: 400 } },
      { stroke: { color: "#ffffff", width: 41 } }, { stroke: { color: "#ffffff" } }, { shadow: "yes" },
      { tint: { color: "#ffffff", from: "middle", size: 0.5, strength: 0.5 } }, { tint: { color: "#ffffff", from: "top", size: 2, strength: 0.5 } }])
      expect(validPaint(bad)).toBe(false);
    expect(validFill({ color: "blue" })).toBe(false);
  });
  it("drops a removed part, and the whole paint when empty", () => {
    expect(patchPaint({ shadow: true }, { shadow: undefined })).toBeUndefined();
  });
  it("survives hud.json and a template with the page background; bad ones are dropped", () => {
    const [b] = bannersFromHud({ layout: { custom1: { paint: good, items: [] } } });
    expect(bannersFromHud(hudWithBanners({}, [b]))[0].paint).toEqual(good);
    const section = { id: "pic", kind: "pic" as const, x: 0, y: 0, w: 1, h: 1, z: 0, paint: good };
    const page = { sections: { leg: [section], stop: [{ ...section, paint: { shadow: "yes" } as never }] }, banners: [], compass: null, background: { leg: { color: "#123456" }, stop: { color: "nope" } } };
    const read = pageFromTemplate(templateText(page));
    if (typeof read === "string") throw new Error(read);
    expect(read.sections.leg[0].paint).toEqual(good);
    expect(read.sections.stop[0].paint).toBeUndefined();
    expect(read.background).toEqual({ leg: { color: "#123456" } });
  });
});

describe("HTML decoration", () => {
  it("survives hud.json and a template; one too big is dropped", () => {
    const [b] = bannersFromHud({ layout: { custom1: { decor: "<b>hi</b>", items: [] } } });
    expect(bannersFromHud(hudWithBanners({}, [b]))[0].decor).toBe("<b>hi</b>");
    expect(bannersFromHud({ layout: { custom1: { decor: "x".repeat(100_001), items: [] } } })[0].decor).toBeUndefined();
  });
});
