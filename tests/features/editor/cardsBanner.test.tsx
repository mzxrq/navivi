// @vitest-environment jsdom
import { createRoot } from "react-dom/client";
import { act } from "react";
import { i18n } from "@lingui/core";
import { I18nProvider } from "@lingui/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

i18n.loadAndActivate({ locale: "en", messages: {} });
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const seg = (id: string, video: string) => ({ id, video });
const card = (segmentId: string) => ({ id: `c-${segmentId}`, segmentId, card: { name: "next" } });
const ws = { timeline: {} as unknown, settings: {} as Record<string, unknown>, updateSettings: vi.fn(), saveProject: vi.fn(async () => "dir"), metadata: { directory_path: "p" } };
const ui = { isRendering: false, setIsRendering: vi.fn(), showToast: vi.fn() };
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ws }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ui }));
vi.mock("../../../src/services/renderEstimate", () => ({ fetchRenderEstimate: async () => ({ total_seconds: 600 }), formatDuration: () => "10 min" }));

import { bakedLegCount, CardsBanner } from "../../../src/features/editor/CardsBanner";

const mount = () => {
  const host = document.createElement("div");
  document.body.append(host);
  act(() => createRoot(host).render(<I18nProvider i18n={i18n}><CardsBanner /></I18nProvider>));
  return host;
};
const button = (text: string) => [...document.querySelectorAll("button")].find((b) => b.textContent === text);

beforeEach(() => {
  document.body.innerHTML = "";
  ws.settings = { hud: { theme: "auto" } };
  ws.updateSettings.mockClear();
  ui.setIsRendering.mockClear();
  ws.timeline = { segments: [seg("a", "02_waypoint_01_x.mp4"), seg("b", "02_waypoint_02_y.mp4"), seg("i", "00_intro.mp4")], overlays: [card("a")] };
});

describe("bakedLegCount", () => {
  it("counts walking clips with no card item, and nothing else", () => {
    expect(bakedLegCount(ws.timeline as never)).toBe(1);
    expect(bakedLegCount({ segments: [seg("a", "02_waypoint_01_x.mp4")], overlays: [card("a")] } as never)).toBe(0);
  });
});

describe("CardsBanner", () => {
  it("shows with a baked leg and asks the render for force_clean_legs on confirm", async () => {
    mount();
    expect(document.body.textContent).toContain("Cards on some legs are part of the video.");
    await act(async () => void button("Make cards editable")!.click());
    expect(document.body.textContent).toContain("10 min");
    await act(async () => void [...document.querySelectorAll("button")].filter((b) => b.textContent === "Make cards editable")[1].click());
    expect(ws.updateSettings).toHaveBeenCalledWith({ force_clean_legs: true });
  });

  it("is gone when every leg has cards, in a classic project, and while rendering", () => {
    ws.timeline = { segments: [seg("a", "02_waypoint_01_x.mp4")], overlays: [card("a")] };
    expect(mount().textContent).toBe("");
    ws.timeline = { segments: [seg("a", "02_waypoint_01_x.mp4")], overlays: [] };
    ws.settings = {};
    expect(mount().textContent).toBe("");
    ws.settings = { hud: {} };
    ui.isRendering = true;
    expect(mount().textContent).toBe("");
    ui.isRendering = false;
  });
});
