// @vitest-environment jsdom
import { createRoot } from "react-dom/client";
import { act } from "react";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ hud: {} as Record<string, unknown>, update: vi.fn(), dirty: vi.fn(), save: vi.fn(async () => undefined), toast: vi.fn() }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ({ showToast: m.toast }) }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ({ settings: { hud: m.hud }, updateSettings: m.update, setIsDirty: m.dirty }) }));
vi.mock("../../../src/features/editor/cardLook", async (orig) => ({ ...(await orig<typeof import("../../../src/features/editor/cardLook")>()), saveMyLook: m.save }));
vi.mock("../../../src/services/db", () => ({ db: { appSettings: { get: async () => null, set: vi.fn() } } }));

import { CardLookGroup } from "../../../src/features/editor/Inspector";

i18n.loadAndActivate({ locale: "en", messages: {} });
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const show = (next: boolean) => {
  document.body.innerHTML = "";
  const el = document.createElement("div");
  document.body.append(el);
  act(() => createRoot(el).render(<I18nProvider i18n={i18n}><CardLookGroup next={next} /></I18nProvider>));
};
const button = (text: string) => [...document.querySelectorAll("button")].find((b) => b.textContent === text) as HTMLButtonElement;
const hudSent = () => (m.update.mock.calls[m.update.mock.calls.length - 1][0] as { hud: { cards: Record<string, unknown>; text_scale?: number } }).hud;

beforeEach(() => { m.update.mockReset(); m.save.mockClear(); m.toast.mockClear(); m.hud = { text_scale: 1.25, cards: { look: "solid", corners: "rounded", card: "#ff0000", text: "#00ff00" } }; });

describe("CardLookGroup", () => {
  it("picking Glass writes the look and keeps the text size", () => {
    show(false);
    act(() => button("Glass").click());
    expect(hudSent().cards).toMatchObject({ look: "glass", corners: "rounded" });
    expect(hudSent().text_scale).toBe(1.25);
  });
  it("shows the Next stop lines only for a Next stop card", () => {
    show(false);
    expect(document.body.textContent).not.toContain("Next stop card shows");
    show(true);
    expect(document.body.textContent).toContain("Next stop card shows");
    act(() => (document.querySelector("input[aria-label='Stop number']") as HTMLInputElement).click());
    expect(hudSent().cards.next).toEqual({ number: false });
  });
  it("disables Card color for Minimal", () => {
    m.hud = { cards: { look: "minimal" } };
    show(false);
    const swatch = document.querySelector("fieldset button[aria-label=Blue]")!;
    expect(document.querySelector("fieldset")!.disabled).toBe(true);
    expect(swatch.matches(":disabled")).toBe(true);
  });
  it("saves the current record as my look and says so", async () => {
    show(false);
    await act(async () => button("Save as my look").click());
    expect(m.save).toHaveBeenCalledWith({ look: "solid", card: "#ff0000", text: "#00ff00", corners: "rounded" });
    expect(m.toast).toHaveBeenCalledWith("Saved", "success");
  });
  it("reports a failed save", async () => {
    m.save.mockRejectedValueOnce(new Error("disk"));
    show(false);
    await act(async () => button("Save as my look").click());
    expect(m.toast).toHaveBeenCalledWith("Failed to save settings", "error");
  });
  it("resets the colors and keeps look and corners", () => {
    show(false);
    act(() => button("Reset to the look").click());
    expect(hudSent().cards).toEqual({ look: "solid", corners: "rounded" });
  });
  it("tells that subtitles move on their own", () => {
    show(false);
    expect(document.body.textContent).toContain("Subtitles move above cards on their own.");
  });
});
