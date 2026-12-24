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
const ws = { timeline: {} as unknown, settings: {} as Record<string, unknown> };
const work = { jobs: [] as { id: string; kind: string; seconds: number }[], again: [] as string[], pageLayout: false };
const asked = vi.fn();
vi.mock("../../../src/hooks/useWorkspace", () => ({ useWorkspace: () => ws }));
vi.mock("../../../src/hooks/useBackgroundWork", () => ({ useBackground: () => work, regenerateJobs: (ids: string[]) => asked(ids) }));

import { bakedLegCount, CardsBanner } from "../../../src/features/editor/CardsBanner";

const mount = () => {
  const host = document.createElement("div");
  document.body.append(host);
  act(() => createRoot(host).render(<I18nProvider i18n={i18n}><CardsBanner /></I18nProvider>));
  return host;
};
const button = (text: string) => [...document.querySelectorAll("button")].find((b) => b.textContent === text);

const job = (id: string, seconds: number) => ({ id, kind: id.split(":")[0], seconds });
beforeEach(() => {
  document.body.innerHTML = "";
  asked.mockClear();
  ws.settings = { hud: { theme: "auto" } };
  ws.timeline = { segments: [seg("a", "02_waypoint_01_x.mp4"), seg("b", "02_waypoint_02_y.mp4"), seg("i", "00_intro.mp4")], overlays: [card("a")] };
  Object.assign(work, { jobs: [job("walk:1", 60), job("walk:2", 120), job("voice:leg:2", 9), job("clip:2", 9)], again: [], pageLayout: false });
});

describe("bakedLegCount", () => {
  it("counts walking clips with no card item, and nothing else", () => {
    expect(bakedLegCount(ws.timeline as never)).toBe(1);
    expect(bakedLegCount({ segments: [seg("a", "02_waypoint_01_x.mp4")], overlays: [card("a")] } as never)).toBe(0);
  });
});

describe("CardsBanner", () => {
  it("makes only the walks whose cards are in the video again, after saying how long that takes", async () => {
    mount();
    expect(document.body.textContent).toContain("Cards on some legs are part of the video.");
    await act(async () => void button("Make cards editable")!.click());
    expect(document.body.textContent).toContain("2 min");
    await act(async () => void [...document.querySelectorAll("button")].filter((b) => b.textContent === "Make cards editable")[1].click());
    expect(asked).toHaveBeenCalledWith(["walk:2"]);
  });

  it("is gone when every leg has cards, in a classic project, on a page layout, and once asked for", () => {
    const gone = () => expect(mount().textContent).toBe("");
    work.again = ["walk:2"];
    gone();
    work.again = [];
    work.pageLayout = true;
    gone();
    work.pageLayout = false;
    ws.settings = {};
    gone();
    ws.settings = { hud: {} };
    ws.timeline = { segments: [seg("a", "02_waypoint_01_x.mp4")], overlays: [card("a")] };
    gone();
  });
});
