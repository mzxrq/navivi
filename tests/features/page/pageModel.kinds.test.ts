import { describe, expect, it } from "vitest";
import { bannersFromHud, hudWithBanners, kindChoice, kindsOf } from "../../../src/features/page/pageModel";

describe("banner kinds", () => {
  it("round-trips a banner's kinds and leaves other banners alone", () => {
    const hud = { theme: "light", layout: { custom1: { x: 0, y: 0, w: 100, h: 50, items: [], kinds: ["closed"] }, custom2: { x: 0, y: 0, w: 100, h: 50, items: [] } } };
    const banners = bannersFromHud(hud);
    expect(banners.map((b) => b.kinds)).toEqual([["closed"], undefined]);
    const layout = (hudWithBanners(hud, banners).layout as Record<string, { kinds?: string[] }>);
    expect(layout.custom1.kinds).toEqual(["closed"]);
    expect("kinds" in layout.custom2).toBe(false);
  });
  it("maps the one-kind choice", () => {
    expect(kindChoice(undefined)).toBe("all");
    expect(kindsOf("all")).toBeUndefined();
    expect(kindChoice(kindsOf("stopby"))).toBe("stopby");
  });
});

describe("layout template", () => {
  it("exports a page and reads it back", async () => {
    const { templateText, pageFromTemplate } = await import("../../../src/features/page/pageModel");
    const banner = { id: "custom1", x: 0.1, y: 0.1, w: 0.3, h: 0.1, anim: "none" as const, items: [], kinds: ["closed" as const] };
    const page = { sections: { leg: [{ id: "s1", kind: "pic" as const, x: 0, y: 0, w: 0.5, h: 1, z: 1 }], stop: [] }, banners: [banner], compass: null };
    const back = pageFromTemplate(templateText(page));
    expect(typeof back).toBe("object");
    if (typeof back === "string") return;
    expect(back.sections.leg).toHaveLength(1);
    expect(back.banners[0].kinds).toEqual(["closed"]);
  });
  it("refuses a file that is not a layout", async () => {
    const { pageFromTemplate } = await import("../../../src/features/page/pageModel");
    expect(typeof pageFromTemplate("{}")).toBe("string");
    expect(typeof pageFromTemplate("nope")).toBe("string");
  });
});
