// @vitest-environment jsdom
import { createRoot } from "react-dom/client";
import { act } from "react";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { describe, expect, it, vi } from "vitest";
import { applyToLegs, cardLabel, editCard, scaleCards } from "../../../src/features/editor/cards";
import { CardScopeSwitch, getCardScope, setCardScope } from "../../../src/features/editor/CardScopeSwitch";
import { hudWithCardBox } from "../../../src/features/page/pageModel";
import { layout, placedOverlays, type Overlay } from "../../../src/features/editor/model";

i18n.loadAndActivate({ locale: "en", messages: {} });
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const card = (id: string, name: string, extra: Partial<Overlay> = {}): Overlay => ({
  id, segmentId: id, start: 0, end: 5, track: 1, kind: "card", path: "p.png", x: 10, y: 20, width: 300, height: 100,
  card: { name, by: "none", states: {}, trace: "t", clipStart: 0, drawn: [300, 100] }, ...extra,
});
const timeline = { segments: [], subtitles: [], overlays: [card("a", "next"), card("b", "next"), card("c", "leg_rail"), { ...card("d", "x"), kind: "image" as const, card: undefined }] };

describe("applyToLegs", () => {
  it("patches every card with that name and nothing else", () => {
    const t = applyToLegs(timeline as never, "next", { x: 700, hidden: true }) as typeof timeline;
    expect(t.overlays.map((o) => [o.x, o.hidden])).toEqual([[700, true], [700, true], [10, undefined], [10, undefined]]);
  });
  it("returns the same timeline when no card has that name", () => {
    expect(applyToLegs(timeline as never, "nope", { x: 1 })).toBe(timeline);
  });
});

describe("scaleCards", () => {
  it("grows boxes and drawn sizes from the old text size to the new, keeping the corner", () => {
    const t = scaleCards(timeline as never, 1, 1.5) as typeof timeline;
    expect(t.overlays[0]).toMatchObject({ x: 10, y: 20, width: 450, height: 150, card: { drawn: [450, 150] } });
    expect(t.overlays[3].width).toBe(300);
    const edge = { overlays: [card("e", "compass", { x: 1800, y: 1000 })] };
    expect((scaleCards(edge as never, 1, 1.5) as typeof edge).overlays[0]).toMatchObject({ x: 1470, y: 930, width: 450, height: 150 }); // pulled back into 1920x1080
    expect((scaleCards(t as never, 1.5, 1) as typeof timeline).overlays[0]).toMatchObject({ width: 300, height: 100 });
  });
});

describe("hudWithCardBox", () => {
  it("writes a top-left anchor on the 600-high board, a scale for a resize and show false for a hidden card", () => {
    const hud = hudWithCardBox({ layout: { next: { anchor: "top-right", x: 1, y: 1, show: false } } }, "next", { x: 540, y: 108, width: 600, drawnWidth: 300 });
    // the picture sits 24 board px x scale (2.3) up-left of the body the layout places: 300 + 55.2, 60 + 55.2
    expect(hud.layout).toEqual({ next: { anchor: "top-left", x: 355, y: 115, scale: 2.3 } });
    const off = hudWithCardBox({ text_scale: 1.5 }, "leg_rail", { x: 0, y: 0, width: 100, drawnWidth: 100, hidden: true }); // + 24 x scale x 1.5
    const pad = Math.round(24 * 1.5 * ((off.layout as any).leg_rail.scale ?? 1));
    expect(off.layout).toMatchObject({ leg_rail: { anchor: "top-left", x: pad, y: pad, show: false } });
  });
});

vi.mock("../../../src/services/db", () => ({ db: { appSettings: { get: async () => "all", set: vi.fn(async () => undefined) } } }));

describe("CardScopeSwitch", () => {
  const host = () => {
    const el = document.createElement("div");
    document.body.append(el);
    act(() => createRoot(el).render(<I18nProvider i18n={i18n}><CardScopeSwitch /></I18nProvider>));
    return el;
  };
  const button = (text: string) => [...document.querySelectorAll("button")].find((b) => b.textContent === text) as HTMLElement;
  it("starts on This leg, keeps the choice, and opens no dialog", async () => {
    expect(getCardScope()).toBe("leg");
    host();
    expect(button("This leg").getAttribute("aria-pressed")).toBe("true");
    await act(async () => void (await new Promise((r) => setTimeout(r, 0)))); // the saved choice ("all" in the mock) is read
    expect(getCardScope()).toBe("all");
    expect(button("All legs").getAttribute("aria-pressed")).toBe("true");
    act(() => button("This leg").click());
    act(() => button("All legs").click());
    expect(document.querySelector("[role=dialog], .fixed")).toBeNull();
    const { db } = await import("../../../src/services/db");
    expect(db.appSettings.set).toHaveBeenCalledWith("card_edit_scope", "all");
    act(() => setCardScope("leg", false));
  });
});

describe("editCard", () => {
  it("is one new timeline for either scope, so one undo reverses it fully", () => {
    const before = JSON.stringify(timeline);
    const all = editCard(timeline as never, "a", { x: 700 }, "all") as typeof timeline;
    expect(all.overlays.map((o) => o.x)).toEqual([700, 700, 10, 10]);
    const leg = editCard(timeline as never, "a", { x: 700 }, "leg") as typeof timeline;
    expect(leg.overlays.map((o) => o.x)).toEqual([700, 10, 10, 10]);
    expect(JSON.stringify(timeline)).toBe(before);
  });
});

describe("hiding a card", () => {
  const seg = (id: string) => ({ id, label: id, kind: "route", video: `${id}.mp4`, videoDuration: 10, trimIn: 0, trimOut: 10, audioOffset: 0, volume: 1, muted: false, fadeIntoNext: 0 });
  const tl = { segments: [seg("a")], subtitles: [], texts: [], sounds: [], music: null, burnSubtitles: false, overlays: [card("a", "next")] } as never;
  it("leaves the preview and export but stays listed for the timeline, and shows again", () => {
    const hidden = editCard(tl, "a", { hidden: true }, "leg");
    const ids = (withHidden: boolean) => placedOverlays(hidden, layout(hidden).placed, withHidden).map((o) => o.id);
    expect(ids(false)).toEqual([]);
    expect(ids(true)).toEqual(["a"]);
    const shown = editCard(hidden, "a", { hidden: false }, "leg");
    expect(placedOverlays(shown, layout(shown).placed).map((o) => o.id)).toEqual(["a"]);
  });
});

describe("cardLabel", () => {
  it("names the built-in cards and passes a banner's own name through", () => {
    expect(cardLabel("next")).toBe("Next stop");
    expect(cardLabel("custom1")).toBe("custom1");
  });
});
