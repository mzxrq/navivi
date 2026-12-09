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
