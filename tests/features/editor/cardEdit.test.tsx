// @vitest-environment jsdom
import { createRoot } from "react-dom/client";
import { act } from "react";
import { i18n } from "@lingui/core";
import { describe, expect, it, vi } from "vitest";
import { applyToLegs, scaleCards } from "../../../src/features/editor/cards";
import { AllLegsDialog } from "../../../src/features/editor/AllLegsDialog";
import { hudWithCardBox } from "../../../src/features/page/pageModel";
import type { Overlay } from "../../../src/features/editor/model";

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
    expect((scaleCards(t as never, 1.5, 1) as typeof timeline).overlays[0]).toMatchObject({ width: 300, height: 100 });
  });
});

describe("hudWithCardBox", () => {
  it("writes a top-left anchor on the 600-high board, a scale for a resize and show false for a hidden card", () => {
    const hud = hudWithCardBox({ layout: { next: { anchor: "top-right", x: 1, y: 1, show: false } } }, "next", { x: 540, y: 108, width: 600, drawnWidth: 300 });
    expect(hud.layout).toEqual({ next: { anchor: "top-left", x: 300, y: 60, scale: 2.3 } });
    const off = hudWithCardBox({}, "leg_rail", { x: 0, y: 0, width: 100, drawnWidth: 100, hidden: true });
    expect(off.layout).toEqual({ leg_rail: { anchor: "top-left", x: 0, y: 0, show: false } });
  });
});

describe("AllLegsDialog", () => {
  const open = (onChoose: (c: unknown) => void) => {
    const host = document.createElement("div");
    document.body.append(host);
    act(() => createRoot(host).render(<AllLegsDialog onChoose={onChoose} onClose={() => undefined} />));
  };
  const click = (el: Element | null) => act(() => void (el as HTMLElement).click());
  const buttons = () => [...document.querySelectorAll("button")];
  it("returns the scope picked and whether it is the default", () => {
    const pick = vi.fn();
    open(pick);
    click(buttons().find((b) => b.textContent === "This leg") ?? null);
    click(document.querySelector("input[type=checkbox]"));
    click(buttons().find((b) => b.textContent === "All legs") ?? null);
    expect(pick.mock.calls).toEqual([[{ scope: "leg", asDefault: false }], [{ scope: "all", asDefault: true }]]);
  });
});
