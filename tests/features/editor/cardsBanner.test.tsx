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
const ws = { timeline: {} as unknown, settings: {} as Record<string, unknown>, saveProject: vi.fn(async () => "dir"), metadata: { directory_path: "p" } };
const ui = { isRendering: false, setIsRendering: vi.fn(), showToast: vi.fn() };
const files = { text: JSON.stringify({ settings: { hud: {} } }), written: [] as string[] };
vi.mock("@tauri-apps/plugin-fs", () => ({ readTextFile: async () => files.text, writeTextFile: async (_: string, t: string) => void files.written.push(t) }));
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ws }));
vi.mock("../../../src/hooks/useUI", () => ({ useUI: () => ui }));
vi.mock("../../../src/services/renderEstimate", () => ({ fetchRenderEstimate: async () => ({ full_stages: { route: 600 } }), formatDuration: () => "10 min" }));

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
  ws.saveProject.mockReset().mockResolvedValue("dir");
  ui.showToast.mockClear();
  files.written = [];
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
  const seen: string[] = [];
  const confirm = async () => {
    mount();
    await act(async () => void button("Make cards editable")!.click());
    seen.push(document.body.textContent ?? "");
    await act(async () => void [...document.querySelectorAll("button")].filter((b) => b.textContent === "Make cards editable")[1].click());
    await act(async () => void (await new Promise((r) => setTimeout(r, 10))));
  };

  it("shows with a baked leg, and the render starts with the flag only in the file of this run", async () => {
    await confirm();
    expect(document.body.textContent).toContain("Cards on some legs are part of the video.");
    expect(seen[0]).toContain("10 min");
    expect(JSON.parse(files.written[0]).settings).toEqual({ hud: {}, force_clean_legs: true });
    expect(ui.setIsRendering).toHaveBeenCalledWith(true);
    expect(ws.settings).toEqual({ hud: { theme: "auto" } }); // the settings (what the next save writes) never hold it
  });

  it("starts nothing and leaves no flag when the save fails", async () => {
    ws.saveProject.mockRejectedValue(new Error("disk"));
    await confirm();
    expect(files.written).toEqual([]);
    expect(ui.setIsRendering).not.toHaveBeenCalled();
    expect(ui.showToast).toHaveBeenCalled();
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
