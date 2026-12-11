import { describe, expect, it } from "vitest";
import { ARTBOARD, bannersFromHud, clampBox, hudWithBanners, newId, snapBox } from "../../../src/features/page/pageModel";

describe("clampBox", () => {
  it("keeps a box inside the frame and not smaller than the minimum", () => {
    expect(clampBox({ x: 0.9, y: -1, w: 0.4, h: 0 })).toEqual({ x: 0.6, y: 0, w: 0.4, h: 0.02 });
  });
});

describe("snapBox", () => {
  it("moves a box's edge onto the frame edge or a neighbour's edge when close", () => {
    expect(snapBox({ x: 0.505, y: 0.003, w: 0.3, h: 0.3 }, [{ x: 0, y: 0, w: 0.5, h: 1 }])).toMatchObject({ x: 0.5, y: 0 });
    expect(snapBox({ x: 0.69, y: 0.4, w: 0.3, h: 0.3 }, [])).toMatchObject({ x: 0.7 });
  });
  it("leaves a box that is not near anything", () => {
    expect(snapBox({ x: 0.2, y: 0.3, w: 0.2, h: 0.2 }, [])).toEqual({ x: 0.2, y: 0.3, w: 0.2, h: 0.2 });
  });
  it("on a resize only the far edges snap, so the box does not move", () => {
    expect(snapBox({ x: 0.2, y: 0.2, w: 0.795, h: 0.3 }, [], "resize")).toEqual({ x: 0.2, y: 0.2, w: 0.8, h: 0.3 });
  });
});

describe("banners in hud.json", () => {
  const hud = { theme: "sea", layout: { title: { x: 40 }, custom1: { anchor: "bottom-right", x: 16, y: 14, w: 300, h: 60, anim: "slide", items: [{ type: "text" }] } } };

  it("reads a custom card whatever its anchor, in fractions of the frame", () => {
    const [b] = bannersFromHud(hud);
    expect(b.id).toBe("custom1");
    expect(b.anim).toBe("slide");
    expect(b.x + b.w).toBeCloseTo(1 - 16 / ARTBOARD.w, 3);
    expect(b.y + b.h).toBeCloseTo(1 - 14 / ARTBOARD.h, 3);
  });

  it("writes banners back, keeping the theme and the other cards, and dropping a deleted banner", () => {
    const written = hudWithBanners(hud, [{ id: "custom2", x: 0.1, y: 0.2, w: 0.3, h: 0.1, anim: "none", items: [] }]) as any;
    expect(written.theme).toBe("sea");
    expect(written.layout.title).toEqual({ x: 40 });
    expect(written.layout.custom1).toBeUndefined();
    expect(written.layout.custom2).toMatchObject({ anchor: "top-left", x: Math.round(0.1 * ARTBOARD.w), y: 120, scale: 1 });
    expect(written.layout.custom2.anim).toBeUndefined();
  });

  it("round-trips a banner", () => {
    const b = { id: "custom1", x: 0.25, y: 0.5, w: 0.3, h: 0.1, anim: "fade" as const, items: [] };
    const [back] = bannersFromHud(hudWithBanners({ theme: "sea" }, [b]));
    expect(back.x).toBeCloseTo(b.x, 2);
    expect(back.w).toBeCloseTo(b.w, 2);
    expect(back.anim).toBe("fade");
  });
});

describe("newId", () => {
  it("takes the first free number", () => expect(newId("custom", ["custom1", "custom3"])).toBe("custom2"));
});

describe("newItem", () => {
  it("makes a square stop number whatever the banner's shape, and a counter that reads the distance left", async () => {
    const { newItem } = await import("../../../src/features/page/pageModel");
    const wide = newItem("stop_number", 4); // a banner four times as wide as high
    expect(wide.w * 4).toBeCloseTo(wide.h, 1);
    expect(newItem("counter", 4)).toMatchObject({ type: "counter", source: "distance_left" });
    expect(newItem("text", 4).text).toBe("Text");
  });
});

describe("banner style", () => {
  it("is read from hud.json and written back only when it is not the default", () => {
    const [b] = bannersFromHud({ layout: { custom1: { style: "mine" }, custom2: { style: "default" } } });
    expect(b.style).toBe("mine");
    expect(bannersFromHud({ layout: { custom2: { style: "default" } } })[0].style).toBeUndefined();
    const written = hudWithBanners({}, [{ ...b, style: "mine" }, { ...b, id: "custom2", style: "default" }]) as any;
    expect(written.layout.custom1.style).toBe("mine");
    expect(written.layout.custom2.style).toBeUndefined();
  });
});

describe("banner on", () => {
  it("says which clips show it and is written only when it is not the legs", () => {
    const [b] = bannersFromHud({ layout: { custom1: { on: "stops" } } });
    expect(b.on).toBe("stops");
    expect(bannersFromHud({ layout: { custom1: {} } })[0].on).toBeUndefined();
    const written = hudWithBanners({}, [b, { ...b, id: "custom2", on: "legs" }]) as any;
    expect(written.layout.custom1.on).toBe("stops");
    expect(written.layout.custom2.on).toBeUndefined();
  });
});

describe("banner item styles", () => {
  it("keeps a good item style and drops only the bad keys", () => {
    const style = { size: 1.5, weight: 700 as const, color: "#112233", fill: { color: "#FFFFFF" } };
    const box = { type: "text", x: 0, y: 0, w: 1, h: 1 };
    const hud = { layout: { custom1: { items: [{ ...box, style: { ...style, shape: { kind: "nope" } } }, { ...box, style: { size: Number.NaN, weight: 400 } }, { ...box, style: "bold" }] } } };
    const [banner] = bannersFromHud(hud);
    expect(banner.items[0].style).toEqual(style);
    expect("style" in banner.items[1]).toBe(false);
    expect("style" in banner.items[2]).toBe(false);
    const out = (hudWithBanners({}, [banner]).layout as any).custom1.items;
    expect(out[0].style).toEqual(style);
    expect("style" in out[1]).toBe(false);
  });
});
