// @vitest-environment jsdom
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../../../src/services/sidecar", () => ({ callSidecar: vi.fn(async () => ({ success: false })) }));
vi.mock("../../../src/hooks/useAddons", () => ({ useAddons: () => [] }));

import { BannerItemsEditor } from "../../../src/features/page/BannerItemsEditor";
import type { Banner } from "../../../src/features/page/pageModel";

i18n.load("en", {});
i18n.activate("en");
afterEach(cleanup);

describe("BannerItemsEditor", () => {
  it("a click selects an item and lets go of it: the item does not follow the mouse", () => {
    const banner: Banner = { id: "custom1", x: 0, y: 0, w: 0.5, h: 0.2, anim: "none", items: [{ type: "text", text: "Kada", x: 0.2, y: 0.2, w: 0.3, h: 0.5 }] };
    render(<I18nProvider i18n={i18n}><BannerItemsEditor banner={banner} onDone={() => {}} onClose={() => {}} /></I18nProvider>);
    const item = screen.getByText("Kada").closest<HTMLElement>(".react-draggable")!;

    fireEvent.mouseDown(item, { clientX: 100, clientY: 100, button: 0 });
    fireEvent.mouseUp(item, { clientX: 100, clientY: 100, button: 0 });

    // jsdom has no layout, so the item cannot be seen to move: the drag state is what keeps it on the mouse
    expect(item.className).not.toContain("react-draggable-dragging");
  });
});

describe("BannerItemsEditor preview", () => {
  it("shows a stop number as a number, and keeps one-line text on one line", () => {
    const box = { x: 0, y: 0, w: 0.2, h: 0.8 };
    const banner: Banner = { id: "custom1", x: 0, y: 0, w: 0.5, h: 0.2, anim: "none", items: [{ ...box, type: "stop_number" }, { ...box, type: "text", source: "place_name" }] };
    render(<I18nProvider i18n={i18n}><BannerItemsEditor banner={banner} onDone={() => {}} onClose={() => {}} /></I18nProvider>);
    expect(screen.getByText("1").style.fontSize).not.toBe("");
    expect(screen.getByText("Place name").style.whiteSpace).toBe("nowrap");
  });
});
